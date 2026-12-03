-- PostgreSQL 16. Apply after 003 as the database application owner, in one transaction.
-- Existing rows and report file links remain valid.
ALTER TABLE sites ADD COLUMN latitude numeric(8,5), ADD COLUMN longitude numeric(8,5),
    ADD CHECK ((latitude IS NULL AND longitude IS NULL) OR
        (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180));
ALTER TABLE files ADD COLUMN site_id uuid REFERENCES sites(id),
    ADD UNIQUE (site_id, id);
ALTER TABLE schedule_tasks ADD COLUMN category_tags text[] NOT NULL DEFAULT '{}',
    ADD COLUMN evidence_route text CHECK (evidence_route IN ('ai', 'field', 'manual_check')),
    ADD CHECK (category_tags <@ ARRAY['wall','floor','ceiling','fixture','mep','admin','other']::text[]
        AND array_position(category_tags, NULL) IS NULL);

CREATE TABLE organizations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200)
);
CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_subject text NOT NULL UNIQUE CHECK (btrim(auth_subject) <> ''),
    display_name text NOT NULL CHECK (btrim(display_name) <> '')
);
CREATE TABLE site_organizations (
    site_id uuid NOT NULL REFERENCES sites(id),
    organization_id uuid NOT NULL REFERENCES organizations(id),
    PRIMARY KEY (site_id,organization_id)
);
CREATE TABLE site_memberships (
    site_id uuid NOT NULL REFERENCES sites(id),
    user_id uuid NOT NULL REFERENCES users(id),
    organization_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('hq','field','viewer')),
    active boolean NOT NULL DEFAULT true,
    PRIMARY KEY (site_id,user_id),
    UNIQUE (site_id,user_id,organization_id),
    FOREIGN KEY (site_id,organization_id) REFERENCES site_organizations(site_id,organization_id)
);

CREATE TABLE site_cameras (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    location_id uuid NOT NULL,
    provider text NOT NULL CHECK (btrim(provider) <> ''),
    external_id text NOT NULL CHECK (btrim(external_id) <> ''),
    active boolean NOT NULL DEFAULT true,
    FOREIGN KEY (site_id,location_id) REFERENCES locations(site_id,id),
    UNIQUE (site_id,id),
    UNIQUE (site_id,provider,external_id)
);
CREATE TABLE camera_capture_candidates (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    camera_id uuid NOT NULL,
    captured_at timestamptz NOT NULL,
    local_date date NOT NULL,
    source_ref text NOT NULL CHECK (btrim(source_ref) <> ''),
    selected boolean NOT NULL DEFAULT false,
    file_id uuid,
    CHECK (NOT selected OR file_id IS NOT NULL),
    FOREIGN KEY (site_id,camera_id) REFERENCES site_cameras(site_id,id),
    FOREIGN KEY (site_id,file_id) REFERENCES files(site_id,id),
    UNIQUE (camera_id,captured_at,source_ref)
);
CREATE UNIQUE INDEX camera_capture_one_selected
    ON camera_capture_candidates (camera_id,local_date) WHERE selected;

CREATE TABLE schedule_imports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    source_file_id uuid NOT NULL,
    schedule_id uuid,
    extractor_version text NOT NULL,
    status text NOT NULL CHECK (status IN ('pending','draft','approved','failed')),
    draft jsonb CHECK (jsonb_typeof(draft) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (site_id,source_file_id) REFERENCES files(site_id,id),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    CHECK (status <> 'approved' OR schedule_id IS NOT NULL)
);
CREATE TABLE schedule_task_dependencies (
    schedule_id uuid NOT NULL,
    predecessor_id uuid NOT NULL,
    successor_id uuid NOT NULL,
    PRIMARY KEY (schedule_id,predecessor_id,successor_id),
    CHECK (predecessor_id <> successor_id),
    FOREIGN KEY (schedule_id,predecessor_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (schedule_id,successor_id) REFERENCES schedule_tasks(schedule_id,id)
);
-- Existing legacy links are left intact. Confirmed single links can be copied after review.

CREATE TABLE task_submissions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    task_id uuid NOT NULL,
    submitted_by uuid NOT NULL,
    attempt integer NOT NULL CHECK (attempt > 0),
    completion_requested boolean NOT NULL DEFAULT false,
    notes text NOT NULL DEFAULT '',
    submitted_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (site_id,submitted_by) REFERENCES site_memberships(site_id,user_id),
    UNIQUE (site_id,id), UNIQUE (site_id,schedule_id,id), UNIQUE (site_id,schedule_id,task_id,id), UNIQUE (task_id,attempt)
);
CREATE TABLE submission_files (
    site_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    file_id uuid NOT NULL,
    PRIMARY KEY (submission_id,file_id),
    FOREIGN KEY (site_id,submission_id) REFERENCES task_submissions(site_id,id),
    FOREIGN KEY (site_id,file_id) REFERENCES files(site_id,id)
);

CREATE TABLE vision_imports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL REFERENCES sites(id),
    source_file_id uuid NOT NULL,
    model_version_id uuid REFERENCES model_versions(id),
    schema_version text NOT NULL,
    ingested_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (site_id,source_file_id) REFERENCES files(site_id,id),
    UNIQUE (site_id,id), UNIQUE (site_id,source_file_id)
);
CREATE TABLE vision_observations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    import_id uuid NOT NULL,
    location_id uuid NOT NULL,
    observed_on date NOT NULL,
    target_key text NOT NULL CHECK (btrim(target_key) <> ''),
    series_key text NOT NULL CHECK (btrim(series_key) <> ''),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    observation_status text NOT NULL CHECK (observation_status IN ('observed','unobserved','held')),
    installed_ratio numeric CHECK (installed_ratio BETWEEN 0 AND 1),
    reason text,
    payload jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(payload) = 'object'),
    FOREIGN KEY (site_id,import_id) REFERENCES vision_imports(site_id,id),
    FOREIGN KEY (site_id,location_id) REFERENCES locations(site_id,id),
    UNIQUE (site_id,id), UNIQUE (site_id,location_id,observed_on,target_key,series_key,revision),
    CHECK ((observation_status = 'observed') = (installed_ratio IS NOT NULL))
);
CREATE TABLE vision_evidence (
    site_id uuid NOT NULL,
    observation_id uuid NOT NULL,
    file_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('original','overlay')),
    PRIMARY KEY (observation_id,file_id,role),
    FOREIGN KEY (site_id,observation_id) REFERENCES vision_observations(site_id,id),
    FOREIGN KEY (site_id,file_id) REFERENCES files(site_id,id)
);
CREATE TABLE task_vision_mappings (
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    task_id uuid NOT NULL,
    observation_id uuid NOT NULL,
    confirmed_by uuid NOT NULL,
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (site_id,schedule_id,task_id,observation_id),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (site_id,observation_id) REFERENCES vision_observations(site_id,id),
    FOREIGN KEY (site_id,confirmed_by) REFERENCES site_memberships(site_id,user_id)
);

CREATE TABLE task_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    task_id uuid NOT NULL,
    submission_id uuid UNIQUE,
    observation_id uuid,
    reviewed_by uuid,
    outcome text CHECK (outcome IN ('accepted','rejected','completed')),
    decision_reason text,
    reviewed_at timestamptz,
    actual_finish date,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (num_nonnulls(submission_id,observation_id) = 1),
    CHECK ((outcome IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL) OR
           (outcome IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    CHECK (outcome IS DISTINCT FROM 'rejected' OR nullif(btrim(decision_reason),'') IS NOT NULL),
    CHECK ((outcome IS NOT DISTINCT FROM 'completed') = (actual_finish IS NOT NULL)),
    CHECK (outcome IS DISTINCT FROM 'completed' OR submission_id IS NOT NULL),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (site_id,schedule_id,task_id,submission_id) REFERENCES task_submissions(site_id,schedule_id,task_id,id),
    FOREIGN KEY (site_id,schedule_id,task_id,observation_id) REFERENCES task_vision_mappings(site_id,schedule_id,task_id,observation_id),
    FOREIGN KEY (site_id,reviewed_by) REFERENCES site_memberships(site_id,user_id),
    UNIQUE (site_id,id), UNIQUE (task_id,observation_id)
);
CREATE INDEX task_reviews_site_queue_idx ON task_reviews (site_id,schedule_id,created_at) WHERE outcome IS NULL;

CREATE TABLE change_requests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    task_id uuid NOT NULL,
    sender_id uuid NOT NULL,
    sender_org_id uuid NOT NULL,
    recipient_org_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('schedule','extension','work')),
    summary text NOT NULL CHECK (btrim(summary) <> ''),
    reason text,
    proposed_start date,
    proposed_finish date,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (sender_org_id <> recipient_org_id),
    CHECK ((kind = 'work' AND proposed_start IS NULL AND proposed_finish IS NULL) OR
           (kind IN ('schedule','extension') AND (proposed_start IS NOT NULL OR proposed_finish IS NOT NULL))),
    CHECK (kind <> 'extension' OR proposed_finish IS NOT NULL),
    CHECK (proposed_start IS NULL OR proposed_finish IS NULL OR proposed_start <= proposed_finish),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (site_id,sender_id,sender_org_id) REFERENCES site_memberships(site_id,user_id,organization_id),
    FOREIGN KEY (site_id,recipient_org_id) REFERENCES site_organizations(site_id,organization_id),
    UNIQUE (site_id,id), UNIQUE (site_id,schedule_id,id), UNIQUE (site_id,id,recipient_org_id)
);
CREATE INDEX change_requests_site_task_idx ON change_requests (site_id,schedule_id,task_id,created_at DESC);
CREATE TABLE change_request_messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    request_id uuid NOT NULL,
    sender_id uuid NOT NULL,
    body text NOT NULL DEFAULT '',
    sent_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (site_id,request_id) REFERENCES change_requests(site_id,id),
    FOREIGN KEY (site_id,sender_id) REFERENCES site_memberships(site_id,user_id),
    UNIQUE (site_id,id)
);
CREATE INDEX change_request_messages_thread_idx ON change_request_messages (request_id,sent_at,id);
CREATE TABLE change_request_message_files (
    site_id uuid NOT NULL,
    message_id uuid NOT NULL,
    file_id uuid NOT NULL,
    PRIMARY KEY (message_id,file_id),
    FOREIGN KEY (site_id,message_id) REFERENCES change_request_messages(site_id,id),
    FOREIGN KEY (site_id,file_id) REFERENCES files(site_id,id)
);
CREATE TABLE change_request_decisions (
    request_id uuid PRIMARY KEY,
    site_id uuid NOT NULL,
    decided_by uuid NOT NULL,
    recipient_org_id uuid NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('accepted','rejected')),
    reason text,
    decided_at timestamptz NOT NULL DEFAULT now(),
    applied_at timestamptz,
    applied_by uuid,
    CHECK (outcome <> 'rejected' OR nullif(btrim(reason),'') IS NOT NULL),
    CHECK ((applied_at IS NULL) = (applied_by IS NULL)),
    CHECK (applied_at IS NULL OR (outcome = 'accepted' AND applied_at >= decided_at)),
    FOREIGN KEY (site_id,request_id,recipient_org_id) REFERENCES change_requests(site_id,id,recipient_org_id),
    FOREIGN KEY (site_id,decided_by,recipient_org_id) REFERENCES site_memberships(site_id,user_id,organization_id),
    FOREIGN KEY (site_id,applied_by) REFERENCES site_memberships(site_id,user_id)
);
CREATE TABLE task_execution (
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    task_id uuid PRIMARY KEY,
    actual_start date,
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id)
);
CREATE TABLE notifications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    recipient_id uuid NOT NULL,
    review_id uuid,
    request_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at timestamptz,
    CHECK (num_nonnulls(review_id,request_id) = 1),
    FOREIGN KEY (site_id,recipient_id) REFERENCES site_memberships(site_id,user_id),
    FOREIGN KEY (site_id,review_id) REFERENCES task_reviews(site_id,id),
    FOREIGN KEY (site_id,request_id) REFERENCES change_requests(site_id,id)
);
CREATE INDEX notifications_unread_idx ON notifications (site_id,recipient_id,created_at DESC) WHERE read_at IS NULL;

-- Versioned canonical keys. Validate decoded strings before rendering Word.
CREATE FUNCTION alo_report_sections_valid(doc jsonb) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE STRICT SET search_path = pg_catalog AS $$
DECLARE
    names text[] := ARRAY['weekly_summary','baseline_comparison','weekend_comparison',
        'limitations','change_summary','next_week_plan','sources_and_checks'];
    section text;
    sentence jsonb;
BEGIN
    IF jsonb_typeof(doc) <> 'object' THEN RETURN false; END IF;
    IF (SELECT count(*) FROM jsonb_object_keys(doc)) <> cardinality(names) THEN RETURN false; END IF;
    FOREACH section IN ARRAY names LOOP
        IF jsonb_typeof(doc->section) IS DISTINCT FROM 'array' THEN RETURN false; END IF;
        IF jsonb_array_length(doc->section) = 0 THEN RETURN false; END IF;
        FOR sentence IN SELECT value FROM jsonb_array_elements(doc->section) LOOP
            IF jsonb_typeof(sentence) <> 'string' OR char_length(btrim(sentence #>> '{}')) NOT BETWEEN 10 AND 240
            THEN RETURN false; END IF;
        END LOOP;
    END LOOP;
    RETURN true;
END;
$$;

CREATE TABLE agent_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    period_start date NOT NULL,
    period_finish date NOT NULL,
    timezone text NOT NULL CHECK (btrim(timezone) <> ''),
    baseline_date date NOT NULL,
    comparison_date date NOT NULL,
    comparison_basis text NOT NULL CHECK (comparison_basis IN ('calendar_weekend','last_valid_observation')),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    model_name text NOT NULL,
    prompt_version text NOT NULL,
    contract_version text NOT NULL,
    input_snapshot jsonb NOT NULL CHECK (jsonb_typeof(input_snapshot) = 'object'),
    sections jsonb CHECK (alo_report_sections_valid(sections)),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','failed','validated','approved')),
    validation_error text,
    artifact_file_id uuid,
    approved_by uuid,
    approved_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (period_start <= period_finish AND comparison_date BETWEEN period_start AND period_finish
           AND baseline_date <= comparison_date),
    CHECK ((status IN ('validated','approved')) = (sections IS NOT NULL)),
    CHECK ((status = 'approved') = (approved_by IS NOT NULL AND approved_at IS NOT NULL)),
    CHECK ((approved_by IS NULL) = (approved_at IS NULL)),
    FOREIGN KEY (site_id,schedule_id) REFERENCES schedules(site_id,id),
    FOREIGN KEY (site_id,artifact_file_id) REFERENCES files(site_id,id),
    FOREIGN KEY (site_id,approved_by) REFERENCES site_memberships(site_id,user_id),
    UNIQUE (site_id,id), UNIQUE (site_id,schedule_id,id), UNIQUE (site_id,schedule_id,period_start,period_finish,revision)
);
CREATE TABLE agent_report_sources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    report_id uuid NOT NULL,
    fact_key text NOT NULL CHECK (btrim(fact_key) <> ''),
    task_id uuid,
    observation_id uuid,
    submission_id uuid,
    request_id uuid,
    file_id uuid,
    CHECK (num_nonnulls(task_id,observation_id,submission_id,request_id,file_id) = 1),
    FOREIGN KEY (site_id,schedule_id,report_id) REFERENCES agent_reports(site_id,schedule_id,id),
    FOREIGN KEY (schedule_id,task_id) REFERENCES schedule_tasks(schedule_id,id),
    FOREIGN KEY (site_id,observation_id) REFERENCES vision_observations(site_id,id),
    FOREIGN KEY (site_id,schedule_id,submission_id) REFERENCES task_submissions(site_id,schedule_id,id),
    FOREIGN KEY (site_id,schedule_id,request_id) REFERENCES change_requests(site_id,schedule_id,id),
    FOREIGN KEY (site_id,file_id) REFERENCES files(site_id,id),
    UNIQUE (report_id,fact_key)
);

CREATE VIEW task_review_queue AS
SELECT r.site_id,r.schedule_id,r.task_id,r.id AS item_id,
       CASE WHEN r.observation_id IS NOT NULL THEN 'ai' ELSE 'field' END AS evidence_source,
       CASE WHEN r.outcome IS NOT NULL THEN r.outcome
            WHEN r.observation_id IS NOT NULL THEN 'observation_pending'
            WHEN s.completion_requested THEN 'completion_requested'
            ELSE 'evidence_pending' END AS status,
       r.created_at
FROM task_reviews r LEFT JOIN task_submissions s ON s.id=r.submission_id
UNION ALL
SELECT c.site_id,c.schedule_id,c.task_id,c.id,NULL::text,'extension_requested',c.created_at
FROM change_requests c LEFT JOIN change_request_decisions d ON d.request_id=c.id
WHERE c.kind='extension' AND d.request_id IS NULL;
