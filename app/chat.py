"""Chat with the tms-analyst agent in SAM Desktop.

This is the only code that knows SAM's local address. Solace does not document it for outside use (found by testing SAM
Desktop 2.542.1), so a SAM update may change it. If it does not answer as expected before the question was accepted, the
question goes through the documented `sam task send` command instead, without streaming. Stopping then ends the command, but SAM may
still finish the answer in the background.

SAM's stream also carries the agent's instructions, tool calls and tool results. Only the reply text leaves this module.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

AGENT = "tms-analyst"
DEFAULT_URL = "http://127.0.0.1:8800"
DESKTOP_FILE = "~/Library/Application Support/sam/desktop.json"
DESKTOP_CLI = "/Applications/Solace Agent Mesh.app/Contents/MacOS/sam-desktop"
WRITE_TOOLS = ("init_project", "scan_statements", "ingest_statement", "finalize_ingest", "categorize_transactions", "set_merchant_category",
               "add_category_rule", "apply_merchant_decisions", "tag_reimbursable", "update_claim_status", "record_reimbursement")
ANSWER_SECONDS = 180   # longest silence accepted while an answer is being worked out


class ChatError(Exception):
    """A problem to show to the person."""


class _Unavailable(Exception):
    """SAM's local address did not take the question, so the documented command may be tried."""


def base_url():
    url = os.environ.get("TMS_SAM_URL")
    if not url:
        try:
            with open(os.path.expanduser(DESKTOP_FILE), encoding="utf-8") as f:
                url = json.load(f).get("url")
        except (OSError, ValueError, AttributeError):
            url = None
    url = (url or DEFAULT_URL).rstrip("/")
    if urllib.parse.urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ChatError("SAM's address is not on this computer, so the question was not sent.")
    return url


# Never through a proxy: the address is on this computer.
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def _call(path, body=None, timeout=10):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base_url() + path, data=data, headers={"Content-Type": "application/json"})
    return _open(req, timeout=timeout)


def _agent_card():
    with _call("/api/v1/agentCards") as r:
        cards = json.load(r)
    if isinstance(cards, dict):
        cards = next((v for v in cards.values() if isinstance(v, list)), [])
    for card in cards:
        shown = [e.get("params", {}).get("display_name") for e in (card.get("capabilities") or {}).get("extensions") or [] if isinstance(e, dict)]
        if AGENT in shown or card.get("name") == AGENT:
            return card
    raise ChatError("SAM is running, but the tms-analyst agent is not deployed there.")


def analyst():
    """What the page says about the analyst: off, missing, can_write (the read-only limit is not deployed yet) or ready."""
    try:
        card = json.dumps(_agent_card())
    except ChatError:
        return "missing"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "off"
    return "can_write" if any(tool in card for tool in WRITE_TOOLS) else "ready"


def _events(response):
    """The JSON of each server-sent event."""
    lines = []
    for raw in response:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("data:"):
            lines.append(line[5:].lstrip())
        elif not line and lines:
            try:
                yield json.loads("\n".join(lines))
            except ValueError:
                pass
            lines = []


def _texts(event):
    parts = (((event.get("result") or {}).get("status") or {}).get("message") or {}).get("parts") or []
    return "".join(p.get("text") or "" for p in parts if isinstance(p, dict) and p.get("kind") == "text")


class Chat:
    """One conversation, kept in data/chat.json so that it is still there after a restart."""

    def __init__(self, project):
        self.path = os.path.join(project, "data", "chat.json")
        self.lock = threading.Lock()
        self.busy = False
        self.stopped = False
        self.task = None
        self.process = None
        try:
            with open(self.path, encoding="utf-8") as f:
                self.saved = json.load(f)
        except (OSError, ValueError):
            self.saved = {"session": None, "messages": []}

    def messages(self):
        return {"messages": self.saved["messages"], "busy": self.busy, "analyst": analyst()}

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.saved, f)
        os.replace(tmp, self.path)

    def clear(self):
        if self.busy:
            raise ChatError("Wait for the answer, or stop it first.")
        self.saved = {"session": None, "messages": []}
        self._save()

    def stop(self):
        self.stopped = True
        if self.process:
            self.process.terminate()
        if self.task:
            try:
                _call("/api/v1/tasks/%s:cancel" % urllib.parse.quote(self.task, safe=""), {}, timeout=5).close()
            except (OSError, ChatError):
                pass  # the page stops listening either way

    def ask(self, question, screen):
        """Yield {"text": the answer so far} and at the end {"done": true}, or {"error": why}."""
        with self.lock:
            if self.busy:
                yield {"error": "SAM is still answering the previous question."}
                return
            self.busy, self.stopped, self.task = True, False, None
        text = ""
        self.saved["messages"].append({"who": "you", "text": question})
        try:
            prompt = "%s\n\n(On screen: %s. Use this only where the question does not say otherwise.)" % (question, screen) if screen else question
            try:
                answers = self._over_http(prompt)
                text = next(answers)
            except _Unavailable:
                answers = self._over_command(prompt)
                text = next(answers)
            yield {"text": text}
            for text in answers:
                yield {"text": text}
            if self.stopped:
                raise ChatError("Stopped.")
            if not text.strip():
                raise ChatError("SAM finished without an answer. Try asking again.")
            self.saved["messages"].append({"who": "sam", "text": text})
            yield {"done": True}
        except (ChatError, StopIteration, OSError, ValueError) as e:
            why = "Stopped." if self.stopped else str(e) if isinstance(e, ChatError) else "The connection to SAM was lost before the answer finished."
            self.saved["messages"].append({"who": "sam", "text": text, "problem": why})
            yield {"error": why}
        finally:
            self.busy, self.task, self.process = False, None, None
            self._save()

    def _over_http(self, prompt):
        message = {"kind": "message", "messageId": str(uuid.uuid4()), "role": "user", "parts": [{"kind": "text", "text": prompt}]}
        if self.saved["session"]:
            message["contextId"] = self.saved["session"]
        try:
            message["metadata"] = {"agent_name": _agent_card()["name"]}
            with _call("/api/v1/message:stream", {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "message/stream", "params": {"message": message}}) as r:
                result = json.load(r)["result"]
            self.task, session = result["id"], result.get("contextId")
        except urllib.error.URLError as e:
            if isinstance(e.reason, TimeoutError):
                raise ChatError("SAM did not confirm the question in time. It may still be working on it.")
            raise _Unavailable() from e
        except TimeoutError:
            raise ChatError("SAM did not confirm the question in time. It may still be working on it.")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise _Unavailable() from e
        if session:
            self.saved["session"] = session
        yield ""  # accepted: from here on the question must not be sent a second time
        said = ""
        with _call("/api/v1/sse/subscribe/%s" % urllib.parse.quote(self.task, safe=""), timeout=ANSWER_SECONDS) as r:
            for event in _events(r):
                if self.stopped:
                    return
                if not isinstance(event, dict):
                    continue
                if event.get("error"):
                    raise ChatError("SAM reported a problem while answering.")
                result = event.get("result") or {}
                state = (result.get("status") or {}).get("state")
                new = _texts(event)
                if result.get("kind") == "task" or state in ("completed", "failed", "canceled", "cancelled", "rejected"):
                    if state in ("failed", "rejected"):
                        raise ChatError("SAM could not answer this question.")
                    yield new or said
                    return
                if new:
                    said = new if new.startswith(said) else said + new
                    yield said
        raise ChatError("The connection to SAM was lost before the answer finished.")

    def _over_command(self, prompt):
        cli = shutil.which("sam") or (DESKTOP_CLI if os.path.exists(DESKTOP_CLI) else None)
        if not cli:
            raise ChatError("SAM Desktop does not answer. Open it and ask again. Everything else here works without it.")
        session = self.saved["session"] = self.saved["session"] or str(uuid.uuid4())
        yield ""
        # the command also saves the reply to a file, which must not stay behind; with --quiet it would print no reply
        with tempfile.TemporaryDirectory(prefix="trendmyspend-") as folder:
            self.process = subprocess.Popen([cli, "task", "send", "--agent", AGENT, "--session-id", session, "--target", "desktop", "--timeout", "3m",
                                             "--no-stim", "-o", folder, "--", prompt],
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True)
            try:
                out, _ = self.process.communicate(timeout=ANSWER_SECONDS + 10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                raise ChatError("SAM did not answer in time.")
            if self.process.returncode != 0:
                raise ChatError("SAM Desktop does not answer. Open it and ask again. Everything else here works without it.")
        yield out.strip()
