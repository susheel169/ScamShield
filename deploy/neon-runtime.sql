-- Run as the project owner on the dedicated, migrated ScamShield database.
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'scamshield' OR to_regclass('public.community_reports') IS NULL THEN
    RAISE EXCEPTION 'Expected the migrated, dedicated scamshield database';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='scamshield_runtime') THEN
    CREATE ROLE scamshield_runtime LOGIN NOINHERIT NOCREATEDB NOCREATEROLE;
  END IF;
  IF EXISTS (SELECT FROM pg_roles r WHERE rolname='scamshield_runtime' AND
      (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls OR rolinherit OR NOT rolcanlogin OR
       EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid) OR
       EXISTS(SELECT FROM pg_database WHERE datdba=r.oid) OR
       EXISTS(SELECT FROM pg_namespace WHERE nspowner=r.oid) OR
       EXISTS(SELECT FROM pg_class WHERE relowner=r.oid))) THEN
    RAISE EXCEPTION 'Runtime login must be a plain SQL-created role with no memberships or ownership';
  END IF;
END $guard$;
REVOKE CREATE,TEMPORARY ON DATABASE scamshield FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE scamshield FROM scamshield_runtime;
GRANT CONNECT ON DATABASE scamshield TO scamshield_runtime;
REVOKE ALL ON SCHEMA public FROM scamshield_runtime;
GRANT USAGE ON SCHEMA public TO scamshield_runtime;
REVOKE ALL ON roles,permissions,role_permissions,detector_engines,detector_versions,threat_sources,
  threat_indicators,alembic_version,users,user_profiles,user_preferences,scan_findings,detection_evidence,
  audit_events,moderation_events,auth_sessions,rate_buckets,scan_records,community_reports FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM scamshield_runtime;
GRANT SELECT ON roles,permissions,role_permissions,detector_engines,detector_versions,threat_sources,threat_indicators,alembic_version TO scamshield_runtime;
GRANT SELECT,INSERT ON users,user_profiles,user_preferences,scan_findings,detection_evidence,audit_events,moderation_events TO scamshield_runtime;
GRANT UPDATE (email,password_hash,active) ON users TO scamshield_runtime;
GRANT UPDATE (display_name) ON user_profiles TO scamshield_runtime;
GRANT UPDATE (theme,retention_days) ON user_preferences TO scamshield_runtime;
GRANT SELECT,INSERT,UPDATE,DELETE ON auth_sessions,rate_buckets,scan_records TO scamshield_runtime;
GRANT SELECT,INSERT,UPDATE ON community_reports TO scamshield_runtime;
-- Prevent a runtime INSERT from provisioning administrators even outside the HTTP API.
CREATE OR REPLACE FUNCTION public.scamshield_check_registration() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public AS $body$
BEGIN
  IF current_user='scamshield_runtime' AND NEW.role_id IS DISTINCT FROM
        (SELECT id FROM public.roles WHERE name='user') THEN
    RAISE EXCEPTION 'Administrator provisioning requires the database operator';
  END IF;
  RETURN NEW;
END $body$;
CREATE OR REPLACE TRIGGER scamshield_registration BEFORE INSERT ON public.users
FOR EACH ROW EXECUTE FUNCTION public.scamshield_check_registration();
COMMIT;
