-- Integrations: per-tenant CRM / meeting platform credentials.
CREATE TABLE integrations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,   -- recall | hubspot | salesforce | zoom | meet
    config      JSONB NOT NULL DEFAULT '{}',
    enabled     BOOL NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT integrations_tenant_kind_unique UNIQUE (tenant_id, kind)
);

CREATE INDEX integrations_tenant_id_idx ON integrations (tenant_id);

ALTER TABLE integrations ENABLE ROW LEVEL SECURITY;

CREATE POLICY integrations_tenant_isolation ON integrations
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

CREATE TRIGGER integrations_updated_at
    BEFORE UPDATE ON integrations
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
