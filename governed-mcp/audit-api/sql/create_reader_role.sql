-- Read-only role for audit-api, for setups outside Docker (compose uses db/init/ instead).
-- Run as a superuser (or the audit_log owner) after schema.sql:
--   psql -v reader_password='...' -d <db> -f sql/create_reader_role.sql
-- The role can only SELECT from audit_log: it cannot insert, update, delete or alter anything.
-- psql variables are not substituted inside DO $$ ... $$ blocks, hence \gexec and :"..." below.

SELECT format('CREATE ROLE audit_reader LOGIN PASSWORD %L', :'reader_password')
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'audit_reader')
\gexec

GRANT CONNECT ON DATABASE :"DBNAME" TO audit_reader;
GRANT USAGE ON SCHEMA public TO audit_reader;
GRANT SELECT ON TABLE audit_log TO audit_reader;

ALTER ROLE audit_reader SET default_transaction_read_only = on;
