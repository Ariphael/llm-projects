from typing import Any

import asyncpg, os, re, json, logging
from dotenv import load_dotenv

load_dotenv()

RELATION = os.getenv("POSTGRES_RELATION")
if not RELATION or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.]*", RELATION):
  raise ValueError(f"Invalid or missing postgres relation: {RELATION!r}")

INSERT_AUDIT_SQL = f"""
  INSERT INTO {RELATION} (
    agent_id, tool, query, doc_id, returned_ids, withheld_ids, outcome, error
  ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
"""

async def write_audit(pg_pool: asyncpg.Pool, entry: dict[str, Any]):
  """
  Appends an audit log to a postgres database. The 'entry' parameter is a JSON object that must match the following schema:

  {
    "agent_id": [id of agent],
    "tool": [name of tool],
    "query": [MCP tool caller's query],
    "doc_id": [id of document requested],
    "returned_ids": [list of document ids returned],
    "withheld_ids": [list of redacted document ids],
    "outcome": [one of "allowed", "denied" or "error"],
    "error": [error text if above is "error", or "denied" if applicable]
  }

  Two important caveats pertaining to 'outcome':
    - If the search_records MCP tool withholds all results, the outcome in the log is 'denied'. Otherwise the outcome is 'allowed'.
    - If the search_records MCP tool matches nothing, and there is nothing withheld, then the outcome is 'allowed'.
  """

  withheld = entry.get("withheld_ids") or []
  withheld_entry = json.dumps(withheld or [])

  async with pg_pool.acquire() as conn:
    await conn.execute(
      INSERT_AUDIT_SQL,
      entry.get("agent_id"),
      entry.get("tool"),
      entry.get("query"),
      entry.get("doc_id"),
      entry.get("returned_ids") or [],
      withheld_entry,
      entry.get("outcome"),
      entry.get("error")
    )