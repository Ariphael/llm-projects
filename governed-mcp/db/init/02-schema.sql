-- If the search_records MCP tool withholds all results, the outcome in the log is 'denied'. Otherwise the outcome is 'allowed'.
-- If the search_records MCP tool matches nothing, and there is nothing withheld, then the outcome is 'allowed'.

CREATE TABLE audit_log (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  log_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
  agent_id TEXT NOT NULL,
  tool TEXT NOT NULL CHECK (tool in ('search_records', 'get_record')),
  query TEXT,
  doc_id TEXT,
  returned_ids TEXT[] NOT NULL DEFAULT '{}',
  withheld_ids JSONB NOT NULL DEFAULT '[]',
  outcome TEXT NOT NULL CHECK (outcome in ('allowed', 'denied', 'error')),
  error TEXT,

  CONSTRAINT check_query_not_null
    CHECK (tool <> 'search_records' OR query IS NOT NULL),

  CONSTRAINT check_doc_id_not_null
    CHECK (tool <> 'get_record' OR doc_id IS NOT NULL),

  CONSTRAINT check_withheld_ids_type
    CHECK (jsonb_typeof(withheld_ids) = 'array'),

  CONSTRAINT check_error_not_null
    CHECK (outcome <> 'error' OR error IS NOT NULL)
);

REVOKE ALL ON TABLE audit_log FROM governed_mcp_user;
GRANT SELECT, INSERT ON TABLE audit_log TO governed_mcp_user;

CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only: % operations are prohibited', TG_OP;
END;
$$;

-- Blocks UPDATE and DELETE on individual rows
CREATE TRIGGER trg_audit_log_no_update_delete
  BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW
  EXECUTE FUNCTION prevent_audit_log_modification();

-- Blocks TRUNCATE at the statement level for all roles; owners and superusers can still disable it
CREATE TRIGGER trg_audit_log_no_truncate
  BEFORE TRUNCATE ON audit_log
  FOR EACH STATEMENT
  EXECUTE FUNCTION prevent_audit_log_modification();