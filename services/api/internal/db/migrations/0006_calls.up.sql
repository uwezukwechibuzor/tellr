-- Calls: one row per meeting session.
CREATE TABLE calls (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    external_id     TEXT,                   -- Recall.ai bot_id or LiveKit room_id
    platform        TEXT NOT NULL DEFAULT 'unknown',  -- zoom | meet | teams
    state           TEXT NOT NULL DEFAULT 'pending',  -- pending | live | ended | error
    started_at      TIMESTAMPTZ,
    ended_at        TIMESTAMPTZ,
    playbook_id     UUID REFERENCES playbooks(id) ON DELETE SET NULL,
    s3_audio_key    TEXT,
    s3_transcript_key TEXT,
    metadata        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX calls_tenant_id_idx    ON calls (tenant_id);
CREATE INDEX calls_external_id_idx  ON calls (external_id) WHERE external_id IS NOT NULL;
CREATE INDEX calls_state_idx        ON calls (tenant_id, state);

ALTER TABLE calls ENABLE ROW LEVEL SECURITY;

CREATE POLICY calls_tenant_isolation ON calls
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

CREATE TRIGGER calls_updated_at
    BEFORE UPDATE ON calls
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Participants: speakers on the call (rep + customer(s)).
CREATE TABLE participants (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    call_id     UUID NOT NULL REFERENCES calls(id)   ON DELETE CASCADE,
    speaker_tag TEXT NOT NULL,       -- diarization label (e.g. "0", "1")
    role        TEXT NOT NULL DEFAULT 'unknown',  -- rep | customer | unknown
    name        TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX participants_call_id_idx    ON participants (call_id);
CREATE INDEX participants_tenant_id_idx  ON participants (tenant_id);

ALTER TABLE participants ENABLE ROW LEVEL SECURITY;

CREATE POLICY participants_tenant_isolation ON participants
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);

-- Utterances: STT output, one row per final transcript segment.
CREATE TABLE utterances (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id)    ON DELETE CASCADE,
    call_id         UUID NOT NULL REFERENCES calls(id)      ON DELETE CASCADE,
    participant_id  UUID REFERENCES participants(id)        ON DELETE SET NULL,
    speaker_tag     TEXT NOT NULL,
    text            TEXT NOT NULL,
    start_ms        BIGINT NOT NULL,   -- ms since call start
    end_ms          BIGINT NOT NULL,
    confidence      FLOAT8,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX utterances_call_id_idx    ON utterances (call_id, start_ms);
CREATE INDEX utterances_tenant_id_idx  ON utterances (tenant_id);

ALTER TABLE utterances ENABLE ROW LEVEL SECURITY;

CREATE POLICY utterances_tenant_isolation ON utterances
    USING (tenant_id = current_setting('app.tenant_id', true)::UUID);
