"""PostgreSQL inverted index using the existing tokenizer and FTS5-style BM25.

No additional search server, model, extension, or original text storage is needed.
Candidate IDs are always rechecked against the authoritative private archives.
"""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Uuid, bindparam, select, text

from copilot_history import archive_rows, read, scope_id

VERSION = 'lexical-v1'


def key(term):
    # Fixed-size GIN keys also support pathological long tokens. These are still
    # private search data, not an anonymization mechanism.
    return hashlib.sha256(term.encode('utf-8')).hexdigest()


def limits(connection):
    connection.execute(text("SET LOCAL statement_timeout = '1500ms'"))
    connection.execute(text("SET LOCAL lock_timeout = '300ms'"))


def require_postgres(service):
    if service.engine.dialect.name != 'postgresql':
        raise ValueError('PostgreSQL lexical search requires PostgreSQL')


def put(connection, ctx, document, file_id, tokenize, partition):
    question = Counter(key(t) for t in tokenize(document['question']))
    answer = Counter(key(t) for t in tokenize(document['answer']))
    connection.execute(text('''INSERT INTO copilot_search.turn_lexical
        (scope, turn_id, file_id, week_start, user_id, organization_id, site_id,
         schedule_id, asked_at, index_version, question_tf, answer_tf, terms, doc_length)
        VALUES (:scope, CAST(:turn AS uuid), CAST(:file AS uuid), CAST(:week AS date),
          CAST(:user AS uuid), CAST(:org AS uuid), CAST(:site AS uuid), CAST(:schedule AS uuid),
          CAST(:asked AS timestamptz), :version, CAST(:question AS jsonb), CAST(:answer AS jsonb),
          CAST(:terms AS text[]), :length)
        ON CONFLICT (scope, turn_id, index_version) DO UPDATE SET
          file_id=EXCLUDED.file_id, week_start=EXCLUDED.week_start, asked_at=EXCLUDED.asked_at,
          question_tf=EXCLUDED.question_tf, answer_tf=EXCLUDED.answer_tf,
          terms=EXCLUDED.terms, doc_length=EXCLUDED.doc_length,
          indexed_at=CURRENT_TIMESTAMP'''), {
            'scope': partition(ctx), 'turn': document['request_id'], 'file': str(file_id),
            'week': document['week_start'], 'user': str(ctx['user_id']),
            'org': str(ctx['organization_id']), 'site': str(ctx['site']['id']),
            'schedule': str(ctx['schedule']['id']) if ctx.get('schedule', {}).get('id') else None,
            'asked': document['asked_at'], 'version': VERSION,
            'question': json.dumps(question), 'answer': json.dumps(answer),
            'terms': sorted(question.keys() | answer.keys()),
            # SQLite FTS5 counts the scope column in document length even though
            # its ranking weight is zero. Preserve the question:answer weight 2:1.
            'length': sum(question.values()) + sum(answer.values()) + 1})


def record(service, ctx, document, file_id, tokenize, partition):
    require_postgres(service)
    with service.engine.begin() as connection:
        limits(connection)
        put(connection, ctx, document, file_id, tokenize, partition)


def rebuild(service, tokenize, partition):
    """Repair missed/changed archives and prune only this rebuildable index."""
    require_postgres(service)
    membership, users = service.table('site_memberships'), service.table('users')
    with service.engine.connect() as source:
        existing = source.execute(text('SELECT scope, turn_id, file_id, week_start, user_id, '
            'organization_id, site_id, schedule_id FROM copilot_search.turn_lexical '
            'WHERE index_version=:version'), {'version': VERSION}).mappings().all()
        organizations = defaultdict(set)
        for site, user, organization in source.execute(select(membership.c.site_id,
                membership.c.user_id, membership.c.organization_id).join(users,
                users.c.id == membership.c.user_id).where(membership.c.is_active.is_(True),
                users.c.is_active.is_(True))):
            organizations[site, user].add(organization)
        rows = source.execute(archive_rows(service).where(
            service.table('files').c.status == 'ready')).mappings().all()
    cached = defaultdict(list)
    for entry in existing: cached[str(entry['turn_id'])].append(entry)
    retained, indexed, unchanged, skipped = set(), 0, 0, 0
    with service.engine.begin() as target:
        limits(target)
        for row in rows:
            turn = str(row['id'])
            valid = False
            for entry in cached[turn]:
                ctx = {'user_id': row['uploaded_by'], 'organization_id': entry['organization_id'],
                       'site': {'id': row['site_id']}, 'schedule': {'id': entry['schedule_id']}}
                if (entry['file_id'] == row['archive_file_id'] and
                        entry['user_id'] == row['uploaded_by'] and entry['site_id'] == row['site_id'] and
                        entry['organization_id'] in organizations[row['site_id'], row['uploaded_by']] and
                        entry['scope'] == partition(ctx) and
                        row['description'] == 'copilot:v1:' + scope_id(ctx, entry['week_start'])):
                    retained.add((entry['scope'], turn)); unchanged += 1; valid = True
            if valid: continue
            try:
                doc = read(service, row)
                if doc['status'] != 'complete' or doc['request_id'] != turn:
                    skipped += 1; continue
                week = date.fromisoformat(doc['week_start']) if doc['week_start'] else None
                schedule = UUID(doc['schedule_id']) if doc['schedule_id'] else None
                for organization in organizations[row['site_id'], row['uploaded_by']]:
                    ctx = {'user_id': row['uploaded_by'], 'organization_id': organization,
                           'site': {'id': row['site_id']}, 'schedule': {'id': schedule}}
                    if (row['description'] != 'copilot:v1:' + scope_id(ctx, week) or
                            doc['conversation_id'] != scope_id(ctx, week)):
                        continue
                    put(target, ctx, doc, row['archive_file_id'], tokenize, partition)
                    retained.add((partition(ctx), turn)); indexed += 1
                    break
                else: skipped += 1
            except (HTTPException, OSError, KeyError, ValueError, TypeError):
                skipped += 1
        removed = 0
        for entry in existing:
            if (entry['scope'], str(entry['turn_id'])) not in retained:
                target.execute(text('DELETE FROM copilot_search.turn_lexical '
                    'WHERE scope=:scope AND turn_id=CAST(:turn AS uuid) AND file_id=CAST(:file AS uuid) AND index_version=:version'),
                    {'scope': entry['scope'], 'turn': str(entry['turn_id']), 'file': str(entry['file_id']), 'version': VERSION})
                removed += 1
    return {'indexed': indexed, 'unchanged': unchanged, 'skipped': skipped, 'removed': removed}


def candidates(service, ctx, question, recent_ids, tokenize, partition):
    require_postgres(service)
    terms = [key(t) for t in list(dict.fromkeys(tokenize(question)))[:40]]
    if not terms: return []
    stmt = text('''WITH corpus AS (
          SELECT COUNT(*)::float8 AS n, AVG(doc_length)::float8 AS avg_length
          FROM copilot_search.turn_lexical WHERE index_version=:version
        ), wanted AS (SELECT unnest(CAST(:terms AS text[])) AS term), df AS (
          SELECT wanted.term, COUNT(*)::float8 AS freq
          FROM wanted JOIN copilot_search.turn_lexical all_docs
            ON all_docs.terms @> ARRAY[wanted.term]
          WHERE all_docs.index_version=:version GROUP BY wanted.term
        ), matches AS (
          SELECT * FROM copilot_search.turn_lexical WHERE scope=:scope AND index_version=:version
            AND user_id=CAST(:user AS uuid) AND organization_id=CAST(:org AS uuid)
            AND site_id=CAST(:site AS uuid)
            AND schedule_id IS NOT DISTINCT FROM CAST(:schedule AS uuid)
            AND terms && CAST(:terms AS text[]) AND turn_id NOT IN :recent
        ) SELECT m.turn_id, m.file_id, m.week_start,
          SUM(GREATEST(0.000001, LN((corpus.n-df.freq+0.5)/(df.freq+0.5))) *
            (tf.value * 2.2)/(tf.value + 1.2*(0.25+0.75*m.doc_length/corpus.avg_length))) AS rank
          FROM matches m CROSS JOIN corpus JOIN df ON m.terms @> ARRAY[df.term]
          CROSS JOIN LATERAL (SELECT
            COALESCE((m.question_tf->>df.term)::float8,0)*2 +
            COALESCE((m.answer_tf->>df.term)::float8,0) AS value) tf
          GROUP BY m.turn_id,m.file_id,m.week_start,m.asked_at
          ORDER BY rank DESC,m.asked_at DESC,m.turn_id DESC LIMIT 12
        ''').bindparams(bindparam('recent', expanding=True, type_=Uuid()))
    with service.engine.begin() as connection:
        limits(connection)
        rows = connection.execute(stmt, {'terms': terms, 'scope': partition(ctx), 'version': VERSION,
            'recent': [UUID(str(v)) for v in recent_ids], 'user': str(ctx['user_id']),
            'org': str(ctx['organization_id']), 'site': str(ctx['site']['id']),
            'schedule': str(ctx['schedule']['id']) if ctx.get('schedule', {}).get('id') else None}).all()
    return [(str(r[0]), str(r[1]), str(r[2]) if r[2] else '') for r in rows]
