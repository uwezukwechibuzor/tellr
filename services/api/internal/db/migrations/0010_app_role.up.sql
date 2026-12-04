-- Create a non-superuser application role used by all services at runtime.
-- RLS policies only enforce on non-superusers; services must connect as this role.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'tellr_app') THEN
        CREATE ROLE tellr_app LOGIN PASSWORD 'tellr_app_dev';
    END IF;
END
$$;

-- Allow tellr_app to use the public schema
GRANT USAGE ON SCHEMA public TO tellr_app;

-- Table-level grants
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO tellr_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO tellr_app;

-- Future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO tellr_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO tellr_app;

-- Allow the superuser (tellr) to SET ROLE to tellr_app for testing
GRANT tellr_app TO tellr;
