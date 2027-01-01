"""Publish one event to SAM Desktop's built-in broker.

This is the only code that knows how to reach the broker. To move to a Solace broker, replace `publish` here and set the
broker fields in sam/entrypoints/tms-statements-dropped.yaml.

The protocol is undocumented and was found by testing SAM Desktop 2.542.1, so a SAM update may change it: TCP on
127.0.0.1, one JSON command per line, one JSON reply per command. The port is new at each SAM start and is read from
SAM's log. The log location below is the macOS one; set TMS_SAM_LOG for another.
"""
import json
import os
import re
import socket

DEFAULT_LOG = "~/Library/Application Support/sam/diagnostics/logs/desktop.log"
PORT_LINE = re.compile(r'msg="dev broker server started".*addr=127\.0\.0\.1:(\d+)')
TIMEOUT_SECONDS = 5


class BrokerError(Exception):
    """SAM's broker could not be reached or did not accept the event."""


def find_port():
    """The port in the newest "dev broker server started" line of SAM's log."""
    path = os.path.expanduser(os.environ.get("TMS_SAM_LOG") or DEFAULT_LOG)
    port = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = PORT_LINE.search(line)
                if m:
                    port = int(m.group(1))
    except OSError as e:
        raise BrokerError("SAM's log could not be read (%s)" % type(e).__name__)
    if port is None:
        raise BrokerError("SAM's log names no broker port")
    return port


def publish(topic, payload):
    """Send one event. Returns once the broker accepted it, which does not prove that a workflow started."""
    _send({"cmd": "PUBLISH", "topic": topic, "payload": payload})


def check():
    """Connect to the broker without publishing anything."""
    _send()


def _send(*commands):
    port = find_port()
    try:
        with socket.create_connection(("127.0.0.1", port), TIMEOUT_SECONDS) as s, s.makefile("r", encoding="utf-8") as replies:
            for command in ({"cmd": "CONNECT", "client_id": "tms-watcher"},) + commands:
                s.sendall((json.dumps(command) + "\n").encode())
                reply = json.loads(replies.readline() or "{}")
                if not isinstance(reply, dict) or reply.get("status") != "OK":
                    raise BrokerError("SAM's broker did not accept %s" % command["cmd"])
    except (OSError, ValueError) as e:
        raise BrokerError("SAM's broker did not answer (%s)" % type(e).__name__)
