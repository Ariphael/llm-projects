from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta

import re

def check_access(doc, agent_id, roles, now) -> dict:
  """
  Returns whether the agent has sufficient permissions to access a document, which rule was applied if the agent
  has no access permissions and the category of the rule - "retention", "permissions" or "level"
  Output schema: { has_access: True|False, rule_category?: "retention"|"permissions"|"level", rule?: str}
  """
  metadata = doc["metadata"]
  created = metadata["created_timestamp"]
  retention = metadata["retention_category"]

  if retention != "na":
    created_date_obj = datetime.fromisoformat(created)
    retention_years = int(re.match(r"^[0-9]+", retention).group(0))
    if created_date_obj + relativedelta(years=retention_years) <= now:
      return {
        "has_access": False,
        "rule_category": "retention",
        "rule": f"age of document surpasses its retention period {retention}"
      }

  classification = metadata["classification_level"]

  if classification["level"] not in ["public", "internal", "confidential"]:
    return {
      "has_access": False,
      "rule_category": "level",
      "rule": "Classification level of the document must be one of: 'public', 'private' and 'confidential'"
    }
  elif classification["level"] == "internal" and (metadata["owner"] != agent_id and not (set(roles) & set(classification["roles"]))):
    return {
      "has_access": False,
      "rule_category": "permissions",
      "rule": f"agent must be the owner of the document or associated with one of the following roles: {classification["roles"]}"
    }
  elif classification["level"] == "confidential" and (metadata["owner"] != agent_id and agent_id not in classification["identities"]):
    return {
      "has_access": False,
      "rule_category": "permissions",
      "rule": f"agent must be the owner of the document, or given permission by the owner to access the document"
    }

  return { "has_access": True }