# Architecture

![TrendMySpend architecture: tms-steward delegates to the tms-analyze-statements and tms-categorize workflows; agents and workflows call the 22 Python tools of the trendmyspend toolset, which alone reads and writes statements, config, the SQLite database and HTML reports; a language model drives the agents and a decision model sees one merchant name per call](architecture.svg)

Reading it: you talk to one of two agents. The steward loads and categorizes statements (delegating bulk work to the
`tms-analyze-statements` workflow, or to `tms-categorize` for merchants alone) and the analyst only answers questions and builds reports. Everything that touches numbers goes through the local
Python toolset, which alone reads and writes your statements, database, config and reports. The decision model is the only external
model call in the pipeline and sees one cleaned merchant name at a time.

## Why the work is in tools, not agents

Heavy work (parsing, reconciliation, categorization, aggregation) is deterministic Python in one toolset. Agents and workflows
call it and relay summaries, so numbers always come from code, never from a model. The only model call in the pipeline is the
decision node in `tms-categorize`, which sees one cleaned merchant string at a time.

## Data model (SQLite)

`accounts`, `statements` (one row per loaded file, with SHA-256, period and the dates it covers), `transactions`
(amount in cents, debit-positive; `txn_type`, `category`, `category_source`, `paid_by`, `beneficiary`, `reimbursement_status`,
`claim_label`), `transfer_links` (bank transfers matched to card payments), `merchant_map` (answers by merchant, origin user or
llm), `reimbursements` (amounts linked to payroll deposits), `runs` and `run_files` (what each run did, see below).

## Ingest

Each parser identifies a statement by its content, extracts rows, and returns checks that must reconcile to the statement's
own summary (previous balance plus rows equals new balance, credits equal payments plus credits, and so on). A file that fails is
refused with the failing checks. Coverage is tracked per account and day, so reports can say which months are incomplete.

A refused file (it does not reconcile, or cannot be parsed) is remembered by content hash and left out of later runs until you
ask for that file again. A corrected copy has a different hash, so it is picked up as new. A file that failed for a reason outside
itself, such as a CSV with no account mapped, stays new and is tried again.

When TD CSV exports overlap, the export with the latest end date wins for each day it covers. Loading an older export only fills in
days that no newer export covers, so the order in which files are loaded does not matter.

When a newer export or a PDF statement replaces rows, claim tags, manual categories and linked repayments move to the same
transaction in the new file (same text and amount, within two days). If one has no counterpart, the file is not loaded and the
outcome is `would_lose_tags`; it is tried again on later runs, and `force` loads it without those tags. A repayment whose deposit
is missing is never dropped.

## Run records

Each scan starts a row in `runs`; each file's outcome goes to `run_files`; `finalize_ingest` closes the run as `loaded`,
`nothing_new` or `needs_attention`. A run that never got that far is marked `interrupted` when the next one starts, and
`report_month` stays empty until the monthly report is built. With no month given, the report covers the latest month among the
files just loaded (a statement counts for the latest month it covers at least half of), else the latest finished month with data.

## Categorization

1. Merchant map (your answers, then decision-model answers at or above 0.8 confidence).
2. Ordered regex rules in `config/rules.json`; a rule can also retype a row (deposit to income, own-account move to transfer).
3. Otherwise uncategorized, and listed for review.

Beneficiary (personal or household) follows each category's default. Reimbursable business-trip expenses are tagged only when you
confirm them, are excluded from spend by default, and are repaid through a payroll deposit.

## Reports

`report.py` gathers rows, coverage, claims and data-quality facts into JSON and embeds it in a template. The page renders every
chart and recalculates every filter (Me, Partner, Personal, Household, business expenses, income) in the browser, so one file
works offline. The yearly template shares the monthly CSS and helper JS. Merchant lists group store variants by brand
(`config/brands.json`) so refunds net against purchases.

## SAM specifics

- Agent and workflow YAML are templates (`*.yaml.tmpl`); `scripts/render_sam.py` fills in your project folder.
- Workflows and decision nodes are Early Access. A map's item is `{{_map_item}}` and its output is an object keyed by item, which
  `apply_merchant_decisions` unwraps.
- `tms-analyst` is read-only: `toolsetExcludedTools` takes the toolset's write tools away from it. It can still build the HTML reports.

## Browser app

`python3 app` serves one page on 127.0.0.1. The server imports the toolset's modules directly, so the page, the reports and the agents
share the same database, rules and names. It uses only the standard library and leaves parsing to the workflow.

- `GET /api/state` sends every loaded spending row (no raw descriptions) plus coverage and settings. The browser filters and adds up, which
  is why any year, filter or comparison across years is instant. `GET /api/version` changes when the database or a config file does, so an
  open page refreshes after a statement run.
- Changes go through `trendmyspend/manage.py`. Each returns what undo needs. Config files are replaced in one step.
- Access: the Host header must be this address, other origins are refused, every change needs a custom header that other sites cannot
  send, and no cross-origin permission is ever given. The page may load nothing from outside.
- "Usual" is the median of the six nearest full months. A month is full when it is over and no account in use by then has a gap. For a
  month with gaps, the compared months count only the accounts and days loaded in it.
- Chat: `app/chat.py` finds `tms-analyst` in SAM Desktop's `agentCards`, posts the question to `message:stream` and reads the answer from
  `sse/subscribe`. Only reply text is passed on. If SAM has not accepted the question there, `sam task send` takes over; once it has, a
  question is never sent twice.
- Dropped files are written under a hidden name and then renamed, so the watcher never sees half a file. Nothing is overwritten.

## Event trigger

`sam/entrypoints/tms-statements-dropped.yaml` starts `tms-analyze-statements` when an event arrives on
`tms/statements/dropped/v1`. The payload's fields become the workflow's inputs, so `{"month": "2026-09"}` sets
`workflow.input.month`. With empty broker settings it uses SAM Desktop's built-in broker, which asks for no login: any program on
the machine can start a run, so events carry no financial details.

`scripts/watch_statements.py` publishes the event. It polls the statements folder, hashes the files, and treats a hash that is in
neither `statements` nor `run_files` as new. The database is its only memory, so a restart is also a rescan. It reads the database
without writing to it and imports nothing from the toolset, so it runs on plain Python.

- The payload is an empty object. With a month, the scan would skip new statements of other months.
- It waits for 15 seconds without a change in the folder. If a copy stalls longer, the partial file may be read; the finished file
  has another hash, so it starts another run.
- It sends nothing while the latest run has no `report_month`, for up to 15 minutes after that run started.
- The broker accepting an event does not prove a run started. If the files are still new and no run is in progress three minutes
  later, it sends again, three times at most for the same files.
- `scripts/sam_events.py` holds all the code that knows the broker. Its protocol is undocumented, and the port is read from SAM's log.

## Not built

A bake-off of the hosted decision model against a local model. Parsers for other issuers.
