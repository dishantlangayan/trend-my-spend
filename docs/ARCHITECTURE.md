# Architecture

```mermaid
flowchart LR
  you(["You<br/>chat in SAM"])

  subgraph local["Your machine: local only, git-ignored"]
    direction TB
    stm[("statements/<br/>PDF and CSV")]
    db[("data/<br/>SQLite")]
    cfg[/"config/<br/>rules, owners, brands"/]
    rep[/"reports/<br/>monthly and yearly HTML"/]
  end

  subgraph sam["Solace Agent Mesh"]
    subgraph agents["Agents (driven by the language model set as 'general')"]
      direction TB
      steward["tms-steward<br/>load, categorize, review,<br/>tag reimbursements"]
      analyst["tms-analyst<br/>questions and reports<br/>read-only"]
    end
    subgraph wf["Workflows (no language model except the decision node)"]
      direction LR
      analyze["tms-analyze-statements<br/>scan, ingest, match transfers,<br/>categorize, build reports"]
      categorize["tms-categorize<br/>decision node per merchant"]
      analyze --> categorize
    end
  end

  subgraph tools["Toolset trendmyspend: Python, runs locally, 22 tools"]
    direction TB
    parsers["Parsers<br/>TD Visa, Walmart MC,<br/>TD chequing, Home Depot"]
    cat["Categorize<br/>rules, merchant map"]
    reimb["Reimbursements"]
    reports["Reports<br/>monthly, yearly"]
    query["Queries<br/>spend_query,<br/>find_transactions"]
  end

  dm{{"Decision model<br/>sees merchant names only"}}

  you --> agents
  agents -->|"analyze statements"| wf
  agents --> tools
  wf --> tools
  categorize -->|"cleaned merchant name"| dm
  tools <--> local

  classDef agent fill:#e8f1fd,stroke:#2a78d6,color:#0b0b0b
  classDef flow fill:#fdf0e8,stroke:#d95926,color:#0b0b0b
  classDef tool fill:#eef7ee,stroke:#2f7d32,color:#0b0b0b
  classDef data fill:#f4f3ee,stroke:#898781,color:#0b0b0b
  classDef ext fill:#fff4d6,stroke:#b58900,color:#0b0b0b
  class steward,analyst agent
  class analyze,categorize flow
  class parsers,cat,reimb,reports,query tool
  class stm,db,cfg,rep data
  class dm ext
  style local fill:#f4f3ee,stroke:#898781,stroke-width:2px
  style sam fill:#f6f9ff,stroke:#2a78d6,stroke-width:2px
  style agents fill:#e8f1fd,stroke:#2a78d6,stroke-dasharray:4 3
  style wf fill:#fdf0e8,stroke:#d95926,stroke-dasharray:4 3
  style tools fill:#eef7ee,stroke:#2f7d32,stroke-width:2px
```

If the diagram does not render in your viewer, see [architecture.png](architecture.png).

Reading it: you talk to one of two agents. The steward loads and categorizes statements (delegating bulk work to the
`tms-analyze-statements` workflow) and the analyst only answers questions. Everything that touches numbers goes through the local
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
llm), `reimbursements` (amounts linked to payroll deposits).

## Ingest

Each parser identifies a statement by its content, extracts rows, and returns checks that must reconcile to the statement's
own summary (previous balance plus rows equals new balance, credits equal payments plus credits, and so on). A file that fails is
refused with the failing checks. Coverage is tracked per account and day, so reports can say which months are incomplete.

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
- `tms-analyst` is read-only by instruction; the toolset exposes all tools to any agent that lists it.

## Not built

Phase 2: a folder watcher that publishes an event to a Solace broker and triggers the workflow. A bake-off of the hosted
decision model against a local model. Parsers for other issuers.
