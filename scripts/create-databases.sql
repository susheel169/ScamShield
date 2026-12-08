\set ON_ERROR_STOP on
-- Run against the local maintenance database as a PostgreSQL administrator.
DO $bootstrap$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'scamshield_app'
               AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR NOT rolcanlogin)) THEN
        RAISE EXCEPTION 'The existing scamshield_app role is unsuitable. Review its privileges.';
    END IF;
    IF EXISTS (SELECT FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba
               WHERE d.datname IN ('scamshield', 'scamshield_test') AND r.rolname <> 'scamshield_app') THEN
        RAISE EXCEPTION 'A requested database already has a different owner. Inspect it before continuing.';
    END IF;
END
$bootstrap$;
SELECT 'CREATE ROLE scamshield_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'scamshield_app') \gexec
SELECT (rolpassword IS NULL) AS needs_password FROM pg_authid WHERE rolname = 'scamshield_app' \gset
\if :needs_password
\echo Choose a new password for scamshield_app. Use it again when local configuration asks.
\password scamshield_app
\endif
SELECT format('CREATE DATABASE %I OWNER scamshield_app', n.name)
FROM (VALUES ('scamshield'), ('scamshield_test')) AS n(name)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = n.name) \gexec
