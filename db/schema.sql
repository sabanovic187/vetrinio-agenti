-- AI agencija: zajednička memorija i log svih agenata
-- Pokreće se automatski pri prvom startu Postgres kontejnera.

CREATE TABLE IF NOT EXISTS brands (
    slug            TEXT PRIMARY KEY,            -- 'fitness', 'pets'
    name            TEXT NOT NULL,
    shop_domain     TEXT,                        -- npr. mojfitness.myshopify.com
    currency        TEXT NOT NULL DEFAULT 'EUR',
    active          BOOLEAN NOT NULL DEFAULT TRUE
);

-- Globalna podešavanja; 'paused' = prekidač za hitno gašenje
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO settings (key, value) VALUES ('paused', 'false') ON CONFLICT DO NOTHING;

-- Zadaci koje Direktor dodjeljuje agentima
CREATE TABLE IF NOT EXISTS tasks (
    id          BIGSERIAL PRIMARY KEY,
    brand       TEXT REFERENCES brands(slug),
    agent       TEXT NOT NULL,                   -- npr. 'copywriter'
    title       TEXT NOT NULL,
    brief       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',    -- open | running | done | failed
    due_date    DATE,
    created_by  TEXT NOT NULL DEFAULT 'director',
    result      TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tasks_open_idx ON tasks (status, agent);

-- Svaka radnja prema vanjskom svijetu prolazi kroz ovu tabelu
CREATE TABLE IF NOT EXISTS actions (
    id              BIGSERIAL PRIMARY KEY,
    brand           TEXT REFERENCES brands(slug),
    agent           TEXT NOT NULL,
    action_type     TEXT NOT NULL,               -- npr. 'shopify.create_discount'
    payload         JSONB NOT NULL,
    reason          TEXT NOT NULL,               -- zašto agent to predlaže
    status          TEXT NOT NULL,               -- blocked | awaiting_approval | approved | scheduled | rejected | executed | failed | needs_integration
    kontrolor       JSONB,                       -- nalaz Kontrolora
    decided_by      TEXT,                        -- 'policy' | 'owner'
    result          JSONB,
    telegram_msg_id BIGINT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at      TIMESTAMPTZ,
    executed_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS actions_status_idx ON actions (status);

-- Dnevni KPI po kanalu i kategoriji ('' = cijela prodavnica)
CREATE TABLE IF NOT EXISTS kpi_daily (
    day         DATE NOT NULL,
    brand       TEXT NOT NULL REFERENCES brands(slug),
    channel     TEXT NOT NULL,                   -- 'shopify' | 'meta' | 'google' | 'klaviyo' | 'site' | 'organic'
    category    TEXT NOT NULL DEFAULT '',
    metric      TEXT NOT NULL,                   -- 'revenue', 'orders', 'units', 'spend', 'roas', 'views', ...
    value       NUMERIC NOT NULL,
    PRIMARY KEY (day, brand, channel, category, metric)
);

-- Status kategorija u rotaciji marketinga
CREATE TABLE IF NOT EXISTS category_state (
    brand           TEXT NOT NULL REFERENCES brands(slug),
    category        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'waiting',  -- waiting | testing | winner | paused
    since           DATE NOT NULL DEFAULT current_date,
    last_tested     DATE,
    hero_products   JSONB NOT NULL DEFAULT '[]',
    note            TEXT,
    PRIMARY KEY (brand, category)
);

-- Sedmični plan rotacije (šta se testira, šta su pobjednici, budžet po sloju)
CREATE TABLE IF NOT EXISTS rotation_weeks (
    brand           TEXT NOT NULL REFERENCES brands(slug),
    week_start      DATE NOT NULL,
    plan            JSONB NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (brand, week_start)
);

-- Kreative: tekstovi, briefovi za slike i video, mejlovi, članci
CREATE TABLE IF NOT EXISTS creatives (
    id          BIGSERIAL PRIMARY KEY,
    brand       TEXT REFERENCES brands(slug),
    agent       TEXT NOT NULL,
    kind        TEXT NOT NULL,                   -- ad_copy | post | email | article | image_brief | video_brief | product_copy
    language    TEXT NOT NULL DEFAULT 'en',
    title       TEXT,
    body        TEXT NOT NULL,
    meta        JSONB NOT NULL DEFAULT '{}',
    status      TEXT NOT NULL DEFAULT 'draft',   -- draft | approved | published | archived
    performance JSONB NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bilješke agenata: istraživanje, zaključci, šta je radilo
CREATE TABLE IF NOT EXISTS notes (
    id          BIGSERIAL PRIMARY KEY,
    brand       TEXT,
    agent       TEXT NOT NULL,
    topic       TEXT NOT NULL,
    body        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Historija cijena (pravilo najniže cijene u 30 dana za sniženja)
CREATE TABLE IF NOT EXISTS price_history (
    brand       TEXT NOT NULL REFERENCES brands(slug),
    variant_id  TEXT NOT NULL,
    day         DATE NOT NULL,
    price       NUMERIC NOT NULL,
    PRIMARY KEY (brand, variant_id, day)
);

-- Log svakog pokretanja agenta: tokeni i trošak
CREATE TABLE IF NOT EXISTS agent_runs (
    id              BIGSERIAL PRIMARY KEY,
    brand           TEXT,
    agent           TEXT NOT NULL,
    job             TEXT,
    model           TEXT NOT NULL,
    input_tokens    INTEGER NOT NULL DEFAULT 0,
    output_tokens   INTEGER NOT NULL DEFAULT 0,
    tool_calls      INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL,               -- ok | error
    summary         TEXT,
    error           TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ
);

-- Pristupi za društvene mreže (OAuth tokeni koji se sami obnavljaju)
CREATE TABLE IF NOT EXISTS integrations (
    key         TEXT PRIMARY KEY,                -- instagram | tiktok
    value       JSONB NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
