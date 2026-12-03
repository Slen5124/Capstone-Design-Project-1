-- PostgreSQL 16. Apply exactly once after a verified backup and clone rehearsal.
-- This migration is intentionally separate from already-applied migrations 001-010.
-- It allows terminal held records with no eligible representative photo while
-- preserving stricter provenance rules for recommendations and official results.

SET LOCAL lock_timeout = '15s';
SET LOCAL statement_timeout = '120s';

ALTER TABLE daily_records
    ALTER COLUMN captured_at DROP NOT NULL,
    ALTER COLUMN photo_file_id DROP NOT NULL;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM daily_records
        WHERE status = 'completed'
          AND NOT (
              (selection_state IN ('finalized', 'held')
               AND selection_file_id IS NOT NULL
               AND finalize_request_id IS NOT NULL
               AND selection_digest IS NOT NULL
               AND finalized_at IS NOT NULL
               AND selection_version > 0)
              OR (model_version_id IS NOT NULL AND result_file_id IS NOT NULL)
          )
    ) THEN
        RAISE EXCEPTION 'Migration 011 stopped: a completed daily record lacks a valid legacy result or selection audit';
    END IF;

    IF EXISTS (
        SELECT 1 FROM daily_records
        WHERE selection_state IN ('finalized', 'held')
          AND NOT (
              (selection_state = 'held'
               AND selected_candidate_id IS NULL
               AND photo_file_id IS NULL
               AND captured_at IS NULL
               AND result_file_id IS NULL
               AND model_version_id IS NULL)
              OR (selection_state = 'held'
                  AND selected_candidate_id IS NOT NULL
                  AND photo_file_id IS NOT NULL
                  AND captured_at IS NOT NULL
                  AND result_file_id IS NULL
                  AND model_version_id IS NULL)
              OR (selection_state = 'finalized'
                  AND selected_candidate_id IS NOT NULL
                  AND photo_file_id IS NOT NULL
                  AND captured_at IS NOT NULL
                  AND result_file_id IS NOT NULL
                  AND model_version_id IS NOT NULL)
          )
    ) THEN
        RAISE EXCEPTION 'Migration 011 stopped: an existing vision record conflicts with representative-state rules';
    END IF;
END $$;

-- Migration 007 replaced the original completed-record check with this named
-- constraint. Keep legacy completed rows valid when they have model + result;
-- new finalized/held records must carry a complete selection audit.
ALTER TABLE daily_records
    DROP CONSTRAINT IF EXISTS daily_records_completed_requires_analysis;

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_completed_requires_analysis
    CHECK (status <> 'completed' OR
           (selection_state IN ('finalized', 'held')
            AND selection_file_id IS NOT NULL
            AND finalize_request_id IS NOT NULL
            AND selection_digest IS NOT NULL
            AND finalized_at IS NOT NULL
            AND selection_version > 0)
           OR (model_version_id IS NOT NULL AND result_file_id IS NOT NULL));

-- held + NULL selected_candidate means every candidate failed the quality
-- thresholds (or inference failed): there is no representative photo/time.
-- A quality-approved recommendation is held but keeps its candidate/photo/time;
-- official result/model values remain NULL. Finalized official records require
-- the selected candidate, photo/time and model/result pointers.
ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_vision_representative_consistency
    CHECK (
        selection_state NOT IN ('finalized', 'held')
        OR (selection_state = 'held'
            AND selected_candidate_id IS NULL
            AND photo_file_id IS NULL
            AND captured_at IS NULL
            AND result_file_id IS NULL
            AND model_version_id IS NULL)
        OR (selection_state = 'held'
            AND selected_candidate_id IS NOT NULL
            AND photo_file_id IS NOT NULL
            AND captured_at IS NOT NULL
            AND result_file_id IS NULL
            AND model_version_id IS NULL)
        OR (selection_state = 'finalized'
            AND selected_candidate_id IS NOT NULL
            AND photo_file_id IS NOT NULL
            AND captured_at IS NOT NULL
            AND result_file_id IS NOT NULL
            AND model_version_id IS NOT NULL)
    );

COMMENT ON CONSTRAINT daily_records_vision_representative_consistency ON daily_records IS
    'A held daily record has either one quality-eligible recommendation or no representative; finalized records point to the official selected result.';
