"""TrendMySpend toolset: one executable, several tools (provider pattern)."""
from sam_tool_sdk import DynamicToolProvider, ToolResult, provider_cli, ConfigSchemaField

from . import config, ops


class TrendMySpendTools(DynamicToolProvider):
    @property
    def config_schema(self):
        return [ConfigSchemaField(
            key="project_dir", type="string",
            description="Absolute path of the TrendMySpend project folder (holds config/ and data/). "
                        "Optional: tools also accept project_dir as an argument.").to_dict()]

    def create_tools(self, tool_config=None):
        return []


def _wrap(fn, message):
    try:
        return ToolResult.ok(message, data=fn())
    except Exception as e:  # tools report problems as results instead of crashing the run
        return ToolResult.error("%s: %s" % (type(e).__name__, e), code="TOOL_ERROR")


@TrendMySpendTools.register_tool
async def check_environment(self, tool_config: dict = None) -> ToolResult:
    """Report the Python, pdfplumber and SQLite versions available to the toolset."""
    return _wrap(ops.environment, "environment ok")


@TrendMySpendTools.register_tool
async def init_project(self, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Create the config files (without overwriting) and the SQLite database for a project folder.

    Args:
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.init_project(config.resolve_project_dir(project_dir, tool_config)), "project initialized")


@TrendMySpendTools.register_tool
async def scan_statements(self, project_dir: str = "", statements_dir: str = "", month: str = "", match: str = "", tool_config: dict = None) -> ToolResult:
    """List statement files in the statements folder and all its sub-folders with detected format, period and ingest status. Files are identified by content, so folder and file names do not matter. Starts a new run record. Files refused by an earlier run are listed in refused_files and left out of paths_to_ingest.

    Args:
        project_dir: Absolute path of the TrendMySpend project folder.
        statements_dir: Folder to scan. Defaults to the statements_dir in config/settings.json.
        month: Optional YYYY-MM. Only statements whose period overlaps this month are listed.
        match: Optional text, case-insensitive. Only files whose path (folder and file name) or detected format contains it are listed, for example visa, walmart, homedepot or td_bank.
    """
    return _wrap(lambda: ops.scan(config.resolve_project_dir(project_dir, tool_config), statements_dir, month, match), "scan complete")


@TrendMySpendTools.register_tool
async def ingest_statement(self, path: str, project_dir: str = "", force: bool = False, tool_config: dict = None) -> ToolResult:
    """Parse one statement file, check it reconciles to its own totals, and load it into the database. The outcome is added to the run record. Calling it on a file listed in refused_files tries that file again.

    Args:
        path: Full path of the statement PDF or bank CSV.
        project_dir: Absolute path of the TrendMySpend project folder.
        force: Re-ingest even if this exact file was loaded before, and load a file whose outcome was would_lose_tags, dropping those tags.
    """
    return _wrap(lambda: ops.ingest_one(config.resolve_project_dir(project_dir, tool_config), path, force), "ingest complete")


@TrendMySpendTools.register_tool
async def finalize_ingest(self, project_dir: str = "", month: str = "", tool_config: dict = None) -> ToolResult:
    """Match bank transfers to card payments and report a database summary and, for a month, statement coverage. Closes the run record and returns it as run: status (loaded, nothing_new or needs_attention), each file's outcome, and files still refused from earlier runs.

    Args:
        project_dir: Absolute path of the TrendMySpend project folder.
        month: Optional YYYY-MM to include a coverage check.
    """
    return _wrap(lambda: ops.finalize(config.resolve_project_dir(project_dir, tool_config), month), "finalize complete")


@TrendMySpendTools.register_tool
async def coverage_report(self, month: str, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Show which days of a month each account has statement data for, and any gaps.

    Args:
        month: Month to check, formatted YYYY-MM.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.coverage_report(config.resolve_project_dir(project_dir, tool_config), month), "coverage computed")


@TrendMySpendTools.register_tool
async def categorize_transactions(self, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Apply the categorization rules and the learned merchant map to every spend transaction, and report coverage.

    Run this after ingesting statements. Safe to repeat. Never overwrites manual overrides.

    Args:
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.categorize_all(config.resolve_project_dir(project_dir, tool_config)), "categorization complete")


@TrendMySpendTools.register_tool
async def list_unclassified_merchants(self, limit: int = 50, offset: int = 0, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """List merchants that no rule or saved answer could categorize, largest total amount first, with counts, a sample description and the decision model's last low-confidence suggestion. The result includes markdown_table, a finished table to show the user exactly as it is.

    Args:
        limit: Maximum number of merchants to return.
        offset: How many merchants to skip, to page through a long list (0 for the first batch).
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.list_unclassified(config.resolve_project_dir(project_dir, tool_config), limit, offset), "unclassified merchants listed")


@TrendMySpendTools.register_tool
async def set_merchant_category(self, merchant: str, category: str, origin: str = "user", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Save a category for one merchant (all its past and future transactions) and apply it now.

    Args:
        merchant: The merchant_norm value exactly as returned by list_unclassified_merchants.
        category: One of the configured category names, for example Groceries or Dining & Takeout.
        origin: 'user' when the person decided, 'llm' when a model decided.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.set_merchant_category(config.resolve_project_dir(project_dir, tool_config), merchant, category, origin), "merchant category saved")


@TrendMySpendTools.register_tool
async def add_category_rule(self, match: str, category: str, note: str = "", position: str = "first", txn_type: str = "", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Add a regex rule (tested case-insensitively against the cleaned merchant string) and re-apply all rules.

    Args:
        match: Regular expression, for example HOME ?DEPOT.
        category: One of the configured category names.
        note: Optional reminder of why the rule exists.
        position: 'first' (default, overrides existing rules) or 'last'.
        txn_type: Optional. Also change matching rows to this type: income, transfer, loan_payment, fee, interest, purchase or refund. Use income for deposits that are not refunds, transfer for moves between the person's own accounts.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.add_category_rule(config.resolve_project_dir(project_dir, tool_config), match, category, note, position, txn_type), "rule added")


@TrendMySpendTools.register_tool
async def apply_merchant_decisions(self, merchants: list[str], decisions: dict, min_confidence: float = 0.8, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Save the decision model's category answers. decisions[i] answers merchants[i]. Answers below min_confidence, outside the spend categories, or 'Unsure' are not saved and are returned for review.

    Args:
        merchants: The merchant strings that were classified, in order.
        decisions: The workflow map's output: one decision node result per merchant, in the same order as merchants (an object holding that list, or the list itself).
        min_confidence: Lowest confidence (0 to 1) accepted without review.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.apply_merchant_decisions(config.resolve_project_dir(project_dir, tool_config), merchants, decisions, min_confidence), "decisions applied")


@TrendMySpendTools.register_tool
async def category_summary(self, month: str = "", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Total spend by category (net of refunds) for one month, or for all loaded data when month is empty.

    Args:
        month: Optional YYYY-MM.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.category_summary(config.resolve_project_dir(project_dir, tool_config), month), "summary computed")


@TrendMySpendTools.register_tool
async def find_reimbursable_candidates(self, start_date: str, end_date: str, categories: list[str] = None, min_dollars: float = 0.0, include_tagged: bool = False, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """List spending between two dates so the person can pick which transactions are reimbursable business expenses. Tags nothing. The result includes markdown_table, a finished table to show the person exactly as it is.

    Args:
        start_date: First day, YYYY-MM-DD.
        end_date: Last day, YYYY-MM-DD.
        categories: Optional category names to limit the list, for example Travel, Dining & Takeout, Transportation.
        min_dollars: Optional minimum absolute amount in dollars.
        include_tagged: Also list transactions that already carry a reimbursement status.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.find_reimbursable_candidates(config.resolve_project_dir(project_dir, tool_config), start_date, end_date, categories, min_dollars, include_tagged), "candidates listed")


@TrendMySpendTools.register_tool
async def tag_reimbursable(self, transaction_ids: list[int], claim_label: str, status: str = "claimable", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Mark transactions the person confirmed as reimbursable, under a claim label such as '2026-10 Toronto trip'. Use status none to remove a tag.

    Args:
        transaction_ids: Transaction ids from find_reimbursable_candidates that the person confirmed.
        claim_label: Name of the trip or claim these belong to.
        status: claimable (default), claimed, written_off or none.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.tag_reimbursable(config.resolve_project_dir(project_dir, tool_config), transaction_ids, claim_label, status), "tagging complete")


@TrendMySpendTools.register_tool
async def update_claim_status(self, claim_label: str, status: str, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Move every not-yet-reimbursed transaction of a claim to claimable, claimed (submitted to the company) or written_off (the person will not be repaid, so it counts as personal spend).

    Args:
        claim_label: The claim label.
        status: claimable, claimed or written_off.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.update_claim_status(config.resolve_project_dir(project_dir, tool_config), claim_label, status), "claim updated")


@TrendMySpendTools.register_tool
async def list_deposits(self, start_date: str, end_date: str, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """List income deposits (salary and similar) between two dates with the reimbursement amount already linked to each, so the person can say which deposit carried a reimbursement.

    Args:
        start_date: First day, YYYY-MM-DD.
        end_date: Last day, YYYY-MM-DD.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.list_deposits(config.resolve_project_dir(project_dir, tool_config), start_date, end_date), "deposits listed")


@TrendMySpendTools.register_tool
async def record_reimbursement(self, claim_label: str, deposit_id: int, amount_dollars: float = 0.0, note: str = "", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Record that part or all of a claim was paid inside a payroll deposit. Income then shows the deposit minus this amount, and a fully repaid claim becomes reimbursed.

    Args:
        claim_label: The claim label.
        deposit_id: The deposit_id from list_deposits that carried the reimbursement.
        amount_dollars: Amount repaid in dollars. Leave 0 to use everything still outstanding on the claim.
        note: Optional note, for example the expense report number.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.record_reimbursement(config.resolve_project_dir(project_dir, tool_config), claim_label, deposit_id, amount_dollars, note), "reimbursement recorded")


@TrendMySpendTools.register_tool
async def reimbursement_report(self, as_of: str = "", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Every claim with its net spending, amount reimbursed, amount still awaited and age in days, flagging claims open more than 60 days.

    Args:
        as_of: Optional date YYYY-MM-DD to measure age from (default today).
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.reimbursement_report(config.resolve_project_dir(project_dir, tool_config), as_of), "report computed")


@TrendMySpendTools.register_tool
async def generate_monthly_report(self, month: str = "", project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Build the self-contained HTML spend report for one month and save it in the project's reports folder. The page has Me / Partner / Both and Personal / Household filters and works offline.

    Args:
        month: Month to report on, formatted YYYY-MM. Leave empty for the month of the statements just loaded, or the latest finished month that has data if the last run loaded nothing.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.generate_monthly_report(config.resolve_project_dir(project_dir, tool_config), month), "report written")


@TrendMySpendTools.register_tool
async def generate_yearly_report(self, year: int = 0, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Build the self-contained HTML yearly spend report (January through the latest month with data) and save it in the project's reports folder. It has the same Me / Partner / Both, Personal / Household and Show income controls as the monthly report, with month-by-month trends, category by month, top merchants (refunds netted by brand) and statement coverage.

    Args:
        year: Four-digit year to report on, for example 2026. Leave 0 for the year of the statements just loaded, or of the latest finished month with data if the last run loaded nothing.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.generate_yearly_report(config.resolve_project_dir(project_dir, tool_config), year), "yearly report written")


@TrendMySpendTools.register_tool
async def spend_query(self, group_by: str = "category", start: str = "", end: str = "", who: str = "both", costs: str = "both",
                      category: str = "", merchant_contains: str = "", include_reimbursable: bool = False, kind: str = "spend",
                      limit: int = 25, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """Answer a spending or income question by totalling transactions. Read-only. Refunds are netted against purchases and the result lists any statement gaps inside the period, which must be passed on to the user.

    Args:
        group_by: How to group: category, month, merchant, brand (store variants merged, so refunds net correctly), who, account, type, or none for one total.
        start: First day, YYYY-MM-DD, or YYYY-MM for the start of that month. Empty for no lower limit.
        end: Last day, YYYY-MM-DD, or YYYY-MM for the end of that month. Empty for no upper limit.
        who: me, partner or both. Who paid, set by the card.
        costs: personal, household or both.
        category: Only this category, exactly as named in the category list.
        merchant_contains: Only merchants whose cleaned name contains this text, case-insensitive.
        include_reimbursable: Include business-trip expenses tagged reimbursable. Default false, matching the reports.
        kind: spend (default) or income.
        limit: Maximum groups returned, at most 200.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.spend_query(config.resolve_project_dir(project_dir, tool_config), group_by=group_by, start=start, end=end, who=who,
                                         costs=costs, category=category, merchant_contains=merchant_contains,
                                         include_reimbursable=include_reimbursable, kind=kind, limit=limit), "spend query done")


@TrendMySpendTools.register_tool
async def find_transactions(self, start: str = "", end: str = "", who: str = "both", costs: str = "both", category: str = "",
                            merchant_contains: str = "", include_reimbursable: bool = True, kind: str = "spend", sort: str = "date",
                            limit: int = 25, project_dir: str = "", tool_config: dict = None) -> ToolResult:
    """List individual transactions matching filters, newest first or largest first. Read-only. Use it to show the rows behind a total.

    Args:
        start: First day, YYYY-MM-DD, or YYYY-MM for the start of that month.
        end: Last day, YYYY-MM-DD, or YYYY-MM for the end of that month.
        who: me, partner or both.
        costs: personal, household or both.
        category: Only this category.
        merchant_contains: Only merchants whose cleaned name contains this text, case-insensitive.
        include_reimbursable: Include business-trip expenses tagged reimbursable. Default true here so every row is visible.
        kind: spend (default) or income.
        sort: date (newest first) or amount (largest first).
        limit: Maximum rows returned, at most 100.
        project_dir: Absolute path of the TrendMySpend project folder.
    """
    return _wrap(lambda: ops.find_transactions(config.resolve_project_dir(project_dir, tool_config), start=start, end=end, who=who, costs=costs,
                                               category=category, merchant_contains=merchant_contains, include_reimbursable=include_reimbursable,
                                               kind=kind, sort=sort, limit=limit), "transactions listed")


cli = provider_cli(TrendMySpendTools)

if __name__ == "__main__":
    cli()
