-- Keep requested access separate from the permissions assigned on approval.
BEGIN;
SET LOCAL lock_timeout = '5s';
ALTER TABLE portal_accounts ADD COLUMN requested_role varchar(8)
    CHECK (requested_role IN ('field','hq'));
COMMIT;
