"""Explicit, bounded backfill of chat vectors; never changes original archives."""
import argparse
import json
import logging
import os
import time
from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Column, MetaData, String, Table, Uuid, create_engine, exists, select, text
from sqlalchemy.exc import SQLAlchemyError

from copilot_history import archive_rows, read, scope_id
from copilot_search import partition
import copilot_vector as vectors

LOGGER = logging.getLogger(__name__)


def run_once(service, limit=100):
    """Index up to limit eligible turns; retry missed writes on the next worker run."""
    settings = vectors.config()
    if settings is None:
        return {'enabled': False, 'indexed': 0, 'skipped': 0}
    if not 1 <= limit <= 1000:
        raise ValueError('Batch size must be between 1 and 1000')
    with vectors.scoped_connection(service) as c:
        vectors.db_limits(c)
        # Probe before loading original data; migration is never applied implicitly.
        c.execute(text('SELECT 1 FROM copilot_search.turn_embeddings LIMIT 0'))
    archive, files = service.table('question_archives'), service.table('files')
    membership, users = service.table('site_memberships'), service.table('users')
    index = Table('turn_embeddings', MetaData(), Column('turn_id', Uuid), Column('file_id', Uuid),
                  Column('embedding_version', String), schema='copilot_search')
    indexed = exists(select(index.c.turn_id).where(index.c.turn_id == archive.c.id,
        index.c.file_id == archive.c.archive_file_id, index.c.embedding_version == settings.version))
    # Bounded pages let pending/broken archives pass without starving older history.
    stmt = archive_rows(service).where(files.c.status == 'ready', ~indexed)
    count, skipped, cursor = 0, 0, None
    while count < limit and count + skipped < limit * 5:
        page = stmt if cursor is None else stmt.where(archive.c.id > cursor)
        with service.engine.connect() as c:
            vectors.db_limits(c)
            rows = c.execute(page.order_by(archive.c.id).limit(min(100, limit - count))).mappings().all()
        if not rows:
            break
        for row in rows:
            cursor = row['id']
            try:
                document = read(service, row)
                if document['status'] != 'complete' or document['request_id'] != str(row['id']):
                    skipped += 1
                    continue
                week = date.fromisoformat(document['week_start']) if document['week_start'] else None
                schedule = UUID(document['schedule_id']) if document['schedule_id'] else None
                with service.engine.connect() as c:
                    organizations = c.execute(select(membership.c.organization_id).join(
                        users, users.c.id == membership.c.user_id).where(
                            membership.c.site_id == row['site_id'], membership.c.user_id == row['uploaded_by'],
                            membership.c.is_active.is_(True), users.c.is_active.is_(True))).scalars().all()
                matched = False
                for organization in organizations:
                    ctx = {'site': {'id': row['site_id']}, 'user_id': row['uploaded_by'],
                           'organization_id': organization, 'schedule': {'id': schedule}}
                    if (row['description'] != 'copilot:v1:' + scope_id(ctx, week) or
                            document['conversation_id'] != scope_id(ctx, week)):
                        continue
                    vectors.store(service, partition(ctx), document, row['archive_file_id'], settings)
                    count += 1
                    matched = True
                    break
                if not matched:
                    skipped += 1
            except (HTTPException, OSError, KeyError, ValueError, TypeError):
                skipped += 1
    return {'enabled': True, 'indexed': count, 'skipped': skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--watch', type=int, default=0, metavar='SECONDS',
                        help='Repeat indexing; minimum 10 seconds. Default: one batch.')
    args = parser.parse_args()
    if args.watch and args.watch < 10:
        parser.error('Watch interval must be at least 10 seconds')
    if not 1 <= args.limit <= 1000:
        parser.error('Limit must be between 1 and 1000')
    if os.getenv('ALO_COPILOT_SEMANTIC_SEARCH') != '1':
        print(json.dumps({'enabled': False, 'indexed': 0}))
        return 0
    if os.getenv('ALO_COPILOT_INDEX_DATABASE_URL'):
        engine = create_engine(os.environ['ALO_COPILOT_INDEX_DATABASE_URL'], pool_pre_ping=True,
                               connect_args={'connect_timeout': 3})
    else:
        from db import engine
    from project_service import ProjectService
    meta = MetaData()
    with engine.connect() as c:
        tables = {name: Table(name, meta, autoload_with=c, resolve_fks=False) for name in
                  ('question_archives', 'files', 'site_memberships', 'users')}
    service = ProjectService(engine, tables, [], Path(os.environ['ALO_STORAGE_ROOT']))
    while True:
        # Repair missed lexical writes independently of model availability.
        from copilot_search import lexical_backend, rebuild
        if lexical_backend() == 'postgres':
            rebuild(service)
        try:
            print(json.dumps(run_once(service, args.limit)), flush=True)
        except (vectors.Unavailable, SQLAlchemyError, OSError, ValueError):
            # Do not log raw database exceptions or endpoint configuration.
            LOGGER.warning('Semantic indexing unavailable; archives and text search are preserved')
            if not args.watch:
                return 1
        if not args.watch:
            return 0
        time.sleep(args.watch)


if __name__ == '__main__':
    raise SystemExit(main())
