-- HealthAI database schema. Safe to run repeatedly: every statement uses IF NOT EXISTS,
-- so adding a table here simply creates it the next time the app starts.
-- Dates are stored as text in ISO format (YYYY-MM-DD), which sorts correctly.
-- Timestamps use SQLite datetime('now'), which is UTC.

CREATE TABLE IF NOT EXISTS health_records (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    category          TEXT    NOT NULL,
    record_date       TEXT    NOT NULL,
    notes             TEXT,
    measurement_name  TEXT,
    measurement_value REAL,
    measurement_unit  TEXT,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_health_records_date     ON health_records (record_date);
CREATE INDEX IF NOT EXISTS idx_health_records_category ON health_records (category);

-- Assistant conversation. source_kind says where an answer came from:
-- 'ai' (an AI provider), 'fallback' (built-in content) or 'safety' (built-in safety message).
CREATE TABLE IF NOT EXISTS chat_messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content      TEXT NOT NULL CHECK (length(trim(content)) > 0),
    source_kind  TEXT CHECK (source_kind IN ('ai', 'fallback', 'safety')),
    source_label TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);