-- Read-only role for audit-api. Run as a superuser (or the audit_log owner) after schema.sql:
--   psql -v reader_password='...' -d <db> -f sql/create_reader_role.sql
-- The role can only SELECT from audit_log: it cannot insert, update, delete or alter anything.

DO $$
BEGIN
  CREATE ROLE audit_reader LOGIN PASSWORD :'reader_password';
EXCEPTION WHEN duplicate_object then
  RAISE NOTICE "Role already exists, skipping...";
END
$$;


DO $$
BEGIN
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO audit_reader', current_database());
END
$$;

GRANT USAGE ON SCHEMA public TO audit_reader;
GRANT SELECT ON TABLE audit_log TO audit_reader;

ALTER ROLE audit_reader SET default_transaction_read_only = on;
