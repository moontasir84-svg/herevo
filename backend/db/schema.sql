-- HerEvo database schema. Idempotent: safe to run on every start.
-- Works on Supabase or any PostgreSQL 15+ with the pgvector extension.

CREATE EXTENSION IF NOT EXISTS vector;

-- Reviewed knowledge from country packs, one row per chunk.
CREATE TABLE IF NOT EXISTS pack_chunks (
    id            TEXT PRIMARY KEY,               -- e.g. bd-rights-inheritance-muslim#0
    country       TEXT NOT NULL,                  -- ISO-2, e.g. BD
    module        TEXT NOT NULL,                  -- rights | farm | money | safety | health
    topic         TEXT NOT NULL,
    title         TEXT NOT NULL,
    context       TEXT NOT NULL,                  -- short context line prepended before embedding
    body          TEXT NOT NULL,                  -- the reviewed statement itself
    keywords      TEXT NOT NULL DEFAULT '',       -- local-language keywords for keyword search
    source_name   TEXT NOT NULL,
    source_url    TEXT,
    review_status TEXT NOT NULL DEFAULT 'draft',  -- draft | reviewed
    pack_version  TEXT NOT NULL,
    embedding     vector(1024),
    tsv           tsvector GENERATED ALWAYS AS
                  (to_tsvector('simple', title || ' ' || context || ' ' || body || ' ' || keywords)) STORED
);
CREATE INDEX IF NOT EXISTS pack_chunks_country_idx ON pack_chunks (country, module);
CREATE INDEX IF NOT EXISTS pack_chunks_tsv_idx ON pack_chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS pack_chunks_embedding_idx ON pack_chunks USING hnsw (embedding vector_cosine_ops);

-- Free help contacts (legal aid, helplines, agriculture, health).
CREATE TABLE IF NOT EXISTS contacts (
    id        TEXT PRIMARY KEY,
    country   TEXT NOT NULL,
    kind      TEXT NOT NULL,                      -- legal_aid | helpline | agriculture | health | emergency
    name      TEXT NOT NULL,
    phone     TEXT,
    area      TEXT,
    free      BOOLEAN NOT NULL DEFAULT TRUE,
    source    TEXT NOT NULL
);

-- People, identified only by a salted hash of their channel id.
CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,                 -- sha256(salt + channel + channel_user_id)
    channel     TEXT NOT NULL,                    -- telegram | web | voice | sms
    country     TEXT NOT NULL DEFAULT 'BD',
    district    TEXT,
    language    TEXT NOT NULL DEFAULT 'bn',
    consented   BOOLEAN NOT NULL DEFAULT FALSE,   -- agreed to the privacy notice
    address     TEXT,                             -- channel address needed to reply (e.g. Telegram chat id); never a phone number
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Her income record. Shared with a lender only with explicit consent.
CREATE TABLE IF NOT EXISTS sales (
    id         BIGSERIAL PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product    TEXT,
    quantity   NUMERIC,
    unit       TEXT,
    amount     NUMERIC NOT NULL,
    currency   TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Anonymized cases for the evidence map. No user id, no message text.
CREATE TABLE IF NOT EXISTS cases (
    id         BIGSERIAL PRIMARY KEY,
    country    TEXT NOT NULL,
    district   TEXT,
    intent     TEXT NOT NULL,                     -- RIGHTS | SAFETY | EARN | ADVICE
    gap        TEXT,                              -- land_inheritance | unpaid_wages | family_support | safety_threats | other
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Safety escalations handed to a trained human.
CREATE TABLE IF NOT EXISTS escalations (
    id           BIGSERIAL PRIMARY KEY,
    user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel      TEXT NOT NULL,
    reason       TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'open',    -- open | contacted | closed
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    contacted_at TIMESTAMPTZ
);

-- Audit trail of every AI turn (for evaluation and lineage). Message text is kept 30 days max.
CREATE TABLE IF NOT EXISTS turns (
    id          BIGSERIAL PRIMARY KEY,
    user_id     TEXT REFERENCES users(id) ON DELETE CASCADE,
    channel     TEXT NOT NULL,
    language    TEXT NOT NULL,
    intent      TEXT NOT NULL,
    confidence  REAL,
    safety      TEXT NOT NULL,
    cited_ids   TEXT[] NOT NULL DEFAULT '{}',
    answered_by TEXT NOT NULL,                    -- claude | fallback | safety_rule
    model       TEXT,
    latency_ms  INTEGER,
    message     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Upgrades for databases created by earlier versions
ALTER TABLE users ADD COLUMN IF NOT EXISTS address TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_language TEXT;
ALTER TABLE turns ADD COLUMN IF NOT EXISTS reply TEXT;
ALTER TABLE turns ADD COLUMN IF NOT EXISTS steps JSONB;
ALTER TABLE turns ADD COLUMN IF NOT EXISTS law_country TEXT;
-- Helper replies waiting for a woman who wrote on the website (picked up by her open page; deleted after 30 days)
CREATE TABLE IF NOT EXISTS inbox (
    id            BIGSERIAL PRIMARY KEY,
    user_id       TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    escalation_id BIGINT,
    text          TEXT,
    delivered     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS inbox_user_idx ON inbox (user_id, delivered);
ALTER TABLE inbox ADD COLUMN IF NOT EXISTS quote TEXT;
ALTER TABLE inbox ADD COLUMN IF NOT EXISTS tg_message_id BIGINT;  -- the helper's message in the helpers' group  -- her message the helper answered  -- HerEvo's answer, so the conversation can continue (deleted after 30 days)  -- set when she asks for a language

-- Radar: anonymous warnings a woman chooses to share after a red flag (a bribe, pressure to sign, dowry).
-- No name, no phone, no text: only the country, an area she types (optional), the kind of place and what happened.
CREATE TABLE IF NOT EXISTS radar (
    id          BIGSERIAL PRIMARY KEY,
    country     TEXT NOT NULL,
    area        TEXT,
    place       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS radar_country_time ON radar (country, created_at);

-- Accounts: a name she chooses and a PIN (no phone number, no email). Only a salted hash of the PIN is kept.
CREATE TABLE IF NOT EXISTS accounts (
    id            TEXT PRIMARY KEY,
    name_key      TEXT UNIQUE NOT NULL,           -- the name, lower-cased, to find the account
    display_name  TEXT NOT NULL,
    pin_hash      TEXT NOT NULL,                  -- pbkdf2-sha256 with its own salt
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Her phone number or email lets her log in without remembering the exact name. Only a keyed fingerprint is kept
-- (and a hint such as "•••• 4821"): the number itself cannot be read back from the database, by anyone.
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS contact_key TEXT UNIQUE;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS contact_hint TEXT;
-- true once the fingerprint uses CONTACT_KEY (an environment secret outside the database), not the app_secrets key
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS contact_key_env BOOLEAN NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS app_secrets (
    name   TEXT PRIMARY KEY,
    value  TEXT NOT NULL                          -- made once on this server, never sent anywhere
);
CREATE TABLE IF NOT EXISTS account_tokens (
    token_hash  TEXT PRIMARY KEY,
    account_id  TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Her chat history (only when she has an account; she can delete any chat or the whole account).
CREATE TABLE IF NOT EXISTS chats (
    id          TEXT PRIMARY KEY,
    account_id  TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chats_account ON chats (account_id, updated_at DESC);
CREATE TABLE IF NOT EXISTS chat_messages (
    id          BIGSERIAL PRIMARY KEY,
    chat_id     TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,                    -- her | herevo | helper
    text        TEXT NOT NULL,
    extra       JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chat_messages_chat ON chat_messages (chat_id, id);

-- HerEvo Circle: women's savings groups. HerEvo listens to the weekly meeting and keeps the group's books.
-- `owner` is the device or account that runs the group (the champion). Members are names only.
CREATE TABLE IF NOT EXISTS groups (
    id             TEXT PRIMARY KEY,
    owner          TEXT NOT NULL,
    name           TEXT NOT NULL,
    place          TEXT,
    country        TEXT NOT NULL DEFAULT 'BD',
    lang           TEXT NOT NULL DEFAULT 'bn',
    weekly_saving  INTEGER NOT NULL DEFAULT 50,
    service_pct    NUMERIC NOT NULL DEFAULT 5,     -- the group's own charge on loans
    instalments    INTEGER NOT NULL DEFAULT 10,    -- weekly instalments for a loan, unless the meeting says otherwise
    opening_fund   INTEGER NOT NULL DEFAULT 0,
    consent_agreed INTEGER NOT NULL DEFAULT 0,     -- members who voted to share the credit profile with a lender
    sample         BOOLEAN NOT NULL DEFAULT false, -- made-up demo group
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS groups_owner ON groups (owner);
-- A partner (an NGO or programme officer with an account) follows a group only after the group's leader gives them a
-- one-time code. The leader sees every link and can end it. Partners see numbers and cases, never member names.
CREATE TABLE IF NOT EXISTS group_invites (
    code_hash    TEXT PRIMARY KEY,                -- sha256 of the code; the code itself is shown once and not kept
    group_id     TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    partner_name TEXT NOT NULL,                   -- who the leader meant it for, e.g. "Legal aid, Kurigram"
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS group_links (
    id           BIGSERIAL PRIMARY KEY,
    group_id     TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    partner      TEXT NOT NULL,                   -- the partner's account session id ("acct-...")
    partner_name TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (group_id, partner)
);
CREATE INDEX IF NOT EXISTS group_links_partner ON group_links (partner);
CREATE TABLE IF NOT EXISTS group_members (
    id          BIGSERIAL PRIMARY KEY,
    group_id    TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    active      BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS group_members_group ON group_members (group_id);
CREATE TABLE IF NOT EXISTS meetings (
    id          BIGSERIAL PRIMARY KEY,
    group_id    TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    held_on     DATE NOT NULL DEFAULT current_date,
    status      TEXT NOT NULL DEFAULT 'open',     -- open | closed
    transcript  JSONB NOT NULL DEFAULT '[]',
    summary     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    closed_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS meetings_group ON meetings (group_id, held_on);
CREATE TABLE IF NOT EXISTS group_loans (
    id           BIGSERIAL PRIMARY KEY,
    group_id     TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    member_id    BIGINT REFERENCES group_members(id) ON DELETE SET NULL,
    meeting_id   BIGINT REFERENCES meetings(id) ON DELETE CASCADE,
    principal    INTEGER NOT NULL,
    total        INTEGER NOT NULL DEFAULT 0,
    instalment   INTEGER NOT NULL DEFAULT 0,
    instalments  INTEGER NOT NULL DEFAULT 10,
    purpose      TEXT,
    status       TEXT NOT NULL DEFAULT 'asked',   -- asked | approved | declined
    votes_for    INTEGER,
    votes_against INTEGER,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS group_events (
    id          BIGSERIAL PRIMARY KEY,
    group_id    TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    meeting_id  BIGINT REFERENCES meetings(id) ON DELETE CASCADE,
    member_id   BIGINT REFERENCES group_members(id) ON DELETE SET NULL,
    loan_id     BIGINT REFERENCES group_loans(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,                    -- saving | repayment | fine | loan_out | absent | excused
    amount      INTEGER NOT NULL DEFAULT 0,
    said        TEXT,                             -- the words it came from
    source      TEXT NOT NULL DEFAULT 'ai',       -- ai | rules | hand
    undone      BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS group_events_group ON group_events (group_id, meeting_id);
CREATE TABLE IF NOT EXISTS group_cases (
    id          BIGSERIAL PRIMARY KEY,
    group_id    TEXT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    member_id   BIGINT REFERENCES group_members(id) ON DELETE SET NULL,
    meeting_id  BIGINT REFERENCES meetings(id) ON DELETE SET NULL,
    kind        TEXT NOT NULL,                    -- land | violence | bribe | money | health | other
    place       TEXT,                             -- for a bribe: which office
    detail      TEXT,
    plan        JSONB,                            -- HerEvo's first steps
    status      TEXT NOT NULL DEFAULT 'open',     -- open | rights | papers | office | resolved
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Her goals (the Journey Engine): what she wants, broken into steps from Discover to Grow.
CREATE TABLE IF NOT EXISTS goals (
    id          BIGSERIAL PRIMARY KEY,
    owner       TEXT NOT NULL,                    -- her device or account session id
    title       TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'other',    -- business | job | savings | rights | farm | learn | other
    said        TEXT,
    steps       JSONB NOT NULL DEFAULT '[]',
    ask         TEXT,
    lang        TEXT NOT NULL DEFAULT 'bn',
    country     TEXT NOT NULL DEFAULT 'BD',
    status      TEXT NOT NULL DEFAULT 'active',   -- active | done | dropped
    source      TEXT NOT NULL DEFAULT 'ai',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS goals_owner ON goals (owner, updated_at DESC);
-- The expert & partner portal: notes, the next appointment and who handles a case raised in a meeting.
ALTER TABLE group_cases ADD COLUMN IF NOT EXISTS notes JSONB NOT NULL DEFAULT '[]';
ALTER TABLE group_cases ADD COLUMN IF NOT EXISTS next_date DATE;
ALTER TABLE group_cases ADD COLUMN IF NOT EXISTS assigned TEXT;

-- What the AI did, for the console: which tool, language and model, how long it took. No words, names or numbers.
CREATE TABLE IF NOT EXISTS activity (
    id          BIGSERIAL PRIMARY KEY,
    tool        TEXT NOT NULL,
    lang        TEXT,
    country     TEXT,
    model       TEXT,
    source      TEXT,
    ms          INTEGER,
    ok          BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS activity_time ON activity (created_at DESC);

-- Voice clips made by the server voice, kept so the same sentence never spends the daily voice limit twice.
CREATE TABLE IF NOT EXISTS tts_cache (
    key         TEXT PRIMARY KEY,
    lang        TEXT NOT NULL,
    audio       BYTEA NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- the khata: her record, sealed
-- Every entry is chained to the one before it by a fingerprint (sha256), so nobody can quietly change or remove
-- one later. Mistakes are never edited away: a new entry voids the old one, as in any honest ledger.
CREATE TABLE IF NOT EXISTS khata (
    id           BIGSERIAL PRIMARY KEY,
    owner        TEXT NOT NULL,
    seq          INT NOT NULL,
    kind         TEXT NOT NULL,     -- saving | repayment | loan | income | expense | office_fee | bribe_ask | promise | threat | paper | health | land | event | void
    title        TEXT NOT NULL,
    amount       NUMERIC,
    currency     TEXT,
    person       TEXT,
    place        TEXT,
    happened_on  DATE NOT NULL,
    said         TEXT,              -- her own words, only if she keeps them
    source       TEXT NOT NULL,     -- voice | text | paper | office | meeting | diary | case | sample
    lang         TEXT NOT NULL DEFAULT 'bn',
    country      TEXT NOT NULL DEFAULT 'BD',
    voids        INT,
    witnesses    JSONB NOT NULL DEFAULT '[]',
    prev_hash    TEXT NOT NULL,
    hash         TEXT NOT NULL,
    sample       BOOLEAN NOT NULL DEFAULT false,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (owner, seq)
);
-- A partner (lender, legal aid, programme) sees a proof only while she allows it, and never her words.
CREATE TABLE IF NOT EXISTS khata_consents (
    token        TEXT PRIMARY KEY,
    owner        TEXT NOT NULL,
    partner      TEXT NOT NULL,
    purpose      TEXT NOT NULL,     -- credit | legal | programme
    said         TEXT,
    expires_at   TIMESTAMPTZ NOT NULL,
    revoked      BOOLEAN NOT NULL DEFAULT false,
    views        INT NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS khata_consents_owner ON khata_consents (owner);
-- What is coming up: HerEvo calls her about it, so she never has to remember or ask.
CREATE TABLE IF NOT EXISTS reminders (
    id           BIGSERIAL PRIMARY KEY,
    owner        TEXT NOT NULL,
    due_at       TIMESTAMPTZ NOT NULL,
    what         TEXT NOT NULL,
    kind         TEXT NOT NULL DEFAULT 'other',   -- office | hearing | loan | health | meeting | other
    href         TEXT,
    lang         TEXT NOT NULL DEFAULT 'bn',
    status       TEXT NOT NULL DEFAULT 'planned', -- planned | called | done
    source       TEXT NOT NULL DEFAULT 'her',
    sample       BOOLEAN NOT NULL DEFAULT false,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS reminders_owner ON reminders (owner, due_at);

-- "Did this help?" under an answer: one tap, no words and no person, so outcomes can be counted in a pilot.
CREATE TABLE IF NOT EXISTS feedback (
    id          BIGSERIAL PRIMARY KEY,
    helpful     BOOLEAN NOT NULL,
    intent      TEXT,
    answered_by TEXT,
    country     TEXT,
    language    TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Where the answer was (chat, feelings, a tool), why it did not help, an optional note, and HerEvo's own words
-- (never hers), so the team can see what went wrong. Still no session and no person.
ALTER TABLE feedback ADD COLUMN IF NOT EXISTS place TEXT;
ALTER TABLE feedback ADD COLUMN IF NOT EXISTS reason TEXT;
ALTER TABLE feedback ADD COLUMN IF NOT EXISTS note TEXT;
ALTER TABLE feedback ADD COLUMN IF NOT EXISTS answer TEXT;
-- General feedback about the app is a note with no thumb: helpful is empty, so it never counts as a yes or a no.
ALTER TABLE feedback ALTER COLUMN helpful DROP NOT NULL;

-- Witnessed proof (proofs.py). Her circle: people who can confirm, reached by phone. The number is encrypted;
-- a keyed fingerprint finds it. One phone is one witness.
CREATE TABLE IF NOT EXISTS circle (
    id          BIGSERIAL PRIMARY KEY,
    owner       TEXT NOT NULL,
    name        TEXT NOT NULL,
    relation    TEXT,
    phone_enc   TEXT NOT NULL,
    phone_key   TEXT NOT NULL,
    phone_hint  TEXT,
    country     TEXT NOT NULL DEFAULT 'BD',
    active      BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS circle_owner ON circle (owner);
CREATE INDEX IF NOT EXISTS circle_phone ON circle (phone_key);
CREATE TABLE IF NOT EXISTS witness_requests (
    id            BIGSERIAL PRIMARY KEY,
    owner         TEXT NOT NULL,
    circle_id     BIGINT NOT NULL REFERENCES circle(id) ON DELETE CASCADE,
    subject_kind  TEXT NOT NULL,      -- khata | incident | claim | meeting
    subject_ref   TEXT NOT NULL,
    subject_hash  TEXT NOT NULL,      -- the record as it was when asked: a later change voids the answer
    statement     TEXT NOT NULL,      -- what the witness is asked, in her words' place: short, no private detail
    asker         TEXT,
    code          TEXT NOT NULL,
    token         TEXT NOT NULL UNIQUE,
    lang          TEXT NOT NULL DEFAULT 'bn',
    status        TEXT NOT NULL DEFAULT 'sent',   -- sent | yes | no
    channel       TEXT,                           -- sms | ussd | link
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    answered_at   TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS witness_requests_subject ON witness_requests (owner, subject_kind, subject_ref);
CREATE INDEX IF NOT EXISTS witness_requests_code ON witness_requests (code, status);
CREATE TABLE IF NOT EXISTS proofs (
    id            TEXT PRIMARY KEY,   -- HP-XXXX-XXXX
    owner         TEXT NOT NULL,
    subject_kind  TEXT NOT NULL,
    subject_ref   TEXT NOT NULL,
    claim         JSONB NOT NULL,     -- what is proven: never her words, never a witness's number
    signature     TEXT NOT NULL,      -- Ed25519 over the canonical claim
    revoked       BOOLEAN NOT NULL DEFAULT false,
    views         INT NOT NULL DEFAULT 0,
    issued_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS proofs_owner ON proofs (owner);
CREATE TABLE IF NOT EXISTS sms_outbox (
    id          BIGSERIAL PRIMARY KEY,
    to_key      TEXT NOT NULL,
    body        TEXT NOT NULL,
    provider    TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sms_outbox_to ON sms_outbox (to_key, id);

-- The samity confirmed by its members (samity.py): each member's phone is a person in the owner's circle.
ALTER TABLE group_members ADD COLUMN IF NOT EXISTS circle_id BIGINT;

-- Partners and the credit passport (partners.py, passport.py, pricing.py). The API key is stored only as a hash.
CREATE TABLE IF NOT EXISTS partners (
    id          TEXT PRIMARY KEY,       -- pt_xxxxxxxxxx
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL,          -- lender | ngo | legal
    country     TEXT NOT NULL DEFAULT 'BD',
    email       TEXT,
    plan        TEXT NOT NULL DEFAULT 'pilot',
    key_hash    TEXT NOT NULL UNIQUE,
    key_hint    TEXT NOT NULL,
    active      BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS passport_shares (
    token        TEXT PRIMARY KEY,      -- CP-XXXX-XXXX: the code she gives a lender
    owner        TEXT NOT NULL,
    holder       TEXT NOT NULL DEFAULT 'self',   -- self | member
    group_id     TEXT,
    member_id    BIGINT,
    partner      TEXT,                  -- who she meant it for, in her words
    dividend_gid TEXT,                  -- the group that gets the proof dividend
    revoked      BOOLEAN NOT NULL DEFAULT false,
    expires_at   TIMESTAMPTZ NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS passport_shares_owner ON passport_shares (owner);
CREATE TABLE IF NOT EXISTS passport_checks (
    id           BIGSERIAL PRIMARY KEY,
    token        TEXT NOT NULL,
    partner_id   TEXT NOT NULL REFERENCES partners(id),
    owner        TEXT NOT NULL,
    fee          INTEGER NOT NULL,
    dividend     INTEGER NOT NULL,
    currency     TEXT NOT NULL,
    dividend_gid TEXT,
    score        INTEGER,
    at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS passport_checks_partner ON passport_checks (partner_id, at);
CREATE INDEX IF NOT EXISTS passport_checks_token ON passport_checks (token);

-- The evidence file and the claim file (cases.py). Every item has a receipt signed by HerEvo. Deleting a file
-- deletes its items and its shares.
CREATE TABLE IF NOT EXISTS case_files (
    id          TEXT PRIMARY KEY,     -- CF-XXXX-XXXX
    owner       TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'evidence',   -- evidence | claim
    title       TEXT NOT NULL,
    about       TEXT NOT NULL DEFAULT 'other',
    country     TEXT NOT NULL DEFAULT 'BD',
    lang        TEXT NOT NULL DEFAULT 'bn',
    claim       JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS case_files_owner ON case_files (owner);
CREATE TABLE IF NOT EXISTS case_items (
    id          BIGSERIAL PRIMARY KEY,
    case_id     TEXT NOT NULL REFERENCES case_files(id) ON DELETE CASCADE,
    owner       TEXT NOT NULL,
    kind        TEXT NOT NULL,        -- note | photo | audio | document | khata
    mime        TEXT,
    data        BYTEA,
    sha256      TEXT NOT NULL,
    size        INTEGER NOT NULL DEFAULT 0,
    caption     TEXT,
    text        TEXT,
    khata_seq   INTEGER,
    happened_on DATE,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    receipt     JSONB
);
CREATE INDEX IF NOT EXISTS case_items_case ON case_items (case_id, id);
CREATE TABLE IF NOT EXISTS case_shares (
    token       TEXT PRIMARY KEY,     -- EV-XXXX-XXXX: the code she gives legal aid
    owner       TEXT NOT NULL,
    case_id     TEXT NOT NULL REFERENCES case_files(id) ON DELETE CASCADE,
    partner     TEXT,
    views       INTEGER NOT NULL DEFAULT 0,
    revoked     BOOLEAN NOT NULL DEFAULT false,
    expires_at  TIMESTAMPTZ NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE groups ADD COLUMN IF NOT EXISTS partner_id TEXT;   -- the NGO programme this group joined, by its code

ALTER TABLE escalations ADD COLUMN IF NOT EXISTS kind TEXT;   -- self_harm | danger | harm_intent | person
-- The helper desk (desk.py): reminders for waiting cases, and one-tap suggested replies.
ALTER TABLE escalations ADD COLUMN IF NOT EXISTS nudges INTEGER NOT NULL DEFAULT 0;
ALTER TABLE escalations ADD COLUMN IF NOT EXISTS last_nudge_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS helper_suggestions (
    id          BIGSERIAL PRIMARY KEY,
    case_id     BIGINT NOT NULL REFERENCES escalations(id) ON DELETE CASCADE,
    text        TEXT NOT NULL,        -- in her language
    text_en     TEXT,                 -- for the helper
    used_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per khata save request (the app sends one id per confirmation and reuses it on a retry), so a retry after a
-- lost answer returns the entries already sealed instead of sealing them twice. seqs is NULL while the first is running.
CREATE TABLE IF NOT EXISTS khata_requests (
    owner       TEXT NOT NULL,
    request_id  TEXT NOT NULL,
    seqs        INT[],
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, request_id)
);

-- Wrong PINs, so that a guesser cannot start again after a server restart. `who` is an account id, or a hash when no
-- account matches: never a name or a number. Cleared when she logs in, and purged after two days.
CREATE TABLE IF NOT EXISTS login_fails (
    who  TEXT NOT NULL,
    at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS login_fails_who ON login_fails (who, at);
-- A lender in one country, a group in another: the fee is in the lender's money, the dividend in the group's.
ALTER TABLE passport_checks ADD COLUMN IF NOT EXISTS dividend_currency TEXT;

-- My day: her to-dos ("task", once), habits and medicines (every day; `marks` holds the days she ticked them).
CREATE TABLE IF NOT EXISTS day_items (
    id          BIGSERIAL PRIMARY KEY,
    owner       TEXT NOT NULL,                    -- her device or account session id
    kind        TEXT NOT NULL DEFAULT 'task',     -- task | habit | medicine
    title       TEXT NOT NULL,
    due_on      DATE,                             -- a task's day in her country; NULL for "some time" and for habits
    due_time    TEXT,                             -- "HH:MM" in her country, or NULL
    marks       JSONB NOT NULL DEFAULT '[]',      -- habit and medicine: ISO days she ticked it
    done_at     TIMESTAMPTZ,                      -- task: when she ticked it
    lang        TEXT NOT NULL DEFAULT 'bn',
    country     TEXT NOT NULL DEFAULT 'BD',
    source      TEXT NOT NULL DEFAULT 'text',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS day_items_owner ON day_items (owner, done_at);

-- Health check-in: one row per day she checks in; only for her, removed with her account. No free text is kept.
CREATE TABLE IF NOT EXISTS health_checkins (
    owner       TEXT NOT NULL,
    day         DATE NOT NULL,
    sleep_h     NUMERIC(4,1),
    water       NUMERIC(4,1),                     -- glasses
    mood        TEXT,                             -- great | good | okay | low | very_low
    bp_sys      NUMERIC(5,1),
    bp_dia      NUMERIC(5,1),
    symptoms    TEXT[] NOT NULL DEFAULT '{}',
    pregnant    BOOLEAN NOT NULL DEFAULT false,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (owner, day)
);
