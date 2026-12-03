-- Incremental approval-based signup. Run once as the database administrator.
BEGIN;
CREATE TABLE portal_accounts (
 id uuid PRIMARY KEY,
 username varchar(48) NOT NULL UNIQUE,
 password_salt varchar(32) NOT NULL,
 password_hash varchar(64) NOT NULL,
 display_name varchar(100) NOT NULL,
 email varchar(254) NOT NULL,
 company varchar(200) NOT NULL,
 requested_site varchar(200) NOT NULL,
 status varchar(16) NOT NULL CHECK (status IN ('pending','approved','rejected')),
 role varchar(8) CHECK (role IN ('field','hq')),
 can_approve boolean NOT NULL DEFAULT false,
 user_id uuid UNIQUE REFERENCES users(id),
 organization_id uuid REFERENCES organizations(id),
 site_id uuid REFERENCES sites(id),
 created_at timestamptz NOT NULL,
 decided_at timestamptz,
 decided_by uuid REFERENCES users(id),
 decision_reason text NOT NULL DEFAULT '',
 version integer NOT NULL DEFAULT 0,
 CHECK (status <> 'approved' OR (user_id IS NOT NULL AND organization_id IS NOT NULL AND site_id IS NOT NULL AND role IS NOT NULL))
);
CREATE TABLE portal_access_tokens (
 token_sha256 varchar(64) PRIMARY KEY,
 account_id uuid NOT NULL REFERENCES portal_accounts(id) ON DELETE CASCADE,
 created_at timestamptz NOT NULL,
 expires_at timestamptz NOT NULL
);
CREATE INDEX portal_accounts_status_created ON portal_accounts(status,created_at);
CREATE INDEX portal_access_tokens_expires ON portal_access_tokens(expires_at);
REVOKE ALL ON portal_accounts, portal_access_tokens FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON portal_accounts, portal_access_tokens TO alo_app;
COMMIT;
