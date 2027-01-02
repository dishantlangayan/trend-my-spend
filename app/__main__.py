"""Open TrendMySpend in the browser.

    python3 app                     # start, and open http://127.0.0.1:8765
    python3 app --no-open           # start without opening a browser
    python3 app --project ~/other   # another folder holding config/, data/ and statements/

Stop it with Ctrl+C. Needs only Python 3.10 or later. SAM Desktop is needed for the chat and to load statements.
"""
import argparse
import datetime as dt
import os
import sys
import webbrowser

if sys.version_info < (3, 10):
    sys.exit("TrendMySpend needs Python 3.10 or later; this is %s." % sys.version.split()[0])

import core  # noqa: E402
import server  # noqa: E402


def main():
    ap = argparse.ArgumentParser(prog="python3 app", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=core.ROOT, help="folder holding config/, data/ and statements/ (default: this repository)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="do not open a browser")
    ap.add_argument("--today", type=dt.date.fromisoformat, help=argparse.SUPPRESS)  # for trying the app on old data
    args = ap.parse_args()
    project = os.path.abspath(os.path.expanduser(args.project))
    if not os.path.isdir(project):
        ap.error("no such folder: %s" % project)
    url = "http://127.0.0.1:%d" % args.port
    try:
        web = server.Server(server.App(project, args.today), args.port)
    except OSError:
        sys.exit("Port %d is in use. If TrendMySpend is already running, open %s; otherwise pass --port." % (args.port, url))
    print("TrendMySpend is at %s (Ctrl+C stops it)" % url, flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
