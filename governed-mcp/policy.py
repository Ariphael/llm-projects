from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta

import re

def check_access(doc, agent_id, roles, now) -> dict:
  """
  Returns whether the agent has sufficient permissions to access a document, which rule was applied if the agent
  has no access permissions and the category of the rule - "retention" or "permissions"
  Output schema: { has_access: True|False, rule_category?: "retention"|"permissions", rule?: str}
  """
  created = doc["metadata"]["created_timestamp"]
  retention = doc["metadata"]["retention_category"]

  if retention != "na":
    created_date_obj = datetime.fromisoformat(created)
    diff_years = relativedelta(now, created_date_obj).years
    retention_years = int(re.match(r"^[0-9]+", retention).group(0))
    if retention_years < diff_years:
      return {
        "has_access": False,
        "rule_category": "retention",
        "rule": f"age of document surpasses its retention period {retention}"
      }

  classification = doc["metadata"]["classification_level"]

  if classification["level"] == "internal" and (doc["owner"] != agent_id and not (set(roles) & set(doc["roles"]))):
    return {
      "has_access": False,
      "rule_category": "permissions",
      "rule": f"agent must be the owner of the document or associated with one of the following roles: {metadata["roles"]}"
    }
  elif classification["level"] == "confidential" and (doc["owner"] != agent_id and agent_id not in doc["identities"]):
    return {
      "has_access": False,
      "rule_category": "permissions",
      "rule": f"agent must the owner of the document, or given permission by the owner to access the document"
    }

  return { "has_access": True }