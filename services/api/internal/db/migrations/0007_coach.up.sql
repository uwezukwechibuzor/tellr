-- Triggers: a fired coaching trigger (rule or classifier output).
CREATE TABLE triggers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id)       ON DELETE CASCADE,
    call_id         UUID NOT NULL REFERENCES calls(id)         ON DELETE CASCADE,
    utterance_id    UUID NOT NULL REFERENCES utterances(id)    ON DELETE CASCADE,
    label           TEXT NOT NULL,   -- e.g. objection_price | competitor | pricing_question
    source          TEXT NOT NULL DEFAULT 'rule',  -- rule | classifier
    score           FLOAT8,
    fired_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX triggers_call_id_idx    ON triggers (call_id, fired_at);
CREATE INDEX triggers_tenant_id_idx  ON triggers (tenant_id);

ALTER TABLE triggers ENABLE ROW LEVEL SECURITY;

CREATE POLICY triggers_tenant_isolation ON triggers
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

-- Tips: LLM-generated coaching tip delivered to the rep.
CREATE TABLE tips (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id)       ON DELETE CASCADE,
    call_id         UUID NOT NULL REFERENCES calls(id)         ON DELETE CASCADE,
    trigger_id      UUID NOT NULL REFERENCES triggers(id)      ON DELETE CASCADE,
    text            TEXT NOT NULL,          -- ≤25 words
    label           TEXT NOT NULL,
    confidence      FLOAT8 NOT NULL,
    playbook_ref    TEXT,
    prompt_version  TEXT NOT NULL DEFAULT '',
    model           TEXT NOT NULL DEFAULT '',
    shown           BOOL NOT NULL DEFAULT true,
    stale           BOOL NOT NULL DEFAULT false,
    generated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    delivered_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX tips_call_id_idx    ON tips (call_id, generated_at);
CREATE INDEX tips_tenant_id_idx  ON tips (tenant_id);

ALTER TABLE tips ENABLE ROW LEVEL SECURITY;

CREATE POLICY tips_tenant_isolation ON tips
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

-- Tip feedback: rep thumbs up/down.
CREATE TABLE tip_feedback (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    tip_id      UUID NOT NULL REFERENCES tips(id)    ON DELETE CASCADE,
    user_id     UUID NOT NULL REFERENCES users(id)   ON DELETE CASCADE,
    rating      SMALLINT NOT NULL,   -- 1 = helpful, -1 = not helpful
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT tip_feedback_tip_user_unique UNIQUE (tip_id, user_id)
);

CREATE INDEX tip_feedback_tenant_id_idx ON tip_feedback (tenant_id);
CREATE INDEX tip_feedback_tip_id_idx    ON tip_feedback (tip_id);

ALTER TABLE tip_feedback ENABLE ROW LEVEL SECURITY;

CREATE POLICY tip_feedback_tenant_isolation ON tip_feedback
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);
