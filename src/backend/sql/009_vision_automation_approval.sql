-- Accuracy approval is separate from approving a location/ROI mapping.
-- Defaults fail closed: no mapping can create official task observations until
-- an authorized reviewer records a validation report and approves its exact digest.
SET LOCAL lock_timeout = '15s';
SET LOCAL statement_timeout = '120s';

ALTER TABLE vision_location_mappings
    ADD COLUMN auto_finalize_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN auto_finalize_config_digest TEXT,
    ADD COLUMN auto_finalize_validation_sha256 TEXT,
    ADD COLUMN auto_finalize_approved_by UUID REFERENCES users(id),
    ADD COLUMN auto_finalize_approved_at TIMESTAMPTZ,
    ADD CONSTRAINT vision_mapping_auto_finalize_evidence_check
        CHECK (
            (NOT auto_finalize_enabled AND auto_finalize_config_digest IS NULL
             AND auto_finalize_validation_sha256 IS NULL
             AND auto_finalize_approved_by IS NULL AND auto_finalize_approved_at IS NULL)
            OR
            (auto_finalize_enabled AND status = 'approved'
             AND auto_finalize_config_digest IS NOT NULL
             AND auto_finalize_config_digest ~ '^[0-9a-f]{64}$'
             AND auto_finalize_validation_sha256 IS NOT NULL
             AND auto_finalize_validation_sha256 ~ '^[0-9a-f]{64}$'
             AND auto_finalize_approved_by IS NOT NULL
             AND auto_finalize_approved_at IS NOT NULL)
        );

COMMENT ON COLUMN vision_location_mappings.auto_finalize_enabled IS
    'Only true after independent, site-specific accuracy validation. False by default.';
COMMENT ON COLUMN vision_location_mappings.auto_finalize_config_digest IS
    'SHA-256 of the exact mapping/model/ROI/policy/target configuration approved by the reviewer.';
COMMENT ON COLUMN vision_location_mappings.auto_finalize_validation_sha256 IS
    'SHA-256 of the private, site-specific validation evidence used for approval.';
