from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from policy import check_access

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)

def make_doc(level="public", owner="OWNER1", roles=None, identities=None,
             retention="na", created="2026-01-01T00:00:00Z"):
  return {
    "id": "id",
    "record": "test",
    "metadata": {
      "classification_level": {
        "level": level,
        "roles": roles,
        "identities": identities
      },
      "owner": owner,
      "retention_category": retention,
      "created_timestamp": created
    }
  }

## PERMISSIONS ##

def test_public_non_owner_without_role_is_allowed():
  doc = make_doc(level="public", owner="AGENT1")
  assert check_access(doc, "AGENT2", [], NOW)["has_access"] is True

def test_internal_owner_without_role_is_allowed():
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"])
  assert check_access(doc, "AGENT1", ["G"], NOW)["has_access"] is True

def test_internal_non_owner_with_role_is_allowed():
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"])
  assert check_access(doc, "AGENT2", ["A"], NOW)["has_access"] is True

def test_internal_non_owner_without_role_is_denied():
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"])
  check_access_res = check_access(doc, "AGENT2", ["B"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "permissions"

def test_internal_non_owner_no_roles_key_is_denied():
  doc = make_doc(level="internal", owner="AGENT1", roles=[])
  check_access_res = check_access(doc, "AGENT2", ["B"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "permissions"

def test_confidential_owner_is_allowed():
  doc = make_doc(level="confidential", owner="AGENT1", identities=["AGENT2"])
  assert check_access(doc, "AGENT1", [], NOW)["has_access"] is True

def test_confidential_listed_identity_is_allowed():
  doc = make_doc(level="confidential", owner="AGENT1", identities=["AGENT2"])
  assert check_access(doc, "AGENT2", [], NOW)["has_access"] is True

def test_confidential_non_owner_unlisted_is_denied():
  doc = make_doc(level="confidential", owner="AGENT1", identities=["AGENT2"])
  check_access_res = check_access(doc, "AGENT3", ["AGENT2"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "permissions"

def test_unrecognised_level_is_denied():
  doc = make_doc(level="unknown", owner="AGENT1")
  check_access_res = check_access(doc, "AGENT1", [], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "level"

## RETENTION ##

def test_na_retention():
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"], retention="na", created="1997-01-01T00:00:00Z")
  assert check_access(doc, "AGENT2", ["A"], NOW)["has_access"] is True

def test_7y_retention_created_2y_ago_is_allowed():
  created = (NOW - relativedelta(years=2)).astimezone(timezone.utc).isoformat()
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"], retention="7y", created=created)
  assert check_access(doc, "AGENT2", ["A"], NOW)["has_access"] is True

def test_7y_retention_created_10y_ago_is_denied():
  created = (NOW - relativedelta(years=10)).astimezone(timezone.utc).isoformat()
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"], retention="7y", created=created)
  check_access_res = check_access(doc, "AGENT2", ["A"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "retention"

def test_7y_retention_created_7y_3m_ago_is_denied():
  created = (NOW - relativedelta(years=7, months=3)).astimezone(timezone.utc).isoformat()
  doc = make_doc(level="internal", owner="AGENT1", roles=["A"], retention="7y", created=created)
  check_access_res = check_access(doc, "AGENT2", ["A"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "retention"

def test_expired_and_not_permitted():
  created = (NOW - relativedelta(years=10)).astimezone(timezone.utc).isoformat()
  doc = make_doc(level="internal", owner="AGENT1", roles=["B"], retention="7y", created=created)
  check_access_res = check_access(doc, "AGENT2", ["A"], NOW)
  assert check_access_res["has_access"] is False and check_access_res["rule_category"] is "retention"