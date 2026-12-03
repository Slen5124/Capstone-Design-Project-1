-- Separate the user's operating policy from independent accuracy validation.
-- Existing legacy approval constraints and data remain intact.
SET LOCAL lock_timeout = '15s';
SET LOCAL statement_timeout = '120s';

ALTER TABLE vision_location_mappings
    ADD COLUMN approval_mode TEXT NOT NULL DEFAULT 'manual_validation'
        CHECK (approval_mode IN ('manual_validation', 'quality_auto')),
    ADD COLUMN policy_authorization JSONB,
    ADD CONSTRAINT vision_quality_auto_policy_check CHECK (COALESCE((
        (approval_mode = 'manual_validation' AND policy_authorization IS NULL)
        OR
        (approval_mode = 'quality_auto' AND status = 'approved'
         AND NOT auto_finalize_enabled
         AND policy_authorization IS NOT NULL
         AND jsonb_typeof(policy_authorization) = 'object'
         AND policy_authorization ?& ARRAY['policy_id','source','authorized_at',
                                          'authorization_sha256','config_digest']
         AND policy_authorization->>'policy_id' = 'quality-auto-v1'
         AND policy_authorization->>'source' = 'conversation_user'
         AND policy_authorization->>'authorization_sha256' ~ '^[0-9a-f]{64}$'
         AND policy_authorization->>'config_digest' ~ '^[0-9a-f]{64}$'
         AND jsonb_typeof(policy_authorization->'authorized_at') = 'string')
    ), FALSE));

COMMENT ON COLUMN vision_location_mappings.policy_authorization IS
    'User-authorized automatic operating policy, bound to exact config. Not field accuracy validation.';

-- Automated authorization has no human reviewer FK. Retain the legacy human
-- approval requirement only for manual_validation mappings.
ALTER TABLE vision_location_mappings
    DROP CONSTRAINT vision_location_mappings_check,
    ADD CONSTRAINT vision_location_mapping_approval_provenance CHECK (
        status <> 'approved' OR
        (approved_at IS NOT NULL AND
         ((approval_mode = 'manual_validation' AND approved_by IS NOT NULL) OR
          (approval_mode = 'quality_auto' AND policy_authorization IS NOT NULL)))
    );
