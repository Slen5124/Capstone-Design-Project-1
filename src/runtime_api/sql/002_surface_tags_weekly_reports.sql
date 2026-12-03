-- PostgreSQL 16. Additive migration after 001_initial.sql.
-- Apply once with psql -1 -v ON_ERROR_STOP=1. No vision records are inserted.

ALTER TABLE schedule_tasks
    ADD COLUMN surface_type TEXT
    CONSTRAINT schedule_tasks_surface_type_check
    CHECK (surface_type IN ('floor', 'ceiling', 'wall'));

CREATE INDEX schedule_tasks_surface_idx
    ON schedule_tasks(schedule_id, surface_type, display_order);

CREATE TABLE weekly_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL REFERENCES sites(id),
    schedule_id UUID,
    week TEXT NOT NULL CHECK (week ~ '^w[1-9][0-9]*$'),
    period_start DATE,
    period_finish DATE,
    report_file_id UUID NOT NULL UNIQUE REFERENCES files(id),
    metadata_file_id UUID NOT NULL UNIQUE REFERENCES files(id),
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (site_id, week),
    FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id),
    CHECK (period_start IS NULL OR period_finish IS NULL OR period_finish >= period_start),
    CHECK (report_file_id <> metadata_file_id)
);

CREATE INDEX weekly_reports_site_period_idx
    ON weekly_reports(site_id, period_start, period_finish);

COMMENT ON COLUMN schedule_tasks.surface_type IS
    'Related surface only: floor/ceiling/wall or SQL NULL. Not activity completion or progress.';
COMMENT ON COLUMN weekly_reports.week IS
    'Original report week w1/w2/...; not an ISO calendar week.';
