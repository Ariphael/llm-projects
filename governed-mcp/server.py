from typing import Any, cast
from pymongo import AsyncMongoClient
from pathlib import Path

import httpx2, psycopg, asyncpg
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

from policy import check_access
from audit import write_audit

load_dotenv()

DB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME")
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PWD = os.getenv("POSTGRES_PWD")
POSTGRES_DB_NAME = os.getenv("POSTGRES_DB_NAME")

# Initiate Microsoft Presidio (for PII redaction)
analyser = AnalyzerEngine()
anonymiser = AnonymizerEngine()

# Load agent-role mappings
agent_mapping = dict()
with open(Path(__file__).with_name("agents.json"), "r", encoding="utf-8") as file:
  agent_mapping = json.load(file)

postgres_uri = f"postgresql://{POSTGRES_USER}:{POSTGRES_PWD}@localhost:5432/{POSTGRES_DB_NAME}"

@asynccontextmanager
async def lifespan(server):
  pool = await asyncpg.create_pool(postgres_uri, min_size=1, max_size=4)

  client = AsyncMongoClient()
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
async def search_records(query: str, classification: str, ctx: Context):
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
        tool_results.append({ "score": doc["score"], "id": doc.get("id"), "metadata": doc.get("metadata") })

    await mongo_client.close()
  except Exception as e:
    raise ToolError(f"An error occurred while executing search_records tool: {e}")

  return json.dumps(tool_results, default=str)


@mcp.tool()
async def get_record(doc_id: str, ctx: Context):
  """
  Get the contents of a specific record by id.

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
        raise ToolError(
          f"Cannot access document {doc_id} - {rule}"
        )
      elif rule_category == "permissions":
        classification = result["metadata"]["classification_level"]["level"]
        raise ToolError(
          f"Insufficient permissions to access {classification} document {doc_id} - {rule}"
        )
      else:
        raise ToolError(f"Unknown rule category {rule_category}")

    presidio_res = analyser.analyze(text=result["record"], language="en")
    record_anonymised = anonymiser.anonymize(text=result["record"], analyzer_results=presidio_res)
    result["record"] = record_anonymised.text

    tool_result = result

    await mongo_client.close()
  except Exception as e:
    raise ToolError(f"An error occurred while executing get_record tool: {e}")

  return json.dumps(tool_result, default=str)

if __name__ == "__main__":
  mcp.run(transport="stdio")