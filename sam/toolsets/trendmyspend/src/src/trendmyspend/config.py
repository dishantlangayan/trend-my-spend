"""Project configuration: JSON files under <project>/config, with in-code defaults."""
import json
import os
import tempfile

from .default_rules import DEFAULT_BRANDS, DEFAULT_RULES

DEFAULT_CATEGORIES = [
    # name, group (spend / non_spend), household_default, bill (a fixed bill: the app keeps it apart from everyday spending)
    {"name": "Groceries", "group": "spend", "household_default": True},
    {"name": "Dining & Takeout", "group": "spend", "household_default": False},
    {"name": "Transportation", "group": "spend", "household_default": False},
    {"name": "Travel", "group": "spend", "household_default": False},
    {"name": "Clothing & Accessories", "group": "spend", "household_default": False},
    {"name": "Shopping (General)", "group": "spend", "household_default": False},
    {"name": "Home & Furnishings", "group": "spend", "household_default": True},
    {"name": "Utilities", "group": "spend", "household_default": True, "bill": True},
    {"name": "Mortgage & Loans", "group": "spend", "household_default": True, "bill": True},
    {"name": "Insurance", "group": "spend", "household_default": True, "bill": True},
    {"name": "Health & Personal Care", "group": "spend", "household_default": False},
    {"name": "Subscriptions & Digital", "group": "spend", "household_default": False, "bill": True},
    {"name": "Entertainment & Sports", "group": "spend", "household_default": False},
    {"name": "Fees & Interest", "group": "spend", "household_default": False, "bill": True},
    {"name": "Other", "group": "spend", "household_default": False},
    {"name": "Income", "group": "non_spend", "household_default": False},
    {"name": "Transfers", "group": "non_spend", "household_default": False},
]

DEFAULT_OWNERS = {
    "_comment": "paid_by comes from the card's last four digits (use this for a card shared by two people) or from the account default. Values: me | partner. Example: \"card_last4\": {\"1111\": \"me\", \"2222\": \"partner\"}, \"account_default\": {\"td_visa_1111\": \"me\"}. Anything not listed counts as me.",
    "labels": {"me": "Me", "partner": "Partner"},
    "card_last4": {},
    "account_default": {},
}

DEFAULT_ACCOUNTS = {
    "_comment": "A bank CSV export has no account number, so map its file name to an account id. Example: {\"filename_regex\": \"Account Activity\", \"account\": \"td_chequing_1234\"}.",
    "csv_sources": [],
}

DEFAULT_SETTINGS = {
    "_comment": "statements_dir may be relative to the project folder. payroll_regex (optional) is a regex matched against bank deposit descriptions so your pay is typed as income, for example your employer's name as it appears on the statement.",
    "statements_dir": "statements",
    "payroll_regex": "",
}

DEFAULT_RULES_FILE = {
    "_comment": "Ordered; first match wins. match is a case-insensitive regex on the cleaned merchant string (set \"on\": \"description\" to test the raw description). Edit freely or use the add_category_rule tool.",
    "rules": DEFAULT_RULES,
}

DEFAULT_BRANDS_FILE = {
    "_comment": "Report grouping only (never changes categories). First match wins; match is a case-insensitive regex on the cleaned merchant string.",
    "brands": DEFAULT_BRANDS,
}

DEFAULTS = {
    "categories": DEFAULT_CATEGORIES,
    "owners": DEFAULT_OWNERS,
    "accounts": DEFAULT_ACCOUNTS,
    "settings": DEFAULT_SETTINGS,
    "rules": DEFAULT_RULES_FILE,
    "brands": DEFAULT_BRANDS_FILE,
}


def resolve_project_dir(arg="", tool_config=None):
    for cand in (arg, (tool_config or {}).get("project_dir", ""), os.environ.get("TMS_PROJECT_DIR", "")):
        if cand:
            return os.path.abspath(os.path.expanduser(cand))
    raise ValueError("project_dir is required (argument, tool config 'project_dir', or env TMS_PROJECT_DIR)")


def load(project_dir, name):
    path = os.path.join(project_dir, "config", name + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return DEFAULTS[name]


def is_bill(category):
    """Whether a category is a fixed bill. Config files written before this setting existed fall back to the defaults."""
    if "bill" in category:
        return bool(category["bill"])
    return any(c.get("bill") for c in DEFAULT_CATEGORIES if c["name"] == category["name"])


def save(project_dir, name, value):
    """Replace one config file in a single step, so that a reader never sees half of it."""
    folder = os.path.join(project_dir, "config")
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".%s-" % name, suffix=".json", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2)
            f.write("\n")
        os.replace(tmp, os.path.join(folder, name + ".json"))
    except BaseException:
        os.unlink(tmp)
        raise


def write_defaults(project_dir):
    """Create any missing config file from the defaults. Never overwrites an existing file."""
    cfg_dir = os.path.join(project_dir, "config")
    os.makedirs(cfg_dir, exist_ok=True)
    created = []
    for name, value in DEFAULTS.items():
        path = os.path.join(cfg_dir, name + ".json")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(value, f, indent=2)
                f.write("\n")
            created.append(name + ".json")
    return created


def db_path(project_dir):
    return os.path.join(project_dir, "data", "trendmyspend.sqlite")


def statements_dir(project_dir, override=""):
    raw = override or load(project_dir, "settings").get("statements_dir", "statements")
    raw = os.path.expanduser(raw)
    return raw if os.path.isabs(raw) else os.path.join(project_dir, raw)
