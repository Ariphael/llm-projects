from typing import Any, Literal, cast
from pymongo import AsyncMongoClient
from pathlib import Path

import asyncpg
from contextlib import asynccontextmanager
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver import Context

import os, json, re
from dotenv import load_dotenv

from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_analyzer.recognizer_registry import RecognizerRegistryProvider

from policy import check_access
from audit import write_audit

load_dotenv()

DB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME")
POSTGRES_MCP_USER = os.getenv("POSTGRES_MCP_USER")
POSTGRES_MCP_PWD = os.getenv("POSTGRES_MCP_PWD")
POSTGRES_DB_NAME = os.getenv("POSTGRES_DB_NAME")
POSTGRES_HOST = os.getenv("POSTGRES_HOST")
POSTGRES_PORT = os.getenv("POSTGRES_PORT")

# Initiate Microsoft Presidio (for PII redaction)
recogniser_registry_conf_file = "./analyser/recognisers-config.yml"

provider = RecognizerRegistryProvider(conf_file=recogniser_registry_conf_file)
registry = provider.create_recognizer_registry()

analyser = AnalyzerEngine(registry=registry, default_score_threshold=0.5)
anonymiser = AnonymizerEngine()

# Load Presidio Allow-List
allow_list = Path("./analyser/allow-list").read_text(encoding="utf-8").splitlines()

# Load agent-role mappings
agent_mapping = dict()
with open(Path(__file__).with_name("agents.json"), "r", encoding="utf-8") as file:
  agent_mapping = json.load(file)

postgres_uri = \
  f"postgresql://{POSTGRES_MCP_USER}:{POSTGRES_MCP_PWD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB_NAME}"

class AccessDeniedError(Exception):
  """Raised when check_access denies access to a document"""
  pass

@asynccontextmanager
async def lifespan(server):
  pool = await asyncpg.create_pool(postgres_uri, min_size=1, max_size=4)

  client = AsyncMongoClient(DB_URI)
  agent_id = os.environ.get("AGENT_ID")

  if agent_id == None:
    raise ValueError("Missing required AGENT_ID environment variable from client")

  roles = agent_mapping[agent_id]
  try:
    yield { "pg": pool, "mongo": client, "agent_id": agent_id, "roles": roles }
  finally:
    await pool.close()
    await client.close()

# Initialize MCPServer
mcp = MCPServer("governed_mcp", lifespan=lifespan)

@mcp.tool()
async def search_records(query: str, classification: Literal["public", "internal", "confidential", "all"], ctx: Context):
  """
  Search the document store by record keywords, owner id or retention category.
  Filter results by classification

  Args:
    query: Search terms or record keywords
    classification: Filter by classification (public, internal, confidential or all)
  """
  state = ctx.request_context.lifespan_context

  pg_pool = cast(asyncpg.Pool, state["pg"])
  mongo_client = cast(AsyncMongoClient, state["mongo"])
  agent_id = cast(str, state["agent_id"])
  roles = cast(dict, state["roles"])

  tool_results = []
  returned_ids, withheld_ids = [], []

  try:
    db = mongo_client.get_database(DB_NAME)
    documents = db.get_collection(DB_NAME)

    results = await documents.aggregate([
      {
        "$search": {
          "index": "default",
          "text": {
            "query": query,
            "path": [
              "record",
              "id",
              "metadata.owner",
              "metadata.retention_category",
              "metadata.classification_level.level"
            ]
          }
        }
      },
      {
        "$project": {
          "id": 1,
          "record": 1,
          "metadata": 1,
          "score": { "$meta": "searchScore" }
        }
      }
    ])

    async for doc in results:
      if classification != "all" and doc["metadata"]["classification_level"]["level"] != classification:
        continue
      check_access_res = check_access(doc, agent_id, roles, datetime.now(timezone.utc))

      if check_access_res["has_access"]:
        returned_ids.append(doc.get("id"))
        tool_results.append({ "score": doc["score"], "id": doc.get("id"), "metadata": doc.get("metadata") })
      else:
        withheld_ids.append(doc.get("id"))
  except Exception as search_exc:
    try:
       await write_audit(pg_pool, {
        "agent_id": agent_id,
        "tool": "search_records",
        "query": query,
        "returned_ids": [],
        "withheld_ids": [],
        "outcome": "error",
        "error": str(search_exc) or type(search_exc).__name__
      })
    except Exception as audit_exc:
      raise ToolError(
        f"search_records failed ({search_exc}) and audit logging also failed ({audit_exc})"
      ) from audit_exc

    raise ToolError(f"An error occurred while executing search_records tool: {search_exc}") from search_exc

  audit_outcome = "denied" if not returned_ids and withheld_ids else "allowed"

  try:
    await write_audit(pg_pool, {
      "agent_id": agent_id,
      "tool": "search_records",
      "query": query,
      "returned_ids": returned_ids,
      "withheld_ids": withheld_ids if len(withheld_ids) > 0 else None,
      "outcome": audit_outcome,
      "error": None
    })
  except Exception as audit_exc:
    raise ToolError(f"Request blocked: unable to record mandatory audit log: {audit_exc}") from audit_exc

  return json.dumps(tool_results, default=str)


@mcp.tool()
async def get_record(doc_id: str, ctx: Context):
  """
  Get the contents of a specific record by id.

  Args:
    doc_id: ID of document
  """

  state = ctx.request_context.lifespan_context

  pg_pool = cast(asyncpg.Pool, state["pg"])
  mongo_client = cast(AsyncMongoClient, state["mongo"])
  agent_id = cast(str, state["agent_id"])
  roles = cast(dict, state["roles"])

  tool_result = dict()

  try:
    db = mongo_client.get_database(DB_NAME)
    documents = db.get_collection(DB_NAME)

    result = await documents.find_one({ "id": doc_id })
    if result == None:
      raise ToolError(f"Unable to find document with id {doc_id}")

    check_access_res = check_access(result, agent_id, roles, datetime.now(timezone.utc))
    if check_access_res["has_access"] == False:
      rule_category, rule = check_access_res["rule_category"], check_access_res["rule"]
      if rule_category == "retention":
        raise AccessDeniedError(
          f"Cannot access document {doc_id} - {rule}"
        )
      elif rule_category == "permissions":
        classification = result["metadata"]["classification_level"]["level"]
        raise AccessDeniedError(
          f"Insufficient permissions to access {classification} document {doc_id} - {rule}"
        )
      else:
        raise AccessDeniedError(f"Unknown rule category {rule_category}")
  except AccessDeniedError as policy_exc:
    try:
      await write_audit(pg_pool, {
        "agent_id": agent_id,
        "tool": "get_record",
        "doc_id": doc_id,
        "returned_ids": [],
        "withheld_ids": [doc_id],
        "outcome": "denied",
        "error": str(policy_exc) or type(policy_exc).__name__
      })
    except Exception as audit_exc:
      raise ToolError(
        f"get_record failed ({policy_exc}) and audit logging also failed ({audit_exc})"
      ) from audit_exc

    raise ToolError(f"An error occurred while executing get_record tool: {policy_exc}") from policy_exc
  except Exception as get_exc:
    try:
      await write_audit(pg_pool, {
        "agent_id": agent_id,
        "tool": "get_record",
        "doc_id": doc_id,
        "returned_ids": [],
        "withheld_ids": [],
        "outcome": "error",
        "error": str(get_exc) or type(get_exc).__name__
      })
    except Exception as audit_exc:
      raise ToolError(
        f"get_record failed ({get_exc}) and audit logging also failed ({audit_exc})"
      ) from audit_exc

    raise ToolError(f"An error occurred while executing get_record tool: {get_exc}") from get_exc

  try:
    if result["metadata"]["personal_info_flag"]:
      presidio_res = analyser.analyze(
        text=result["record"],
        entities=[
          "PERSON",
          "EMAIL_ADDRESS",
          "LOCATION",
          "NRP",
          "EMPLOYEE_ID",
          "ACCOUNT_ID",
          "PHONE_NUMBER",
          "STREET_ADDRESS",
          "DATE_OF_BIRTH"
        ],
        language="en",
        allow_list=allow_list,
        allow_list_match="regex",
      )
      record_anonymised = anonymiser.anonymize(text=result["record"], analyzer_results=presidio_res)
      result["record"] = record_anonymised.text
      tool_result = result
  except Exception as presidio_exc:
    try:
      await write_audit(pg_pool, {
        "agent_id": agent_id,
        "tool": "get_record",
        "doc_id": doc_id,
        "returned_ids": [],
        "withheld_ids": [],
        "outcome": "error",
        "error": str(presidio_exc) or type(presidio_exc).__name__
      })
    except Exception as audit_exc:
      raise ToolError(
        f"Presidio anonymiser failed ({presidio_exc}) and audit logging also failed ({audit_exc})"
      ) from audit_exc

    raise ToolError(f"An error occurred while executing get_record tool: {presidio_exc}") from presidio_exc

  try:
    await write_audit(pg_pool, {
      "agent_id": agent_id,
      "tool": "get_record",
      "doc_id": doc_id,
      "returned_ids": [doc_id],
      "withheld_ids": [],
      "outcome": "allowed"
    })
  except Exception as audit_exc:
    raise ToolError(f"Request failed: unable to record manatory audit log: {audit_exc}") from audit_exc

  return json.dumps(tool_result, default=str)

@mcp.tool()
async def whoami(ctx: Context):
  """
  Returns the caller's agent id and roles

  No args
  """

  state = ctx.request_context.lifespan_context
  agent_id = cast(str, state["agent_id"])
  roles = cast(dict, state["roles"])

  tool_result = {
    "agent_id": agent_id,
    "roles": roles
  }

  return json.dumps(tool_result, default=str)

if __name__ == "__main__":
  mcp.run(transport="stdio")