from datetime import datetime, timezone

from app.queries import AuditFilters, build_count_query, build_list_query, build_where


def test_no_filters_has_no_where_clause():
  where, args = build_where(AuditFilters())
  assert where == ""
  assert args == []


def test_filters_use_sequential_placeholders():
  since = datetime(2026, 12, 1, tzinfo=timezone.utc)
  where, args = build_where(AuditFilters(agent_id="TtjU1zkvPRzn", outcome="denied", since=since))
  assert where == "WHERE agent_id = $1 AND outcome = $2 AND log_timestamp >= $3"
  assert args == ["TtjU1zkvPRzn", "denied", since]


def test_doc_id_matches_returned_and_withheld():
  where, args = build_where(AuditFilters(doc_id="doc_1"))
  assert "doc_id = $1" in where and "$1 = ANY(returned_ids)" in where and "withheld_ids ? $1" in where
  assert args == ["doc_1"]


def test_search_escapes_like_wildcards():
  _, args = build_where(AuditFilters(search="50%_off"))
  assert args == ["%50\\%\\_off%"]


def test_list_query_appends_limit_and_offset():
  sql, args = build_list_query("audit_log", AuditFilters(tool="get_record"), 25, 50)
  assert sql.endswith("ORDER BY id DESC LIMIT $2 OFFSET $3")
  assert args == ["get_record", 25, 50]


def test_count_query_shares_filters():
  sql, args = build_count_query("audit_log", AuditFilters(tool="get_record"))
  assert sql == "SELECT count(*) FROM audit_log WHERE tool = $1"
  assert args == ["get_record"]
