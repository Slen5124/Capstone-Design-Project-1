-- Explicit migration. No original tables or conversation files are changed.
BEGIN;
SET LOCAL lock_timeout='3s';
CREATE SCHEMA IF NOT EXISTS copilot_search;
REVOKE ALL ON SCHEMA copilot_search FROM PUBLIC;
CREATE TABLE IF NOT EXISTS copilot_search.turn_lexical (
    scope varchar(32) NOT NULL,
    turn_id uuid NOT NULL,
    file_id uuid NOT NULL,
    week_start date,
    user_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    site_id uuid NOT NULL,
    schedule_id uuid,
    asked_at timestamptz NOT NULL,
    index_version varchar(64) NOT NULL,
    question_tf jsonb NOT NULL,
    answer_tf jsonb NOT NULL,
    terms text[] NOT NULL,
    doc_length integer NOT NULL CHECK (doc_length>0),
    indexed_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(scope, turn_id, index_version)
);
CREATE INDEX IF NOT EXISTS turn_lexical_terms_gin ON copilot_search.turn_lexical USING gin(terms);
REVOKE ALL ON copilot_search.turn_lexical FROM PUBLIC;
-- Administrator grants USAGE on the schema and SELECT/INSERT/UPDATE/DELETE on
-- this dedicated index table to the existing API/index-maintenance roles.
COMMIT;
