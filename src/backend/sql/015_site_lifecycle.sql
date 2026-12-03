-- Additive migration. Existing sites remain active and all business rows stay intact.
ALTER TABLE sites ADD COLUMN lifecycle_status text NOT NULL DEFAULT 'active'
    CHECK (lifecycle_status IN ('active','closed')),
    ADD COLUMN lifecycle_revision integer NOT NULL DEFAULT 0 CHECK (lifecycle_revision >= 0);
CREATE TABLE site_lifecycle_requests (
    id uuid PRIMARY KEY,
    site_id uuid NOT NULL REFERENCES sites(id),
    kind text NOT NULL CHECK (kind IN ('close','restore')),
    status text NOT NULL,
    requester_id uuid NOT NULL REFERENCES users(id),
    organization_id uuid NOT NULL REFERENCES organizations(id),
    reason text NOT NULL DEFAULT '' CHECK (length(reason) <= 2000),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    lifecycle_revision integer NOT NULL CHECK (lifecycle_revision > 0),
    created_at timestamptz NOT NULL,
    decided_by uuid REFERENCES users(id),
    decided_at timestamptz,
    decision_body text NOT NULL DEFAULT '' CHECK (length(decision_body) <= 2000),
    decision_digest text CHECK (decision_digest ~ '^[0-9a-f]{64}$'),
    CHECK ((kind='close' AND status='applied') OR (kind='restore' AND status IN ('pending','approved','rejected'))),
    CHECK ((status='pending') = (decided_by IS NULL AND decided_at IS NULL AND decision_digest IS NULL)),
    CHECK (status='pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL AND decision_digest IS NOT NULL)),
    UNIQUE (site_id,id)
);
CREATE UNIQUE INDEX site_lifecycle_one_pending_restore ON site_lifecycle_requests(site_id)
    WHERE kind='restore' AND status='pending';
CREATE INDEX site_lifecycle_history ON site_lifecycle_requests(site_id,created_at DESC);
GRANT SELECT,INSERT,UPDATE ON site_lifecycle_requests TO alo_app;
