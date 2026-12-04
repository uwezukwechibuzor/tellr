-- Call summaries: post-call AI-generated summary + scorecard.
CREATE TABLE call_summaries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    call_id         UUID NOT NULL REFERENCES calls(id)   ON DELETE CASCADE UNIQUE,
    summary         TEXT NOT NULL DEFAULT '',
    next_steps      TEXT[] NOT NULL DEFAULT '{}',
    score           FLOAT8,          -- 0–10 overall call score
    scorecard       JSONB NOT NULL DEFAULT '{}',  -- per-dimension scores
    model           TEXT NOT NULL DEFAULT '',
    generated_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX call_summaries_tenant_id_idx ON call_summaries (tenant_id);

ALTER TABLE call_summaries ENABLE ROW LEVEL SECURITY;

CREATE POLICY call_summaries_tenant_isolation ON call_summaries
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

CREATE TRIGGER call_summaries_updated_at
    BEFORE UPDATE ON call_summaries
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
