-- Run ONCE in the Neon SQL editor as the database owner, after the migrations.
-- Replace CHANGE_ME with a long random password. Never commit the real one.
-- The app connects as this role, so row-level security always applies to it.
CREATE ROLE healthai_app LOGIN PASSWORD 'CHANGE_ME' NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA public TO healthai_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON users, health_records, chat_messages, import_log, login_attempts TO healthai_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO healthai_app;
