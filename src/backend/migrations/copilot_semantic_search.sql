-- Explicit administrator migration, never run on API startup.
-- First install the server package; extension installation requires suitable rights.
-- Review/run in an isolated database before applying to any shared database.
BEGIN;
SET LOCAL lock_timeout = '3s';
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA IF NOT EXISTS copilot_search;
REVOKE ALL ON SCHEMA copilot_search FROM PUBLIC;
CREATE TABLE IF NOT EXISTS copilot_search.turn_embeddings (
    scope varchar(32) NOT NULL,
    turn_id uuid NOT NULL,
    file_id uuid NOT NULL,
    week_start date,
    embedding_version varchar(128) NOT NULL,
    embedding public.vector(1024) NOT NULL,
    indexed_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scope, turn_id, embedding_version)
);
REVOKE ALL ON copilot_search.turn_embeddings FROM PUBLIC;
-- Deliberately no approximate vector index in phase 1. The primary-key scope prefix
-- limits exact cosine-distance search to the account/organization/site/schedule.
-- Grant USAGE on this schema + SELECT on this table to the API role, and
-- SELECT/INSERT/UPDATE to the indexing role, using reviewed real role names.
COMMIT;
