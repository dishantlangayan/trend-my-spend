"""The app's web server: this computer only, standard library only.

It listens on 127.0.0.1 and answers only its own page. The Host check stops a website that points its own name at this
computer, the Origin and Sec-Fetch-Site checks stop requests other sites make, and every change needs a header that a
foreign page cannot send without permission this server never gives."""
import json
import mimetypes
import os
import sqlite3
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chat
import data
from core import config, db, manage

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
FILES = {os.path.relpath(os.path.join(d, f), STATIC).replace(os.sep, "/") for d, _, fs in os.walk(STATIC) for f in fs}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self';"
       " base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
MAX_JSON = 1024 * 1024


class App:
    def __init__(self, project, today=None):
        self.project, self.today = project, today
        self.chat = chat.Chat(project)
        self.writing = threading.Lock()

    def change(self, action, b):
        """One change from the page. Returns what undo needs, if it can be undone."""
        p = self.project
        with self.writing:
            con = db.connect(config.db_path(p))
            try:
                if action == "merchant-category":
                    return manage.set_merchants(con, p, b["merchants"], b["category"])
                if action == "merchant-forget":
                    return manage.forget_merchants(con, p, b["merchants"])
                if action == "merchant-once":
                    return manage.set_unsorted_once(con, p, b["merchant"], b["category"])
                if action == "merchant-name":
                    return manage.rename_merchants(p, b["merchants"], b["name"])
                if action == "transaction-category":
                    return manage.set_transactions(con, p, b["ids"], b["category"])
                if action == "rule-add":
                    return manage.add_contains_rule(con, p, b["text"], b["category"])
                if action == "rule-change":
                    return manage.change_rule(con, p, b["do"], b["index"], b["match"])
                if action == "category-bill":
                    return manage.set_bill(p, b["category"], b["bill"])
                if action == "person-label":
                    return manage.set_label(p, b["person"], b["label"])
                if action == "card-owner":
                    return manage.set_owner(con, p, b["account"], b.get("last4"), b["person"])
                if action == "undo":
                    return manage.undo(con, p, b["undo"])
            finally:
                con.close()
        raise LookupError(action)


class Handler(BaseHTTPRequestHandler):
    server_version = "TrendMySpend"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # addresses can hold file names; nothing is logged

    def _headers(self, status, kind, length=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        if length is None:
            self.send_header("Connection", "close")
            self.close_connection = True
        else:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def _json(self, value, status=200):
        body = json.dumps(value, separators=(",", ":")).encode()
        self._headers(status, "application/json", len(body))
        self.wfile.write(body)

    def _refuse(self, status, why):
        self.close_connection = True  # a body that was not read must not be taken for the next request
        self._json({"error": why}, status)

    def _own_page(self):
        port = self.server.server_address[1]
        hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
        if self.headers.get("Host") not in hosts:
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin not in tuple("http://" + h for h in hosts):
            return False
        return True

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if not self._own_page():
            return self._refuse(403, "not allowed from here")
        if path.startswith("/api/"):
            if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                return self._refuse(403, "not allowed from here")
            return self._answer(lambda: self._get(path))
        name = path.lstrip("/") or "index.html"
        if name not in FILES:
            return self._refuse(404, "no such page")
        with open(os.path.join(STATIC, *name.split("/")), "rb") as f:
            body = f.read()
        kind = {".js": "text/javascript", ".woff2": "font/woff2"}.get(os.path.splitext(name)[1]) or mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._headers(200, kind + ("; charset=utf-8" if kind.startswith("text/") else ""), len(body))
        self.wfile.write(body)

    def _get(self, path):
        app = self.server.app
        if path == "/api/state":
            return data.state(app.project, app.today)
        if path == "/api/version":
            return {"version": data.version(app.project)}
        if path == "/api/chat":
            return app.chat.messages()
        raise LookupError(path)

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        if not self._own_page() or self.headers.get("X-TrendMySpend") != "1" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return self._refuse(403, "not allowed from here")
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._refuse(411, "length required")
        if not 0 <= length <= (data.MAX_STATEMENT_BYTES if url.path == "/api/statements" else MAX_JSON):
            return self._refuse(413, "the file is too large")
        body = self.rfile.read(length)
        if url.path == "/api/chat/ask":
            return self._ask(body)
        self._answer(lambda: self._post(url, body))

    def _post(self, url, body):
        app = self.server.app
        if url.path == "/api/statements":
            return data.save_statement(app.project, urllib.parse.parse_qs(url.query).get("name", [""])[0], body)
        if url.path == "/api/chat/stop":
            app.chat.stop()
            return {}
        if url.path == "/api/chat/clear":
            app.chat.clear()
            return {}
        if url.path.startswith("/api/change/"):
            sent = json.loads(body or b"{}")
            if not isinstance(sent, dict):
                raise ValueError("expected an object")
            return app.change(url.path[len("/api/change/"):], sent)
        raise LookupError(url.path)

    def _answer(self, work):
        try:
            return self._json(work())
        except LookupError as e:
            return self._json({"error": "missing %s" % e if isinstance(e, KeyError) else "no such page"}, 400 if isinstance(e, KeyError) else 404)
        except (ValueError, TypeError, chat.ChatError) as e:
            return self._json({"error": str(e)}, 400)
        except sqlite3.OperationalError as e:
            busy = "locked" in str(e)
            return self._json({"error": "The database is busy, probably loading statements. Try again in a moment." if busy else "The database could not be read."}, 503)
        except OSError as e:
            return self._json({"error": "A file could not be read or written (%s)." % type(e).__name__}, 500)

    def _ask(self, body):
        try:
            sent = json.loads(body)
            question, screen = str(sent["question"]).strip()[:4000], str(sent.get("screen") or "")[:300]
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._refuse(400, "no question")
        if not question:
            return self._refuse(400, "no question")
        self._headers(200, "application/x-ndjson")
        gone = False
        for part in self.server.app.chat.ask(question, screen):
            if gone:
                continue  # the page was closed: finish listening, so that the answer is there when it opens again
            try:
                self.wfile.write(json.dumps(part).encode() + b"\n")
                self.wfile.flush()
            except OSError:
                gone = True


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.app = app
