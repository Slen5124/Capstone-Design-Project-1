"""Read-only archive checks, with separately opted-in manual deletion only."""
import argparse
import json
import os
from datetime import timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import MetaData, String, Table, cast, delete, select, update
from sqlalchemy.exc import IntegrityError


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _archive_path_without_symlinks(service, relative_path):
    if (not isinstance(relative_path, str) or '\\' in relative_path or ':' in relative_path or
            relative_path.startswith('/') or any(part in {'', '.', '..'}
                                                   for part in relative_path.split('/'))):
        return None
    root = service.root.resolve()
    path = root.joinpath(*relative_path.split('/'))
    cursor = root
    for part in relative_path.split('/'):
        cursor = cursor / part
        if cursor.is_symlink():
            return None
    if not path.resolve().is_relative_to(root) or not path.is_file():
        return None
    return path


def _find_direct_reference(connection, service, file_id, candidate_id):
    tables = service.tables() if callable(service.tables) else service.tables
    for name, table in tables.items():
        for column in table.columns:
            if column.name != 'file_id' and not column.name.endswith('_file_id'):
                continue
            query = select(table.c[column.name]).where(table.c[column.name] == file_id).limit(1)
            if name == 'vision_photo_candidates' and column.name == 'result_file_id':
                query = query.where(table.c.id != candidate_id)
            if connection.execute(query).first():
                return f'{name}.{column.name}'
    return None


def _json_references_file(value, file_id):
    """Find a file UUID in a JSON document without trusting its shape."""
    wanted = str(file_id)
    if isinstance(value, dict):
        for key, item in value.items():
            if (key == 'file_id' or key.endswith('_file_id')) and str(item) == wanted:
                return True
            if _json_references_file(item, file_id):
                return True
    elif isinstance(value, list):
        return any(_json_references_file(item, file_id) for item in value)
    return False


def _find_candidate_json_reference(connection, candidates, file_id, candidate_id, site_id):
    rows = connection.execute(select(candidates.c.id, candidates.c.quality_summary).where(
        candidates.c.site_id == site_id, candidates.c.id != candidate_id).with_for_update()).mappings()
    for row in rows:
        if _json_references_file(row['quality_summary'], file_id):
            return f'vision_photo_candidates.quality_summary[{row["id"]}]'
    return None


def _bundle_files(connection, service, site_id, site_code, candidate):
    """Resolve and verify every immutable file in one archived surface bundle."""
    quality = candidate.get('quality_summary') or {}
    if not isinstance(quality, dict):
        return None, 'bundle_metadata_invalid'
    files_table = service.table('files')
    member_ids = [candidate.get('result_file_id')]
    raw_id = quality.get('raw_result_file_id')
    if raw_id:
        member_ids.append(raw_id)
    artifact_rows = quality.get('artifact_files') or []
    if not isinstance(artifact_rows, list):
        return None, 'bundle_metadata_invalid'
    if any(not isinstance(item, dict) or not item.get('file_id') for item in artifact_rows):
        return None, 'bundle_metadata_invalid'
    member_ids.extend(item['file_id'] for item in artifact_rows)
    unique_ids = []
    for value in member_ids:
        if not value:
            continue
        try:
            parsed = UUID(str(value))
        except (TypeError, ValueError):
            return None, 'bundle_file_id_invalid'
        if parsed not in unique_ids:
            unique_ids.append(parsed)
    if not unique_ids:
        return None, 'bundle_empty'
    rows = connection.execute(select(files_table).where(
        files_table.c.site_id == site_id, files_table.c.id.in_(unique_ids),
        files_table.c.status == 'ready').with_for_update()).mappings().all()
    by_id = {row['id']: dict(row) for row in rows}
    if len(by_id) != len(unique_ids):
        return None, 'bundle_file_row_missing'
    prefix = f'sites/{site_code}/vision/archive/'
    verified = []
    for file_id in unique_ids:
        row = by_id[file_id]
        if not row['relative_path'].startswith(prefix):
            return None, 'bundle_member_outside_archive_prefix'
        path = _archive_path_without_symlinks(service, row['relative_path'])
        if path is None:
            return None, 'unsafe_archive_path'
        service.verify_bytes(row)
        verified.append({'id': file_id, 'row': row, 'path': path})
    result = by_id.get(candidate.get('result_file_id'))
    if result is None or result['kind'] != 'vision_result_json':
        return None, 'result_file_invalid'
    if candidate.get('manifest_sha256') and candidate['manifest_sha256'] != result['sha256']:
        return None, 'result_sha_mismatch'
    if raw_id:
        raw = by_id.get(UUID(str(raw_id)))
        if quality.get('raw_result_sha256') and quality['raw_result_sha256'] != raw['sha256']:
            return None, 'raw_result_sha_mismatch'
    artifact_by_id = {UUID(str(item['file_id'])): item for item in artifact_rows
                      if isinstance(item, dict) and item.get('file_id')}
    for item in verified:
        declared = artifact_by_id.get(item['id'])
        if declared:
            if (declared.get('sha256') and declared['sha256'] != item['row']['sha256']) or (
                    declared.get('size_bytes') is not None and declared['size_bytes'] != item['row']['size_bytes']):
                return None, 'artifact_metadata_mismatch'
            if item['row']['kind'] != 'vision_artifact':
                return None, 'artifact_kind_invalid'
    return verified, None


def _bundle_reference(connection, service, site_id, candidate_id, file_ids):
    """Return the first live reference that would make deletion unsafe."""
    candidates = service.table('vision_photo_candidates')
    daily = service.table('daily_records')
    reports = service.table('agent_reports')
    for file_id in file_ids:
        direct = _find_direct_reference(connection, service, file_id, candidate_id)
        if direct:
            return direct
        other_json = _find_candidate_json_reference(connection, candidates, file_id,
                                                     candidate_id, site_id)
        if other_json:
            return other_json
        report = connection.execute(select(reports.c.id).where(
            reports.c.site_id == site_id,
            cast(reports.c.provenance, String).contains(str(file_id))).limit(1).with_for_update()).first()
        if report:
            return 'agent_reports.provenance'
        selected = connection.execute(select(daily.c.id).where(
            daily.c.site_id == site_id, daily.c.selected_candidate_id == candidate_id).with_for_update()).first()
        if selected:
            return 'daily_records.selected_candidate_id'
        selected = connection.execute(select(daily.c.id).where(
            daily.c.site_id == site_id,
            (daily.c.result_file_id == file_id) | (daily.c.report_file_id == file_id)).with_for_update()).first()
        if selected:
            return 'daily_records.file_id'
    return None


def purge_expired_archives(service, site_code, candidate_ids=None, *, dry_run=True, limit=100,
                          allow_delete=False):
    if not 1 <= limit <= 100:
        raise ValueError('limit must be between 1 and 100')
    ids = [UUID(str(value)) for value in candidate_ids] if candidate_ids else None
    if not dry_run and not ids:
        raise ValueError('execute mode requires explicit candidate IDs')
    if not dry_run and allow_delete is not True:
        raise ValueError('deletion requires allow_delete=True after a reviewed dry run')
    now = service.clock()
    sites = service.table('sites')
    with service.engine.connect() as c:
        site = c.execute(select(sites).where(sites.c.code == site_code)).mappings().first()
        if site is None:
            return {'dry_run': dry_run, 'purged': [], 'skipped': [{'reason': 'site_not_found'}]}
        candidates = service.table('vision_photo_candidates')
        query = select(candidates).where(
            candidates.c.site_id == site['id'],
            candidates.c.artifact_state == 'archived',
            candidates.c.archive_expires_at <= now,
            candidates.c.result_file_id.is_not(None))
        if ids is not None:
            query = query.where(candidates.c.id.in_(ids))
        rows = c.execute(query.order_by(candidates.c.archive_expires_at, candidates.c.id)
                         .limit(limit)).mappings().all()

    report = {'dry_run': dry_run, 'purged': [], 'skipped': []}
    for selected in rows:
        candidate_id = selected['id']
        result_file_id = selected['result_file_id']
        try:
            with service.engine.begin() as c:
                candidates = service.table('vision_photo_candidates')
                row = c.execute(select(candidates).where(
                    candidates.c.site_id == site['id'], candidates.c.id == candidate_id
                ).with_for_update()).mappings().first()
                if (row is None or row['artifact_state'] != 'archived' or
                        row['archive_expires_at'] is None or _as_utc(row['archive_expires_at']) > _as_utc(now) or
                        row['result_file_id'] != result_file_id):
                    report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'state_changed'})
                    continue
                if row.get('photo_file_id') == result_file_id:
                    report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'source_photo_reference'})
                    continue
                bundle, bundle_error = _bundle_files(c, service, site['id'], site_code, dict(row))
                if bundle_error:
                    report['skipped'].append({'candidate_id': str(candidate_id), 'reason': bundle_error})
                    continue
                file_ids = [item['id'] for item in bundle]
                if row['archive_key'] != next(item['row']['relative_path'] for item in bundle
                                             if item['id'] == result_file_id):
                    report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'archive_key_mismatch'})
                    continue
                if row.get('photo_file_id') in file_ids:
                    report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'source_photo_reference'})
                    continue
                reference = _bundle_reference(c, service, site['id'], candidate_id, file_ids)
                if reference:
                    reason = ('selected_candidate_reference' if 'selected_candidate_id' in reference else
                              'report_manifest_reference' if reference.startswith('agent_reports.') else
                              'foreign_candidate_reference' if reference.startswith('vision_photo_candidates.') else
                              'daily_record_reference' if reference.startswith('daily_records.') else
                              'direct_file_reference')
                    report['skipped'].append({'candidate_id': str(candidate_id),
                                              'reason': reason, 'reference': reference})
                    continue
                item = {
                    'candidate_id': str(candidate_id), 'file_id': str(result_file_id),
                    'relative_path': next(item['row']['relative_path'] for item in bundle
                                          if item['id'] == result_file_id),
                    'size_bytes': next(item['row']['size_bytes'] for item in bundle
                                       if item['id'] == result_file_id),
                    'sha256': next(item['row']['sha256'] for item in bundle
                                   if item['id'] == result_file_id),
                    'archive_expires_at': row['archive_expires_at'],
                    'bundle_files': [{
                        'file_id': str(member['id']), 'relative_path': member['row']['relative_path'],
                        'kind': member['row']['kind'], 'size_bytes': member['row']['size_bytes'],
                        'sha256': member['row']['sha256'],
                    } for member in bundle],
                }
                if dry_run:
                    report['purged'].append(item)
                    continue
                quality = dict(row.get('quality_summary') or {})
                quality['raw_result_file_id'] = None
                quality['artifact_files'] = []
                quality['expired_bundle'] = [{
                    'relative_path': member['row']['relative_path'], 'kind': member['row']['kind'],
                    'size_bytes': member['row']['size_bytes'], 'sha256': member['row']['sha256'],
                } for member in bundle]
                c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                    result_file_id=None, artifact_state='expired', expired_at=now,
                    quality_summary=quality))
                files = service.table('files')
                deleted = c.execute(delete(files).where(
                    files.c.id.in_(file_ids), files.c.site_id == site['id'])).rowcount
                if deleted != len(file_ids):
                    raise RuntimeError('expected every surface bundle file row to be deleted')
            if not dry_run:
                unlinked = True
                for member in bundle:
                    try:
                        member['path'].unlink(missing_ok=True)
                    except OSError:
                        unlinked = False
                report['purged'].append(item | {'bytes_unlinked': unlinked})
        except IntegrityError:
            report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'database_reference'})
        except HTTPException:
            report['skipped'].append({'candidate_id': str(candidate_id), 'reason': 'file_verification_failed'})
    return report


def main():
    parser = argparse.ArgumentParser(description='Inspect archives; manual deletion requires a separate opt-in.')
    parser.add_argument('--site-code', required=True)
    parser.add_argument('--candidate-id', action='append', default=[])
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--execute', action='store_true', help='Delete only the supplied expired candidate IDs.')
    parser.add_argument('--allow-delete', action='store_true', help='Explicitly opt into manual deletion after review.')
    args = parser.parse_args()
    if args.execute and not args.candidate_id:
        parser.error('--execute requires one or more --candidate-id values from a reviewed dry run')
    if args.execute and not args.allow_delete:
        parser.error('--execute requires --allow-delete after a reviewed dry run')
    from db import engine
    metadata = MetaData()
    names = ('sites', 'daily_records', 'vision_photo_candidates', 'files', 'agent_reports',
             'task_event_files', 'task_observations')
    with engine.connect() as c:
        tables = {name: Table(name, metadata, autoload_with=c)
                  for name in names}
    from project_service import ProjectService
    service = ProjectService(engine, tables, [],
        os.getenv('ALO_STORAGE_ROOT', '/home/ubuntu/alo-data'))
    result = purge_expired_archives(service, args.site_code, args.candidate_id or None,
                                    dry_run=not args.execute, limit=args.limit,
                                    allow_delete=args.allow_delete)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == '__main__':
    main()
