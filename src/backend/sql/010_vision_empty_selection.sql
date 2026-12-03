-- Permit a terminal held daily record when every inference failed and there is
-- no successful candidate to reference. The selection JSON remains required.
SET LOCAL lock_timeout = '15s';
SET LOCAL statement_timeout = '120s';

ALTER TABLE daily_records
    DROP CONSTRAINT daily_records_held_selection_complete;

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_held_selection_complete
    CHECK (selection_state <> 'held' OR
           (selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL
            AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL
            AND selection_version > 0
            AND (selected_candidate_id IS NOT NULL OR
                 (result_file_id IS NULL AND model_version_id IS NULL))));

COMMENT ON CONSTRAINT daily_records_held_selection_complete ON daily_records IS
    'Held records require a selection audit file; selected candidate is nullable when all attempts failed.';
