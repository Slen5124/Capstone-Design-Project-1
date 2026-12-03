-- Run on the restored test database only. All fixtures are rolled back.
BEGIN;
SET LOCAL ROLE alo_app;
DO $$
DECLARE
    s uuid; sched uuid; task uuid; other_site uuid; org_hq uuid; org_field uuid;
    hq uuid; field_user uuid; f uuid; foreign_file uuid; sub uuid; review uuid; req uuid;
    doc jsonb;
BEGIN
    SELECT sc.site_id, sc.id, st.id INTO STRICT s,sched,task
    FROM schedules sc JOIN schedule_tasks st ON st.schedule_id=sc.id ORDER BY st.display_order LIMIT 1;
    INSERT INTO sites(code,name,timezone) VALUES ('audit-fixture','Audit fixture','UTC') RETURNING id INTO other_site;
    INSERT INTO organizations(name) VALUES ('HQ fixture') RETURNING id INTO org_hq;
    INSERT INTO organizations(name) VALUES ('Field fixture') RETURNING id INTO org_field;
    INSERT INTO users(auth_subject,display_name) VALUES ('audit-hq','HQ') RETURNING id INTO hq;
    INSERT INTO users(auth_subject,display_name) VALUES ('audit-field','Field') RETURNING id INTO field_user;
    INSERT INTO site_organizations VALUES (s,org_hq),(s,org_field);
    INSERT INTO site_memberships(site_id,user_id,organization_id,role) VALUES (s,hq,org_hq,'hq'),(s,field_user,org_field,'field');
    INSERT INTO files(site_id,relative_path,kind) VALUES (s,'audit-fixture/this.txt','file') RETURNING id INTO f;
    INSERT INTO files(site_id,relative_path,kind) VALUES (other_site,'audit-fixture/other.txt','file') RETURNING id INTO foreign_file;
    INSERT INTO task_submissions(site_id,schedule_id,task_id,submitted_by,attempt,completion_requested)
        VALUES(s,sched,task,field_user,1,true) RETURNING id INTO sub;
    INSERT INTO submission_files VALUES(s,sub,f);
    BEGIN
        INSERT INTO submission_files VALUES(s,sub,foreign_file);
        RAISE EXCEPTION 'Cross-site file accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    INSERT INTO task_reviews(site_id,schedule_id,task_id,submission_id)
        VALUES(s,sched,task,sub) RETURNING id INTO review;
    INSERT INTO change_requests(site_id,schedule_id,task_id,sender_id,sender_org_id,recipient_org_id,kind,summary,proposed_finish)
        VALUES(s,sched,task,field_user,org_field,org_hq,'extension','audit extension','2025-03-01') RETURNING id INTO req;
    IF NOT EXISTS (SELECT 1 FROM task_review_queue WHERE item_id=review AND status='completion_requested' AND evidence_source='field')
       OR NOT EXISTS (SELECT 1 FROM task_review_queue WHERE item_id=req AND status='extension_requested' AND evidence_source IS NULL)
    THEN RAISE EXCEPTION 'Review states overlap or disappear'; END IF;
    BEGIN
        INSERT INTO change_request_decisions(request_id,site_id,decided_by,recipient_org_id,outcome)
            VALUES(req,s,field_user,org_hq,'accepted');
        RAISE EXCEPTION 'Sender organization could decide';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    INSERT INTO change_request_decisions(request_id,site_id,decided_by,recipient_org_id,outcome)
        VALUES(req,s,hq,org_hq,'accepted');
    IF EXISTS (SELECT 1 FROM task_review_queue WHERE item_id=req)
    THEN RAISE EXCEPTION 'Resolved extension remains pending'; END IF;
    SELECT jsonb_object_agg(key,jsonb_build_array('Unobserved.')) INTO doc
    FROM unnest(ARRAY['weekly_summary','baseline_comparison','weekend_comparison','limitations','change_summary','next_week_plan','sources_and_checks']) key;
    IF NOT alo_report_sections_valid(doc)
       OR alo_report_sections_valid(doc - 'limitations')
       OR alo_report_sections_valid(jsonb_set(doc,'{limitations}','["Too short"]'))
    THEN RAISE EXCEPTION 'Report contract failed'; END IF;
    INSERT INTO agent_reports(site_id,schedule_id,period_start,period_finish,timezone,baseline_date,comparison_date,
        comparison_basis,model_name,prompt_version,contract_version,input_snapshot,sections,status)
        VALUES(s,sched,'2025-02-17','2025-02-23','America/Los_Angeles','2025-02-17','2025-02-23',
        'calendar_weekend','Qwen','weekly-v1','v1','{}',doc,'validated');
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='weekly_reports'
       AND column_name='metadata_file_id' AND is_nullable='NO')
    THEN RAISE EXCEPTION 'Legacy report contract changed'; END IF;
END $$;
ROLLBACK;
