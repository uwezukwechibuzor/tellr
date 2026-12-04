-- Users are global (not per-tenant) so a single OIDC identity can belong
-- to multiple tenants.  Memberships table (0003) ties users to tenants.
CREATE TABLE users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       TEXT NOT NULL,
    name        TEXT NOT NULL DEFAULT '',
    oidc_sub    TEXT,           -- OIDC subject from WorkOS / Auth0
    avatar_url  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT users_email_unique   UNIQUE (email),
    CONSTRAINT users_oidc_sub_unique UNIQUE (oidc_sub)
);

CREATE TRIGGER users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
