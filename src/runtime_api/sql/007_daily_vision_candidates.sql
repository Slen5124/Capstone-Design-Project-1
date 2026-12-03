-- PostgreSQL 16. Apply exactly once with psql -1 -v ON_ERROR_STOP=1 after
-- a verified database + file-store backup and a clone rehearsal.
-- This migration intentionally contains no model weights, site mappings, or sample rows.

SET LOCAL lock_timeout = '15s';
SET LOCAL statement_timeout = '120s';

-- Approved server-owned mapping. Clients may select its version but may not submit ROI data.
CREATE TABLE vision_location_mappings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL,
    location_id UUID NOT NULL,
    schedule_id UUID NOT NULL,
    view_key TEXT NOT NULL CHECK (length(btrim(view_key)) BETWEEN 1 AND 128),
    mapping_version TEXT NOT NULL CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'),
    model_key TEXT NOT NULL CHECK (length(btrim(model_key)) BETWEEN 1 AND 128),
    model_version_id UUID NOT NULL REFERENCES model_versions(id),
    model_fingerprint TEXT NOT NULL CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'),
    roi_fingerprint TEXT NOT NULL CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'),
    quality_policy_version TEXT NOT NULL CHECK (length(btrim(quality_policy_version)) BETWEEN 1 AND 64),
    target_map JSONB NOT NULL CHECK (jsonb_typeof(target_map) = 'array' AND jsonb_array_length(target_map) > 0),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'retired')),
    approved_by UUID REFERENCES users(id),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (site_id, id),
    UNIQUE (site_id, location_id, schedule_id, view_key, mapping_version),
    FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id),
    FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id),
    CHECK (status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);

CREATE UNIQUE INDEX vision_location_mappings_one_approved_idx
    ON vision_location_mappings(site_id, location_id, schedule_id, view_key)
    WHERE status = 'approved';

-- One row per accepted photo inference attempt. All files remain outside PostgreSQL.
CREATE TABLE vision_photo_candidates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL,
    daily_record_id UUID NOT NULL,
    photo_file_id UUID NOT NULL,
    mapping_id UUID NOT NULL,
    model_version_id UUID NOT NULL REFERENCES model_versions(id),
    captured_at TIMESTAMPTZ NOT NULL,
    capture_slot TIMESTAMPTZ NOT NULL,
    view_key TEXT NOT NULL CHECK (length(btrim(view_key)) BETWEEN 1 AND 128),
    mapping_version TEXT NOT NULL CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'),
    model_fingerprint TEXT NOT NULL CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'),
    roi_fingerprint TEXT NOT NULL CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'),
    quality_policy_version TEXT NOT NULL CHECK (length(btrim(quality_policy_version)) BETWEEN 1 AND 64),
    source_sha256 TEXT NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    request_id UUID NOT NULL,
    request_digest TEXT NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    result_digest TEXT CHECK (result_digest IS NULL OR result_digest ~ '^[0-9a-f]{64}$'),
    input_fingerprint TEXT NOT NULL CHECK (input_fingerprint ~ '^[0-9a-f]{64}$'),
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'processing', 'succeeded', 'failed', 'late')),
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at TIMESTAMPTZ,
    claim_id UUID,
    claim_owner TEXT CHECK (claim_owner IS NULL OR length(claim_owner) <= 128),
    claim_expires_at TIMESTAMPTZ,
    error_code TEXT CHECK (error_code IS NULL OR length(error_code) <= 128),
    temp_key TEXT,
    archive_key TEXT,
    archive_expires_at TIMESTAMPTZ,
    expired_at TIMESTAMPTZ,
    manifest_sha256 TEXT CHECK (manifest_sha256 IS NULL OR manifest_sha256 ~ '^[0-9a-f]{64}$'),
    result_file_id UUID,
    quality_summary JSONB CHECK (quality_summary IS NULL OR jsonb_typeof(quality_summary) = 'object'),
    rank INTEGER CHECK (rank IS NULL OR rank > 0),
    selection_reason TEXT CHECK (selection_reason IS NULL OR length(selection_reason) <= 256),
    artifact_state TEXT NOT NULL DEFAULT 'none'
        CHECK (artifact_state IN ('none', 'temp', 'archiving', 'archived', 'selected', 'expired')),
    run_revision INTEGER NOT NULL DEFAULT 1 CHECK (run_revision > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    UNIQUE (site_id, id),
    UNIQUE (site_id, daily_record_id, id),
    UNIQUE (site_id, request_id),
    UNIQUE (site_id, daily_record_id, input_fingerprint, run_revision),
    FOREIGN KEY (site_id, daily_record_id) REFERENCES daily_records(site_id, id),
    FOREIGN KEY (site_id, photo_file_id) REFERENCES files(site_id, id),
    FOREIGN KEY (site_id, result_file_id) REFERENCES files(site_id, id),
    FOREIGN KEY (site_id, mapping_id) REFERENCES vision_location_mappings(site_id, id),
    CHECK ((status = 'processing') = (claim_id IS NOT NULL AND claim_owner IS NOT NULL AND claim_expires_at IS NOT NULL)),
    CHECK (status <> 'succeeded' OR
           (manifest_sha256 IS NOT NULL AND quality_summary IS NOT NULL
            AND (result_file_id IS NOT NULL OR artifact_state = 'expired'))),
    CHECK (artifact_state <> 'archived' OR (archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL
           AND archive_expires_at IS NOT NULL)),
    CHECK (artifact_state <> 'selected' OR (archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL
           AND archive_expires_at IS NULL)),
    CHECK (artifact_state <> 'expired' OR (archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL
           AND archive_expires_at IS NOT NULL AND expired_at IS NOT NULL AND result_file_id IS NULL))
);

CREATE INDEX vision_photo_candidates_claim_idx
    ON vision_photo_candidates(status, next_attempt_at, created_at)
    WHERE status IN ('queued', 'failed');
CREATE INDEX vision_photo_candidates_daily_idx
    ON vision_photo_candidates(site_id, daily_record_id, captured_at, id);
CREATE INDEX vision_photo_candidates_lease_idx
    ON vision_photo_candidates(claim_expires_at)
    WHERE status = 'processing';

-- New daily records are pending until candidate selection/finalization.
ALTER TABLE daily_records
    ADD COLUMN selection_state TEXT NOT NULL DEFAULT 'legacy'
        CHECK (selection_state IN ('legacy', 'collecting', 'finalizing', 'finalized', 'held')),
    ADD COLUMN selection_version INTEGER NOT NULL DEFAULT 0 CHECK (selection_version >= 0),
    ADD COLUMN selected_candidate_id UUID,
    ADD COLUMN selection_file_id UUID,
    ADD COLUMN selection_policy_version TEXT,
    ADD COLUMN finalize_request_id UUID,
    ADD COLUMN selection_digest TEXT CHECK (selection_digest IS NULL OR selection_digest ~ '^[0-9a-f]{64}$'),
    ADD COLUMN finalized_at TIMESTAMPTZ;

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_finalized_selection_complete
    CHECK (selection_state <> 'finalized' OR
           (selected_candidate_id IS NOT NULL AND selection_file_id IS NOT NULL
            AND finalized_at IS NOT NULL AND selection_version > 0));

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_held_selection_complete
    CHECK (selection_state <> 'held' OR
           (selected_candidate_id IS NOT NULL AND selection_file_id IS NOT NULL
            AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL
            AND finalized_at IS NOT NULL AND selection_version > 0));

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_selected_candidate_fk
    FOREIGN KEY (site_id, id, selected_candidate_id)
    REFERENCES vision_photo_candidates(site_id, daily_record_id, id);

ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_selection_file_fk
    FOREIGN KEY (site_id, selection_file_id) REFERENCES files(site_id, id);

-- UPerNet is a model head in the shipped DINOv2 model, not a replacement for legacy models.
DO $$
DECLARE constraint_name TEXT;
BEGIN
    FOR constraint_name IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'model_versions'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%model_type%'
    LOOP
        EXECUTE format('ALTER TABLE model_versions DROP CONSTRAINT %I', constraint_name);
    END LOOP;
END $$;
ALTER TABLE model_versions
    ADD CONSTRAINT model_versions_model_type_check
    CHECK (model_type IN ('unet', 'mask-rcnn', 'deeplab-v3', 'upernet'));

-- Existing completed records retain report linkage. New completion no longer requires a PDF
-- in daily_records because weekly Agent reports are versioned independently in agent_reports.
DO $$
DECLARE constraint_name TEXT;
BEGIN
    IF EXISTS (
        SELECT 1 FROM daily_records
        WHERE status = 'completed' AND (model_version_id IS NULL OR result_file_id IS NULL)
    ) THEN
        RAISE EXCEPTION 'Completed daily record analysis references are incomplete';
    END IF;
    FOR constraint_name IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'daily_records'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%report_file_id%'
          AND pg_get_constraintdef(oid) ILIKE '%completed%'
    LOOP
        EXECUTE format('ALTER TABLE daily_records DROP CONSTRAINT %I', constraint_name);
    END LOOP;
END $$;
ALTER TABLE daily_records
    ADD CONSTRAINT daily_records_completed_requires_analysis
    CHECK (status <> 'completed' OR selection_state = 'held' OR
           (model_version_id IS NOT NULL AND result_file_id IS NOT NULL));

COMMENT ON TABLE vision_location_mappings IS
    'Server-approved location/view/ROI/target mapping. No store mapping is seeded by migration.';
COMMENT ON TABLE vision_photo_candidates IS
    'Idempotent per-photo daily inference queue and immutable selection/archive provenance.';
COMMENT ON COLUMN daily_records.selection_state IS
    'legacy rows preserve their prior workflow; new rows collect until one candidate is finalized or held.';
