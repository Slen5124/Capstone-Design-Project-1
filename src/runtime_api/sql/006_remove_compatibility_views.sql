-- PostgreSQL 16. Run once with psql -1 -v ON_ERROR_STOP=1 after a full backup.
-- Deploy the canonical-table backend in the same maintenance window.
SET LOCAL lock_timeout = '15s';
CREATE TEMP TABLE db06_preservation(name text PRIMARY KEY,digest text) ON COMMIT DROP;
DO $$
DECLARE relation text; contents text;
BEGIN
    IF (SELECT count(*) FROM pg_tables WHERE schemaname='public')<>20 THEN
        RAISE EXCEPTION 'Expected the canonical 20-table schema';
    END IF;
    FOR relation IN SELECT tablename FROM pg_tables WHERE schemaname='public' LOOP
        EXECUTE format('LOCK TABLE public.%I IN SHARE MODE',relation);
        EXECUTE format('SELECT md5(coalesce(string_agg(to_jsonb(r)::text,E''\n'' ORDER BY to_jsonb(r)::text),'''')) FROM public.%I r',relation) INTO contents;
        INSERT INTO db06_preservation VALUES(relation,contents);
    END LOOP;
END $$;
-- RESTRICT is intentional. Unknown dependent objects must abort the migration.
DROP VIEW public.workflow_projects, public.workflow_cycles, public.workflow_vision_batches,
    public.workflow_manager_evidence, public.workflow_report_snapshots, public.workflow_vision_deliveries,
    public.workflow_extension_context, public.legacy_change_requests, public.legacy_site_memberships,
    public.site_organizations, public.change_request_decisions, public.task_review_queue;
DROP FUNCTION public.alo_workflow_view_write();
DROP FUNCTION public.alo_legacy_decision_write();
COMMENT ON COLUMN public.task_events.details IS
    'Event-specific metadata and system execution state. Access uses canonical tables, without compatibility views.';
DO $$
DECLARE item record; contents text;
BEGIN
    IF (SELECT count(*) FROM pg_tables WHERE schemaname='public')<>20
        OR EXISTS(SELECT 1 FROM pg_views WHERE schemaname='public') THEN
        RAISE EXCEPTION 'Expected 20 storage tables and no public views';
    END IF;
    FOR item IN SELECT * FROM db06_preservation LOOP
        EXECUTE format('SELECT md5(coalesce(string_agg(to_jsonb(r)::text,E''\n'' ORDER BY to_jsonb(r)::text),'''')) FROM public.%I r',item.name) INTO contents;
        IF contents IS DISTINCT FROM item.digest THEN
            RAISE EXCEPTION 'Data changed while removing views in %',item.name;
        END IF;
    END LOOP;
END $$;
