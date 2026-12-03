-- PostgreSQL 16. Apply once AFTER 001 and 002, in one transaction.
-- Additive migration. Existing report metadata and foreign keys stay in place.

CREATE TABLE question_archives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL REFERENCES sites(id),
    title TEXT NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 200),
    asked_at TIMESTAMPTZ NOT NULL,
    archive_file_id UUID NOT NULL UNIQUE REFERENCES files(id),
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX question_archives_site_date_idx
    ON question_archives(site_id, asked_at DESC, id);

COMMENT ON TABLE question_archives IS
    'Site question/answer Markdown archives. Full content lives in files, not chat sessions.';
