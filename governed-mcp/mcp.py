from typing import Any
from pymongo import AsyncMongoClient

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import os, json, re
from dotenv import load_dotenv

from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine

load_dotenv()

DB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME")

# Initialize MCPServer
mcp = MCPServer("governed_mcp")

# Initiate Microsoft Presidio (for PII redaction)
analyser = AnalyzerEngine()
anonymiser = AnonymizerEngine()

# Load agent-role mappings
agent_mapping = dict()
with open("agents.json", "r", encoding="utf-8") as file:
  agent_mapping = json.load(file)

# TODO - postgres server logging

@mcp.tool()
async def search_records(query: str, classification: str):
  """
  Search the document store by record keywords, owner id or retention category

  Args:
    query: Search terms or record keywords
    classification: Filter by classification (public, internal, confidential or all)
  """
  agent_id = os.environ.get("AGENT_ID")
  roles = agent_mapping[agent_id]
  client = AsyncMongoClient(DB_URI)
  tool_results = []

  try:
    db = client.get_database(DB_NAME)
    documents = db.get_collection(DB_NAME)

    results = await documents.aggregate([
      {
        "$search": {
          "index": "default",
          "text": {
            "query": query,
            "path": [
              { "value": "record", "boost": 3 },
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
          "title": 1,
          "metadata": 1,
          "score": { "$meta": "searchScore" }
        }
      }
    ])

    for doc in results:
      if classification == "all" or doc["metadata"]["classification_level"]["level"] != classification:
        continue
      check_access_res = await check_access_helper(doc.get("id"), agent_id, roles)

      if check_access_res["has_access"]:
        tool_results.append({ "score": doc["score"], "id": doc.get("id"), "metadata": doc.get("metadata") })

    await client.close()
  except Exception as e:
    raise ToolError(f"An error occurred while executing search_records tool: {e}")

  return json.dumps(tool_results, default=str)


@mcp.tool()
async def get_record(doc_id: str, roles: list[str]):
  """
  Get the contents of a specific record by id.

  doc_id: ID of document
  """
  agent_id = os.environ.get("AGENT_ID")
  roles = agent_mapping[agent_id]
  client = AsyncMongoClient(DB_URI)
  tool_result = dict()

  try:
    db = client.get_database(DB_NAME)
    documents = db.get_collection(DB_NAME)

    result = await documents.find_one({ "id": doc_id })
    if result == None:
      raise ToolError(f"Unable to find document with id {doc_id}")

    check_access_res = await check_access_helper(doc_id, agent_id, roles)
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

    presidio_res = analyser.analyze(text=result["record"], lang="en")
    record_anonymised = anonymiser.anonymize(text=result["record"], analyzer_results=presidio_res)
    result["record"] = record_anonymised.text

    tool_result = result

    await client.close()
  except Exception as e:
    raise ToolError(f"An error occurred while executing get_record tool: {e}")

  return json.dumps(tool_result, default=str)

async def check_access_helper(doc_id, agent_id, roles):
  """
  Returns whether the agent has sufficient permissions to access a document, which rule was applied if the agent
  has no access permissions and the category of the rule - "retention" or "permissions"
  Output schema: { has_access: True|False, rule_category?: "retention"|"permissions", rule?: str}
  """
  client = AsyncMongoClient(DB_URI)

  try:
    db = client.get_database(DB_NAME)
    documents = db.get_collection(DB_NAME)

    result = await documents.find_one({ "id": doc_id })
    if result == None:
      raise ToolError(f"Unable to find document with id {doc_id}")

    created = result["metadata"]["created_timestamp"]
    retention = result["metadata"]["retention_category"]
    if retention != "na":
      created_date_obj = datetime.fromisoformat(created)
      diff_years = relativedelta(datetime.now(timezone.utc), created_date_obj).years
      retention_years = int(re.match(r"^[0-9]+", retention).group(0))
      if retention_years < diff_years:
        return {
          "has_access": False,
          "rule_category": "retention",
          "rule": f"age of document surpasses its retention period {retention}"
        }

    metadata = result["metadata"]["classification_level"]
    if metadata["level"] == "internal" and (result["owner"] != agent_id and not (set(roles) & set(metadata["roles"]))):
      return {
        "has_access": False,
        "rule_category": "permissions",
        "rule": f"agent must be the owner of the document or associated with one of the following roles: {metadata["roles"]}"
      }
    elif metadata["level"] == "confidential" and (result["owner"] != agent_id and agent_id not in metadata["identities"]):
      return {
        "has_access": False,
        "rule_category": "permissions",
        "rule": f"agent must the owner of the document, or given permission by the owner to access the document"
      }

    return { "has_access": True }

  except Exception as e:
    raise ToolError(f"An error occurred while checking agent's access permissions: {e}")


if __name__ == "__main__":
  mcp.run(transport="stdio")