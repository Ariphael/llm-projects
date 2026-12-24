from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Tool = Literal["search_records", "get_record"]
Outcome = Literal["allowed", "denied", "error"]


class AuditEntry(BaseModel):
  id: int
  log_timestamp: datetime
  agent_id: str
  tool: Tool
  query: str | None
  doc_id: str | None
  returned_ids: list[str]
  withheld_ids: list[str|dict]
  outcome: Outcome
  error: str | None


class AuditPage(BaseModel):
  items: list[AuditEntry]
  total: int
  limit: int
  offset: int


class AuditMeta(BaseModel):
  """Values the viewer uses to populate its filter controls."""
  agents: list[str]
  tools: list[Tool]
  outcomes: list[Outcome]
