-- A private schema: Supabase's public API only exposes "public".
CREATE SCHEMA IF NOT EXISTS golden;

CREATE TABLE IF NOT EXISTS golden.runs (
    id            BIGSERIAL PRIMARY KEY,
    city_url      TEXT NOT NULL,
    run_id        TEXT NOT NULL,          -- The city's own id. It repeats: every server starts from R-1.
    status        TEXT NOT NULL DEFAULT 'JOINING',
    starts_at     TIMESTAMPTZ,
    ends_at       TIMESTAMPTZ,
    seconds_per_minute DOUBLE PRECISION,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS runs_lookup ON golden.runs (city_url, run_id, id DESC);

-- Every event is saved before it is answered. This table is also the work queue.
CREATE TABLE IF NOT EXISTS golden.events (
    run           BIGINT NOT NULL REFERENCES golden.runs(id),
    n             INT NOT NULL,
    kind          TEXT NOT NULL,
    payload       JSONB NOT NULL,
    received_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at  TIMESTAMPTZ,
    PRIMARY KEY (run, n)
);
CREATE INDEX IF NOT EXISTS events_waiting ON golden.events (run, n) WHERE processed_at IS NULL;

CREATE TABLE IF NOT EXISTS golden.cases (
    id            BIGSERIAL PRIMARY KEY,
    run           BIGINT NOT NULL REFERENCES golden.runs(id),
    city_case_id  TEXT,
    kind          TEXT NOT NULL,
    status        TEXT NOT NULL,
    summary       TEXT NOT NULL DEFAULT '',
    urgent        BOOLEAN NOT NULL DEFAULT false,
    unsure        TEXT[] NOT NULL DEFAULT '{}',
    banks         TEXT[] NOT NULL DEFAULT '{}',
    state         JSONB NOT NULL DEFAULT '{}',
    outcome       TEXT,
    message_to_caller TEXT,
    report_to_bank    TEXT,
    opened_at     TIMESTAMPTZ NOT NULL,   -- City time, like every *_at shown to officers.
    closed_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS cases_run ON golden.cases (run, id);

CREATE TABLE IF NOT EXISTS golden.messages (
    run           BIGINT NOT NULL REFERENCES golden.runs(id),
    message_id    TEXT NOT NULL,
    bank          TEXT NOT NULL,
    customer_id   TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    text          TEXT NOT NULL,
    at            TIMESTAMPTZ NOT NULL,
    intent        TEXT,
    reply         TEXT,
    case_id       BIGINT REFERENCES golden.cases(id),
    PRIMARY KEY (run, message_id)
);

-- An action is saved before it is sent, so a crash can't hide a request we made.
CREATE TABLE IF NOT EXISTS golden.actions (
    id            BIGSERIAL PRIMARY KEY,
    case_id       BIGINT NOT NULL REFERENCES golden.cases(id),
    purpose       TEXT NOT NULL,
    type          TEXT NOT NULL,
    request       JSONB NOT NULL,
    status        TEXT NOT NULL,
    city_action_id TEXT,
    ready_at      TIMESTAMPTZ,
    result        JSONB,
    UNIQUE (case_id, purpose)
);

-- What officers read: every step in order, with its reason.
CREATE TABLE IF NOT EXISTS golden.steps (
    id            BIGSERIAL PRIMARY KEY,
    run           BIGINT NOT NULL REFERENCES golden.runs(id),
    case_id       BIGINT REFERENCES golden.cases(id),
    message_id    TEXT,
    at            TIMESTAMPTZ NOT NULL,
    kind          TEXT NOT NULL,
    title         TEXT NOT NULL,
    detail        TEXT NOT NULL DEFAULT '',
    documents     TEXT[] NOT NULL DEFAULT '{}',
    evidence      TEXT[] NOT NULL DEFAULT '{}',
    failed        BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS steps_case ON golden.steps (case_id, id);
CREATE INDEX IF NOT EXISTS steps_run ON golden.steps (run, id);

CREATE TABLE IF NOT EXISTS golden.llm_calls (
    id            BIGSERIAL PRIMARY KEY,
    run           BIGINT REFERENCES golden.runs(id),
    case_id       BIGINT REFERENCES golden.cases(id),
    message_id    TEXT,
    purpose       TEXT NOT NULL,
    model         TEXT NOT NULL,
    input_tokens  INT NOT NULL DEFAULT 0,
    output_tokens INT NOT NULL DEFAULT 0,
    cost_usd      NUMERIC(12, 8) NOT NULL DEFAULT 0,
    milliseconds  INT NOT NULL,
    ok            BOOLEAN NOT NULL,
    at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE golden.llm_calls ALTER COLUMN cost_usd DROP NOT NULL, ALTER COLUMN cost_usd DROP DEFAULT;  -- Null when the price of the model is unknown.
CREATE INDEX IF NOT EXISTS llm_calls_case ON golden.llm_calls (case_id);

-- Rules that a bank changed in one run only. They never touch the library.
CREATE TABLE IF NOT EXISTS golden.run_rules (
    run           BIGINT NOT NULL REFERENCES golden.runs(id),
    document_id   TEXT NOT NULL,
    withdrawn     TEXT NOT NULL,
    document      JSONB NOT NULL,
    rule          JSONB,
    PRIMARY KEY (run, document_id)
);

CREATE TABLE IF NOT EXISTS golden.users (
    id            BIGSERIAL PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('ADMIN', 'OFFICER')),
    bank          TEXT,
    status        TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'SUSPENDED')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS golden.notices (
    id            BIGSERIAL PRIMARY KEY,
    bank          TEXT NOT NULL,
    title         TEXT NOT NULL,
    body          TEXT NOT NULL,
    updated_by    BIGINT NOT NULL REFERENCES golden.users(id),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS golden.corrections (
    id            BIGSERIAL PRIMARY KEY,
    case_id       BIGINT NOT NULL REFERENCES golden.cases(id),
    bank          TEXT NOT NULL,
    account_id    TEXT,
    signals       TEXT[] NOT NULL DEFAULT '{}',
    was           TEXT NOT NULL,
    should_be     TEXT NOT NULL,
    reason        TEXT NOT NULL,
    created_by    BIGINT NOT NULL REFERENCES golden.users(id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A bank needs approval before its officers see anything, and loses access while suspended.
CREATE TABLE IF NOT EXISTS golden.banks (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'NOT_JOINED' CHECK (status IN ('NOT_JOINED', 'PENDING', 'APPROVED', 'SUSPENDED'))
);
INSERT INTO golden.banks (id, name) VALUES
    ('BCB', 'Byte City Bank'), ('DOEL', 'Doel Wallet'), ('NEON', 'Neon Bank'), ('OHB', 'Old Harbour Bank'), ('SKY', 'Skyline Bank')
ON CONFLICT DO NOTHING;
