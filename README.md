# TrendMySpend

Personal spend analysis on [Solace Agent Mesh](https://solace.com/products/agent-mesh/) (SAM). You drop your monthly
credit card and bank statements into a folder; TrendMySpend loads them into a local SQLite database, categorizes every
transaction, tracks business expenses your employer will repay, and builds self-contained HTML reports (monthly and
yearly) with a Me / Partner / household filter. You can also ask questions in chat ("what did we spend on dining in
Q3?").

**Your data never goes into this repository.** Statements, the database, your personal config and the generated
reports stay on your machine and are git-ignored. The repository holds only code, templates and documentation, so
anyone can run it on their own statements with their own rules.

![TrendMySpend at a glance: you chat with a steward or analyst agent in Solace Agent Mesh on your desktop; the steward hands statement loading to workflows, which ask a decision model to categorize unknown merchants by name only; agents and workflows call a local Python toolset that alone reads and writes your statements, SQLite database and HTML reports](docs/overview.svg)

For the individual tools and workflow steps, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

> **Choose the model behind the agents with care.** The `tms-steward` and `tms-analyst` agents run on the language model
> configured as the `general` provider in SAM, and whatever a tool returns to them (merchants, amounts, dates, account ids,
> statement file names) is sent to that model. Point `general` at a model you trust with this data, for example one that runs
> locally or one covered by your organization's agreement. Details in
> [Your data and what leaves your machine](#your-data-and-what-leaves-your-machine).

## What is in the box

| Piece | What it does |
|---|---|
| Toolset `trendmyspend` (`sam/toolsets/trendmyspend`) | 22 Python tools: scan and load statements, categorize, reimbursements, reports, spend queries. All the real work happens here. |
| Workflow `tms-analyze-statements` | Scan, load new files one at a time, match transfers, categorize with rules, then the decision model, then build the monthly and yearly reports. |
| Workflow `tms-categorize` | Asks a hosted decision model to categorize merchants the rules could not place. Only the cleaned merchant name is sent, never an amount, date, name or account number. Answers below 0.8 confidence are not saved. |
| Agent `tms-steward` | You talk to it to load statements, review uncategorized merchants, tag reimbursable trips and record repayments. |
| Agent `tms-analyst` | You talk to it to ask spending questions and get reports. Read-only. |
| App (`app/`) | A page in your browser: dashboards for any year, sorting of new merchants, settings, and chat with `tms-analyst`. |

Statement formats supported today: TD Aeroplan Visa (PDF), Walmart Rewards Mastercard (PDF), TD chequing (PDF and the web
CSV export), Home Depot Canada card issued by Citi (PDF; only purchase rows have been checked against a real
statement). Other issuers need a parser, see [Adding a statement format](#adding-a-statement-format).

## How a run works

You start a run from chat, as below, or let the [folder watcher](#start-a-run-by-dropping-a-file) start one when you drop a file.

1. Drop statement files in the `statements/` folder. Sub-folders are fine (for example one per card); files are recognized by their content, not by folder or file name.
2. In SAM, chat with **tms-steward**: "analyze all statements", "analyze the January statements" or "analyze the TD Visa statements for January". A month picks every statement whose period overlaps it, and a card name narrows by folder, file name or format.
3. tms-steward hands the job to the **tms-analyze-statements** workflow and reports what happened: each file's outcome,
   merchants the model was unsure about (you decide those), statement gaps by account and date, and the report files.
4. Open `reports/monthly-YYYY-MM.html` and `reports/yearly-YYYY.html` in a browser.
5. Chat with **tms-analyst** for questions: "compare September and October dining", "show the Zara purchases and refunds".

Re-running is safe: a file is recognized by its content hash and never loaded twice, a refused file is not tried again until you
ask for it, and a category you set by hand is never overwritten. If you name no month, the monthly report is for the month of the
statements just loaded. Each run's outcome is kept in the local database.

## Set it up

You need SAM Desktop with the `sam` CLI, Python 3.10+, and a decision model registered in SAM.

```bash
git clone <this repository> TrendMySpend && cd TrendMySpend

# 1. Generate the agent and workflow YAML for your machine (they hold the absolute path to this folder)
python3 scripts/render_sam.py

# 2. Create your config (rules, categories, owners) and the database. Safe to repeat; never overwrites.
#    Easiest is to deploy first (step 4) and ask tms-steward to run init_project; or copy config.example/ to config/.
cp -R config.example config

# 3. Register a decision model in SAM (modelType: decision) with the alias  tms-decision
#    (the alias is set in sam/workflows/tms-categorize.yaml.tmpl under decision.model_alias)

# 4. Deploy (from the sam/ folder). Do not pass --prune.
cd sam && sam config plan -m manifest.yaml && sam config apply -m manifest.yaml
```

Then edit `config/` for yourself:

- `config/owners.json`: who paid. Map a card's last four digits (for a shared card) or an account id to `me` or
  `partner`, and rename the labels (`"labels": {"me": "Alex", "partner": "Sam"}`).
- `config/accounts.json`: a bank CSV has no account number, so map its file name to an account id.
- `config/settings.json`: `statements_dir` (default `statements`) and `payroll_regex`, a regex for your employer as it
  appears on bank deposits so your pay is typed as income.
- `config/rules.json`: ordered regex rules that categorize merchants (first match wins). Add rules yourself or ask
  tms-steward to ("always treat X as Y").
- `config/brands.json`: groups store-name variants (ZARA RIDEAU, ZARA.COM MONTREAL) into one brand in the reports so a
  refund booked under another name still nets against its purchase. Reporting only; it never changes categories.

### Start a run by dropping a file

The watcher starts `tms-analyze-statements` when new statements appear in the statements folder. Deploy first (step 4), then from
the repository root:

```bash
python3 scripts/watch_statements.py check      # what is waiting and whether SAM answers; sends nothing
python3 scripts/watch_statements.py install    # macOS: watch in the background, now and after every login
```

`uninstall` removes it, and with no argument it watches in the terminal until Ctrl+C.

- It waits until the folder has been unchanged for 15 seconds, so files dropped together make one run.
- It compares files with the database, so files dropped while your computer or SAM Desktop was off are picked up later. SAM Desktop
  must be open for a run to start.
- A file that was refused or hit an error is not sent again. Fix the cause (for example map the CSV's account), then ask
  tms-steward to analyze it.
- If a run never starts, it sends the event at most three times and says so in `data/watcher.log`.
- The monthly report covers only the latest month you dropped. Ask tms-analyst for the others.
- The background watcher keeps using the Python you installed it with. If you remove or upgrade that Python, run `install` again.
- It reaches SAM Desktop's built-in broker in a way Solace does not document (tested on 2.542.1), so a SAM update may break it.

### Try it with invented data first

```bash
python3 scripts/make_demo_data.py statements
```

This writes a fictional bank CSV. Add the two settings it prints (an account mapping and `payroll_regex`), deploy, and
ask tms-steward to analyze the statements. It leaves two restaurants uncategorized on purpose so you can see the review
step.

## The app

```bash
python3 app        # opens http://127.0.0.1:8765; Ctrl+C stops it
```

It needs Python 3.10 or later and nothing to install. Everything except the chat works without SAM Desktop.

- **Overview:** a year and one of its months, with everyday spending apart from fixed bills. Pick any loaded year at the top. Click a
  month, day, category or merchant to get to the transactions behind it. "Print or save PDF" prints what you see; choose "Save as PDF"
  in the print window.
- **Explore:** every category or merchant by month, coloured by how far it is from your usual.
- **To sort:** merchants nothing could place, one at a time, with the decision model's best guess. Untick "Remember" to sort only what is waiting.
- **Settings:** saved merchants and the names they are shown under, rules, which categories are fixed bills, who uses which card, and
  statements (drop files here; the [folder watcher](#start-a-run-by-dropping-a-file) loads them).
- **Ask a question:** chat with `tms-analyst`.

"Usual" is the median of the six full months closest to the month you look at. When a month is missing statements, both sides count
only the accounts and days that are loaded, so the comparison stays fair.

The chat uses SAM Desktop's local address, which Solace does not document for this (tested on 2.542.1), so a SAM update may break it. The
app then falls back to the documented `sam task send` command, where the answer arrives in one piece.

If you deployed the agents before the app existed, run `python3 scripts/render_sam.py` and deploy again: `tms-analyst` then loses the
tools that change data. The chat tells you while that is still to do.

## Sample prompts

Say these to **tms-steward** (loads, categorizes, tags) or **tms-analyst** (questions and reports, read-only).

**Load and categorize**

- "Analyze all statements."
- "Analyze the January statements." (a month picks every statement whose period overlaps it)
- "Analyze the TD Visa statements for January." (a card name narrows by folder, file name or format)
- "Review uncategorized merchants." (shows a table, 25 at a time; answer with "1 Shopping, 2 Travel, 3 skip" or by name)
- "Always treat anything with KLARNA in the name as Shopping (General)." (saves a rule)
- "PAYBYPHONE and PARK INDIGO are Transportation."

**Tag business expenses your employer will repay**

Nothing is tagged until you confirm it, and tagged expenses are left out of your spend by default.

1. "Find reimbursable expenses for the Sydney trip, June 2 to June 10." It lists the likely candidates (hotels, flights, airport, taxis, meals) with an id, date, merchant and amount, and says which look personal.
2. "Tag ids 412, 415 and 431 as the 2026-06 Sydney trip. Skip the rest." Use any label you like; it groups the claim.
3. "The Sydney claim is submitted." (marks it claimed)
4. "The company will not repay the parking." (written off; it then counts as personal spend)
5. When the money arrives inside a pay deposit: "Record the Sydney reimbursement." It shows the deposits around the pay date for you to pick, then links the amount and says what is still owed.
6. "Which expense claims are still open?" (spent, repaid, awaited and age; claims open over 60 days are flagged)

To add an expense you missed to an existing claim, say "Add id 440 to the 2026-06 Sydney trip." A trip that spans two statements works the same way: tag the first part now and the rest after the next statement loads. Record the repayment only after every expense is tagged.

**Ask questions (tms-analyst)**

- "How much did we spend on dining last month?"
- "Compare September and October by category."
- "Show the Zara purchases and refunds this year." (refunds net against purchases by brand)
- "What did Sam spend on household costs in Q3?"
- "What did the Sydney trip cost in total?" (includes reimbursable expenses)
- "Build the October report." / "Build the 2026 yearly report."

Answers say when a statement is missing for the period, so a partial month is never presented as complete.

## Your data and what leaves your machine

- Local only, git-ignored: `statements/`, `data/` (SQLite), `config/`, `reports/`, and any `*.pdf` or `*.csv`.
- The toolset reads and writes only inside your project folder.
- The app listens only on your own computer (127.0.0.1) and refuses requests from other websites. Its dashboards, sorting and settings
  send nothing to any model. Only a question you type in its chat goes to `tms-analyst`, with the month and filters on your screen. The
  conversation is kept in `data/chat.json` until you choose "Start over".
- The decision model (used by `tms-categorize`) sees only the cleaned merchant string (for example `CANADIAN TIRE #`).
- **The agents' language model sees every tool result you ask for.** `tms-steward` and `tms-analyst` are driven by the model
  configured in SAM (the `general` provider), and what a tool returns is part of that conversation. That includes review
  tables (merchant, amount, dates, a sample of the raw description), reimbursement candidates (merchant, amount, who paid, account
  id), query results and transaction rows, and the file paths and names of statements. Statement PDFs, the database and the HTML
  reports are never sent; parsing, categorizing by rules and report building run locally in the toolset. The workflow
  `tms-analyze-statements` calls no language model except the decision node.

> **If that exposure matters to you, point the `general` provider at a model you trust with this data (for example one that
> runs locally or under your organization's agreement).** This is a setting in SAM, not in this repository, and it is worth
> deciding before you load real statements. The decision model used by `tms-categorize` is configured separately (alias
> `tms-decision`) and receives only merchant names.

- The HTML reports embed your transactions in the page so filters work offline. Hiding income in a report is visual only;
  the data is still in the file. Share a report only if you are happy to share its transactions.

## Conventions worth knowing

- Money is integer cents, debit-positive. Months are assigned by transaction date. Card payments and transfers between
  your own accounts are not spending.
- Categorization order: your merchant answers, then ordered rules, then uncategorized. Reimbursable business expenses
  are tagged only when you confirm them, are left out of spend by default, and are tracked per claim until a payroll
  deposit repays them.
- Reports flag every month and account with missing statements. Totals for those months are understated, and the
  reports and the analyst say so rather than hide it.

## Adding a statement format

A parser is one module in `sam/toolsets/trendmyspend/src/src/trendmyspend/parsers/` with `matches(first_page)`,
`find_period(text)` and `parse(path)`, returning transactions plus checks that must reconcile to the statement's own
totals (previous balance plus rows equals new balance). Register it in `parsers/registry.py`, and map its account to
a person in `config/owners.json`. Use `homedepot_citi.py` as a compact example. A statement that does not reconcile is
refused and reported, never loaded wrong.

## Tests

```bash
pip install pdfplumber sam-tool-sdk
PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_synthetic.py
PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_watcher.py
python3 sam/tests/test_app.py
```

`test_synthetic.py` runs the whole pipeline on invented data (load, categorize, refund netting, filters, reports,
queries). `test_watcher.py` tests the folder watcher with a stand-in for SAM's broker. `test_app.py` tests the app with a stand-in for SAM's
local address. Tests that need real statements are not in the repository.

## Repository layout

```
README.md  CLAUDE.md  docs/ARCHITECTURE.md
app/                the browser app: server.py, data.py, chat.py and the page in static/
scripts/            render_sam.py (YAML for your machine), make_demo_data.py (fictional statements),
                    watch_statements.py (folder watcher), sam_events.py (sends its event to SAM)
config.example/     starter config; copy to config/ and edit
sam/manifest.yaml   what `sam config apply` deploys
sam/agents/         *.yaml.tmpl templates (rendered to *.yaml by scripts/render_sam.py)
sam/workflows/      *.yaml.tmpl templates
sam/entrypoints/    the event trigger for the analysis workflow
sam/toolsets/trendmyspend/src/   the Python toolset (parsers, categorization, reports, queries)
sam/tests/          public tests on invented data
```

## Status and limits

The app, and starting a run from chat or by dropping a file, are built; the background watcher is macOS only. Not built: a model bake-off, parsers for other issuers.
SAM workflows and decision nodes are Early Access features and may change. Hardcoded starter rules reflect Canadian (Ontario) merchants; edit `config/rules.json` for yours.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
