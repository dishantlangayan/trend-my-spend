# CLAUDE.md

TrendMySpend: a personal spend-analysis app built on Solace Agent Mesh (SAM). Python toolset + two workflows + two agents + a local browser app.
Read `README.md` for the user-facing picture and `docs/ARCHITECTURE.md` for how the pieces fit.

## Hard rules

- **Never commit or print financial data.** `statements/`, `data/`, `config/`, `reports/`, `*.pdf`, `*.csv` and `*.sqlite` are
  git-ignored and must stay that way. Do not paste real merchant names, amounts, names, card or account numbers into code,
  tests, docs, commit messages or issues. Tests use invented data (`scripts/make_demo_data.py`).
- **Anything a tool returns reaches the agents' language model.** Keep tool results minimal; do not add raw descriptions, names or
  account numbers to them without a reason. The README states this to users; keep it accurate.
- **Never run `sam config apply --prune`.** It can delete resources that are not in the manifest.
- Do not hand-edit generated `sam/agents/*.yaml` or `sam/workflows/*.yaml`; edit the `*.yaml.tmpl` and run
  `python3 scripts/render_sam.py`. The templates carry `__PROJECT_DIR__`.
- Do not write personal details (employer, card numbers, account ids) into defaults in `config.py` or `default_rules.py`.
  Personal values belong in the user's `config/*.json`.
- Use the SAM authoring skills (installed under `.claude/skills/` with `sam ai-assistance skill install --target claude`) before
  writing agent, workflow or toolset YAML. Do not write node syntax from memory.

## Layout

- `sam/toolsets/trendmyspend/src/src/trendmyspend/`: `__main__.py` (tool definitions, thin), `ops.py` (what each tool does),
  `db.py` (schema, ingest, coverage), `parsers/` (one module per statement format), `classify.py` (transaction typing),
  `categorize.py` and `default_rules.py` (rules, merchant map, decision-model answers), `reimburse.py`, `report.py` with
  `report_html.py` and `report_year_html.py` (self-contained HTML reports), `analyze.py` (read-only queries).
- `sam/workflows/tms-analyze-statements`, `tms-categorize`; `sam/agents/tms-steward` (writes), `tms-analyst` (read-only by prompt).
- `scripts/watch_statements.py` (folder watcher, standard library only) and `scripts/sam_events.py` (the only code that knows SAM's broker).
- `app/`: the browser app, standard library only. `core.py` loads the toolset's modules without the SAM SDK (so never import `ops`, the
  parsers or `__main__` there), `data.py` (everything the page shows), `chat.py` (the only code that knows SAM's local address),
  `server.py` (routes and access rules), `static/` (the page: Preact and htm vendored, no build step; figures in `calc.js`).
  `trendmyspend/manage.py` holds every change a person makes in the app, each with what undo needs.
- `sam/tests/test_synthetic.py`, `test_watcher.py` and `test_app.py` are the public tests. `sam/tests/private/` is git-ignored (needs real statements).

## Conventions

- Money is integer cents, debit-positive (refunds and deposits are negative). Tools that return dollars say so in the field name.
- Months are assigned by transaction date. Spend types: purchase, refund, loan_payment, fee, interest. Card payments and
  transfers between own accounts are not spend.
- Categorization precedence: merchant map (user answers, then model answers) > ordered regex rules in `config/rules.json` >
  uncategorized. `category_source = manual` is never overwritten. A rule may carry a `type` to retype rows (one way).
- Ingest is idempotent by file SHA-256. A statement that fails its own reconciliation checks is refused and reported.
  A refused file is not retried by later scans; an explicit `ingest_statement` on its path tries it again.
- Overlapping TD CSV exports: per day, the export with the latest end date wins, whatever the load order.
- Replacing rows must never silently lose what a person recorded on them (claim tags, manual categories, linked repayments).
- `scan` starts a run record and `finalize` closes it (`runs`, `run_files`). Anything else that loads files should do the same.
- The decision model receives only the cleaned merchant string. Answers under 0.8 confidence, or "Unsure", are never saved.
- Reports are one HTML file: Python embeds JSON, vanilla JS renders and filters in the browser. No external scripts, fonts or
  images. Anything embedded in the page must be escaped (`</script>`); render untrusted text with `textContent` or `esc()`.
- Reports and `spend_query` must surface statement gaps; never present a partial period as complete.
- The app listens on 127.0.0.1 only. Keep the Host, Origin and `X-TrendMySpend` checks on every route, and the content security policy.
- The app's dashboards and settings never call a model. In `chat.py` only the reply text may leave the module: SAM's stream also carries
  the agent's instructions and tool results.
- A new tool that writes goes into `toolsetExcludedTools` of `tms-analyst.yaml.tmpl` and `WRITE_TOOLS` in `app/chat.py` (`test_app.py` checks).
- A tool returns problems as results (`ToolResult.error`), it does not raise through the SDK.

## Commands

```bash
python3 scripts/render_sam.py                                       # generate sam/agents/*.yaml and sam/workflows/*.yaml
PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_synthetic.py
PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 sam/tests/test_watcher.py
python3 sam/tests/test_app.py                                       # the app; the page's figures need Node
python3 app                                                         # run the app at http://127.0.0.1:8765
python3 scripts/watch_statements.py check                           # what the watcher would send; sends nothing
PYTHONPATH=sam/toolsets/trendmyspend/src/src python3 -m trendmyspend --schema   # tool schemas (needs sam-tool-sdk)
cd sam && sam config plan -m manifest.yaml && sam config apply -m manifest.yaml   # deploy; no --prune
```

## Adding things

- **Statement format:** new module in `parsers/` (`matches`, `find_period`, `parse` returning transactions and reconciliation
  checks), register in `parsers/registry.py`, add an account-name case in the report JS `acctName()` helper in `report_html.py` and in `account_name()` in `app/data.py`.
  Test it against a real statement locally, but add only invented fixtures to the repo.
- **Tool:** add the function in `ops.py` (plain Python, testable), a thin `@TrendMySpendTools.register_tool` wrapper in
  `__main__.py` with a full docstring (the SDK builds the schema from it; `dict`, `list[X]`, str, int, float, bool only), and a
  case in `test_synthetic.py`.
- **Report section:** change `report_html.py` (monthly) or `report_year_html.py` (yearly); the yearly template reuses the
  monthly CSS and helper JS by slicing, so keep the `<style>` block and the `var SPEND=` ... `/* ---------- sections` span intact.
