-- Audit log: immutable record of admin actions and data exports.
CREATE TABLE audit_log (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    actor_id    UUID REFERENCES users(id) ON DELETE SET NULL,
    action      TEXT NOT NULL,    -- e.g. tenant.created | playbook.uploaded | export.transcripts
    resource    TEXT,
    resource_id UUID,
    metadata    JSONB NOT NULL DEFAULT '{}',
    ip_address  INET,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX audit_log_tenant_id_idx   ON audit_log (tenant_id, created_at DESC);
CREATE INDEX audit_log_actor_id_idx    ON audit_log (actor_id) WHERE actor_id IS NOT NULL;

ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;

CREATE POLICY audit_log_tenant_isolation ON audit_log
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);
