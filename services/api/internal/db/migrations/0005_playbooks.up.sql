-- Playbooks: per-tenant coaching rulebook.
CREATE TABLE playbooks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    version     INT  NOT NULL DEFAULT 1,
    active      BOOL NOT NULL DEFAULT false,
    content     TEXT NOT NULL DEFAULT '',   -- raw markdown / text
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX playbooks_tenant_id_idx ON playbooks (tenant_id);

ALTER TABLE playbooks ENABLE ROW LEVEL SECURITY;

CREATE POLICY playbooks_tenant_isolation ON playbooks
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

CREATE TRIGGER playbooks_updated_at
    BEFORE UPDATE ON playbooks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Playbook chunks: vector-indexed fragments for RAG retrieval.
CREATE TABLE playbook_chunks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id)   ON DELETE CASCADE,
    playbook_id UUID NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,
    chunk_index INT  NOT NULL,
    content     TEXT NOT NULL,
    embedding   VECTOR(1536),    -- OpenAI text-embedding-3-small dimension
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX playbook_chunks_tenant_id_idx ON playbook_chunks (tenant_id);
-- IVFFlat index created after bulk load; added in a later migration.

ALTER TABLE playbook_chunks ENABLE ROW LEVEL SECURITY;

CREATE POLICY playbook_chunks_tenant_isolation ON playbook_chunks
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);
