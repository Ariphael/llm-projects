"""SQL builders for the audit log. Pure functions so they can be unit tested without a database."""

from dataclasses import dataclass
from datetime import datetime

COLUMNS = "id, log_timestamp, agent_id, tool, query, doc_id, returned_ids, withheld_ids, outcome, error"


@dataclass(frozen=True)
class AuditFilters:
  agent_id: str | None = None
  tool: str | None = None
  outcome: str | None = None
  doc_id: str | None = None
  search: str | None = None   # case-insensitive substring of query, doc_id or error
  since: datetime | None = None
  until: datetime | None = None


def _escape_like(term: str) -> str:
  return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def build_where(filters: AuditFilters) -> tuple[str, list]:
  """Returns a WHERE clause (or "") and its positional arguments ($1, $2, ...)."""
  clauses: list[str] = []
  args: list = []

  def add(clause: str, value) -> None:
    args.append(value)
    clauses.append(clause.format(p=f"${len(args)}"))

  if filters.agent_id:
    add("agent_id = {p}", filters.agent_id)
  if filters.tool:
    add("tool = {p}", filters.tool)
  if filters.outcome:
    add("outcome = {p}", filters.outcome)
  if filters.doc_id:
    # Matches get_record calls for the document and searches that returned or withheld it.
    add("(doc_id = {p} OR {p} = ANY(returned_ids) OR withheld_ids ? {p})", filters.doc_id)
  if filters.search:
    add(
      "(query ILIKE {p} ESCAPE '\\' OR doc_id ILIKE {p} ESCAPE '\\' OR error ILIKE {p} ESCAPE '\\')",
      f"%{_escape_like(filters.search)}%",
    )
  if filters.since:
    add("log_timestamp >= {p}", filters.since)
  if filters.until:
    add("log_timestamp < {p}", filters.until)

  return ("WHERE " + " AND ".join(clauses)) if clauses else "", args


def build_list_query(relation: str, filters: AuditFilters, limit: int, offset: int) -> tuple[str, list]:
  where, args = build_where(filters)
  args = [*args, limit, offset]
  sql = (
    f"SELECT {COLUMNS} FROM {relation} {where} "
    f"ORDER BY id DESC LIMIT ${len(args) - 1} OFFSET ${len(args)}"
  )
  return sql, args


def build_count_query(relation: str, filters: AuditFilters) -> tuple[str, list]:
  where, args = build_where(filters)
  return f"SELECT count(*) FROM {relation} {where}", args
