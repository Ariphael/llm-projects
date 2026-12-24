"""Read-only HTTP API over the governed-mcp audit log, consumed by audit-viewer."""

import json
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, get_args

import asyncpg
from fastapi import FastAPI, HTTPException, Query, Request

from .config import load_settings
from .queries import COLUMNS, AuditFilters, build_count_query, build_list_query
from .schemas import AuditEntry, AuditMeta, AuditPage, Outcome, Tool

MAX_PAGE_SIZE = 200


@asynccontextmanager
async def lifespan(app: FastAPI):
  settings = load_settings()
  # default_transaction_read_only is a second guard on top of the SELECT-only role.
  app.state.pool = await asyncpg.create_pool(
    settings.dsn,
    min_size=1,
    max_size=4,
    server_settings={"default_transaction_read_only": "on"},
  )
  app.state.relation = settings.relation
  try:
    yield
  finally:
    await app.state.pool.close()


app = FastAPI(title="governed-mcp audit API", lifespan=lifespan)


def _to_entry(row: asyncpg.Record) -> AuditEntry:
  data = dict(row)
  # withheld_ids is JSONB; asyncpg returns it as a JSON string by default.
  withheld = data.get("withheld_ids")
  data["withheld_ids"] = json.loads(withheld) if isinstance(withheld, str) else (withheld or [])
  data["returned_ids"] = list(data.get("returned_ids") or [])
  return AuditEntry.model_validate(data)


@app.get("/api/health")
async def health(request: Request) -> dict[str, str]:
  async with request.app.state.pool.acquire() as conn:
    await conn.fetchval("SELECT 1")
  return {"status": "ok"}


@app.get("/api/audit", response_model=AuditPage)
async def list_audit(
  request: Request,
  agent_id: str | None = None,
  tool: Tool | None = None,
  outcome: Outcome | None = None,
  doc_id: str | None = None,
  search: Annotated[str | None, Query(max_length=200)] = None,
  since: Annotated[datetime | None, Query(alias="from")] = None,
  until: Annotated[datetime | None, Query(alias="to")] = None,
  limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
  offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditPage:
  filters = AuditFilters(agent_id, tool, outcome, doc_id, search, since, until)
  relation = request.app.state.relation

  list_sql, list_args = build_list_query(relation, filters, limit, offset)
  count_sql, count_args = build_count_query(relation, filters)

  async with request.app.state.pool.acquire() as conn:
    rows = await conn.fetch(list_sql, *list_args)
    total = await conn.fetchval(count_sql, *count_args)

  return AuditPage(items=[_to_entry(r) for r in rows], total=total, limit=limit, offset=offset)


@app.get("/api/audit/{entry_id}", response_model=AuditEntry)
async def get_audit(request: Request, entry_id: int) -> AuditEntry:
  relation = request.app.state.relation
  async with request.app.state.pool.acquire() as conn:
    row = await conn.fetchrow(f"SELECT {COLUMNS} FROM {relation} WHERE id = $1", entry_id)
  if row is None:
    raise HTTPException(status_code=404, detail=f"Audit entry {entry_id} not found")
  return _to_entry(row)


@app.get("/api/meta", response_model=AuditMeta)
async def meta(request: Request) -> AuditMeta:
  relation = request.app.state.relation
  async with request.app.state.pool.acquire() as conn:
    agents = await conn.fetch(f"SELECT DISTINCT agent_id FROM {relation} ORDER BY agent_id")
  return AuditMeta(
    agents=[r["agent_id"] for r in agents],
    tools=list(get_args(Tool)),
    outcomes=list(get_args(Outcome)),
  )
