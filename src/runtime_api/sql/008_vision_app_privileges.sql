-- Least-privilege access for the live Project API role after migration 007.
-- Apply in the same reviewed release transaction as the API deployment.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'alo_app') THEN
        RAISE EXCEPTION 'Required Project API database role alo_app does not exist';
    END IF;
END $$;

GRANT SELECT ON vision_location_mappings TO alo_app;
GRANT SELECT, INSERT, UPDATE ON vision_photo_candidates TO alo_app;
