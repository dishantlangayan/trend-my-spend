"""Load the toolset's modules without its package entry point, which needs the SAM SDK. The app uses only the modules that
run on the standard library, so it needs nothing installed."""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if "trendmyspend" not in sys.modules:
    _package = types.ModuleType("trendmyspend")
    _package.__path__ = [os.path.join(ROOT, "sam", "toolsets", "trendmyspend", "src", "src", "trendmyspend")]
    sys.modules["trendmyspend"] = _package

from trendmyspend import categorize, config, db, manage, report  # noqa: E402,F401
