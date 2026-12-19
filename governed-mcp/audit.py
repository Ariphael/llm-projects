import asyncpg, os
from dotenv import load_dotenv
from collections import defaultdict

load_dotenv()

RELATION = os.getenv("POSTGRES_RELATION")

async def write_audit(pg_pool: asyncpg.Pool, entry: defaultdict[str, str | None]):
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
    "error": [error text if above is "outcome"]
  }

  Two important caveats pertaining to 'outcome':
    - If the search_records MCP tool withholds all results, the outcome in the log is 'denied'. Otherwise the outcome is 'allowed'.
    - If the search_records MCP tool matches nothing, and there is nothing withheld, then the outcome is 'allowed'.
  """

  async with pg_pool.acquire() as conn:
    await conn.execute(
      "INSERT INTO $1 (agent_id, tool, query, doc_id, returned_ids, withheld_ids, outcome, error) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
      entry["agent_id"],
      entry["tool"],
      entry["query"],
      entry["doc_id"],
      entry["returned_ids"],
      entry["withheld_ids"],
      entry["outcome"],
      entry["error"]
    )