import hashlib
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, update

from test_operating_project_api import api
from project_vision_retention import purge_expired_archives


def _file(engine, tables, root, site_id, relative_path, kind, data):
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    file_id = uuid4()
    with engine.begin() as connection:
        connection.execute(insert(tables['files']).values(
            id=file_id, site_id=site_id, relative_path=relative_path, kind=kind,
            size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
            status='ready', visibility='internal'))
    return file_id


def _bundle(api, *, expires=None):
    client, ids, engine, tables, root = api
    now = client.app.state.project_service.clock()
    candidate_id = uuid4()
    base = f'sites/brea/vision/archive/2025-02-19/{candidate_id}'
    result_id = _file(engine, tables, root, ids['site'], base + '/vision_result.json',
                      'vision_result_json', b'{"schema_version":"vision-surface-projection/1"}')
    raw_id = _file(engine, tables, root, ids['site'], base + '/raw_result.json',
                   'vision_result_json', b'{"schema_version":"aloha-vision-service/1.0"}')
    mask_id = _file(engine, tables, root, ids['site'], base + '/artifacts/wall_surface_mask.png',
                    'vision_artifact', b'PNG surface mask bytes')
    file_rows = {}
    with engine.connect() as connection:
        for file_id in (result_id, raw_id, mask_id):
            file_rows[file_id] = connection.execute(select(tables['files']).where(
                tables['files'].c.id == file_id)).mappings().one()
    quality = {
        'eligible': True,
        'raw_result_file_id': str(raw_id),
        'raw_result_sha256': file_rows[raw_id]['sha256'],
        'artifact_files': [{
            'artifact_key': 'wall_surface_mask', 'file_id': str(mask_id),
            'filename': 'wall_surface_mask.png', 'sha256': file_rows[mask_id]['sha256'],
            'size_bytes': file_rows[mask_id]['size_bytes'],
        }],
    }
    candidate = {
        'id': candidate_id, 'site_id': ids['site'], 'daily_record_id': ids['daily'],
        'photo_file_id': ids['photo'], 'captured_at': now, 'view_key': 'front-wall',
        'mapping_id': ids['mapping'], 'model_version_id': ids['model_version'],
        'mapping_version': 'mapping-v1', 'model_fingerprint': 'm' * 64,
        'roi_fingerprint': 'r' * 64, 'quality_policy_version': 'surface-selection-v1',
        'source_sha256': 's' * 64, 'capture_slot': now, 'request_id': uuid4(),
        'request_digest': hashlib.sha256((str(candidate_id) + ':request').encode()).hexdigest(),
        'input_fingerprint': hashlib.sha256((str(candidate_id) + ':input').encode()).hexdigest(),
        'status': 'succeeded', 'attempt_count': 1, 'rank': 2,
        'selection_reason': 'archived', 'quality_summary': quality,
        'result_file_id': result_id, 'result_digest': 'd' * 64,
        'manifest_sha256': file_rows[result_id]['sha256'], 'artifact_state': 'archived',
        'archive_key': file_rows[result_id]['relative_path'],
        'archive_expires_at': expires or (now - timedelta(days=1)), 'created_at': now,
    }
    with engine.begin() as connection:
        connection.execute(insert(tables['vision_photo_candidates']).values(**candidate))
    return client, ids, engine, tables, root, candidate_id, (result_id, raw_id, mask_id), candidate


def test_expired_surface_bundle_deletes_projection_raw_and_artifact_but_keeps_source_photo(api):
    client, ids, engine, tables, root, candidate_id, member_ids, candidate = _bundle(api)
    service = client.app.state.project_service
    with engine.connect() as connection:
        rows = {file_id: connection.execute(select(tables['files']).where(
            tables['files'].c.id == file_id)).mappings().one() for file_id in member_ids}
    before = {file_id: (root / row['relative_path']).read_bytes() for file_id, row in rows.items()}
    source_photo = root / 'sites/brea/photo.jpg'
    source_bytes = source_photo.read_bytes()

    preview = purge_expired_archives(service, 'brea', [candidate_id], dry_run=True)
    assert len(preview['purged']) == 1
    assert {item['file_id'] for item in preview['purged'][0]['bundle_files']} == {str(item) for item in member_ids}
    assert all((root / rows[file_id]['relative_path']).is_file() for file_id in member_ids)

    deleted = purge_expired_archives(service, 'brea', [candidate_id], dry_run=False, allow_delete=True)
    assert len(deleted['purged']) == 1
    assert deleted['purged'][0]['bytes_unlinked'] is True
    assert all(not (root / rows[file_id]['relative_path']).exists() for file_id in member_ids)
    assert source_photo.read_bytes() == source_bytes

    with engine.connect() as connection:
        stored = connection.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == candidate_id)).mappings().one()
        assert stored['result_file_id'] is None
        assert stored['artifact_state'] == 'expired'
        assert stored['archive_key'] == candidate['archive_key']
        assert stored['quality_summary']['raw_result_file_id'] is None
        assert stored['quality_summary']['artifact_files'] == []
        assert len(stored['quality_summary']['expired_bundle']) == 3
        assert connection.execute(select(tables['files']).where(
            tables['files'].c.id.in_(member_ids))).first() is None


def test_execute_without_manual_delete_opt_in_preserves_expired_surface_bundle(api):
    client, ids, engine, tables, root, candidate_id, member_ids, candidate = _bundle(api)
    with engine.connect() as connection:
        rows = connection.execute(select(tables['files']).where(
            tables['files'].c.id.in_(member_ids))).mappings().all()
    before = {row['relative_path']: (root / row['relative_path']).read_bytes() for row in rows}

    with pytest.raises(ValueError, match='allow_delete'):
        purge_expired_archives(client.app.state.project_service, 'brea',
                              [candidate_id], dry_run=False)

    assert {key: (root / key).read_bytes() for key in before} == before
    with engine.connect() as connection:
        stored = connection.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == candidate_id)).mappings().one()
        assert stored['artifact_state'] == 'archived'
        assert stored['result_file_id'] == member_ids[0]
        assert len(connection.execute(select(tables['files']).where(
            tables['files'].c.id.in_(member_ids))).all()) == 3


def test_selected_surface_candidate_is_refused_even_when_archive_expired(api):
    client, ids, engine, tables, root, candidate_id, member_ids, candidate = _bundle(api)
    with engine.begin() as connection:
        connection.execute(update(tables['daily_records']).where(
            tables['daily_records'].c.id == ids['daily']).values(selected_candidate_id=candidate_id))
    report = purge_expired_archives(client.app.state.project_service, 'brea', [candidate_id],
                                   dry_run=False, allow_delete=True)
    assert report['purged'] == []
    assert report['skipped'][0]['reason'] == 'selected_candidate_reference'
    assert (root / candidate['archive_key']).is_file()


def test_foreign_candidate_json_reference_and_report_manifest_refuse_every_bundle_member(api):
    client, ids, engine, tables, root, candidate_id, member_ids, candidate = _bundle(api)
    other = _bundle(api, expires=client.app.state.project_service.clock() + timedelta(days=1))
    other_id = other[5]
    with engine.begin() as connection:
        connection.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == other_id).values(
                quality_summary={'raw_result_file_id': str(member_ids[1])}))
    purge = purge_expired_archives(client.app.state.project_service, 'brea', [candidate_id],
                                  dry_run=False, allow_delete=True)
    assert purge['purged'] == []
    assert purge['skipped'][0]['reason'] == 'foreign_candidate_reference'

    with engine.begin() as connection:
        connection.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == other_id).values(quality_summary={}))
        connection.execute(insert(tables['agent_reports']).values(
            id=uuid4(), site_id=ids['site'], schedule_id=ids['schedule'],
            period_start=date(2025, 2, 17), period_finish=date(2025, 2, 23), revision=1,
            status='pending', provenance={'asset_manifest': [str(member_ids[2])] }))
    purge = purge_expired_archives(client.app.state.project_service, 'brea', [candidate_id],
                                  dry_run=False, allow_delete=True)
    assert purge['purged'] == []
    assert purge['skipped'][0]['reason'] == 'report_manifest_reference'


def test_unexpired_surface_bundle_is_not_selected_for_purge(api):
    client, ids, engine, tables, root = api
    candidate_data = _bundle(
        api, expires=client.app.state.project_service.clock() + timedelta(days=1))
    client, ids, engine, tables, root, candidate_id, member_ids, candidate = candidate_data
    report = purge_expired_archives(client.app.state.project_service, 'brea', [candidate_id],
                                   dry_run=False, allow_delete=True)
    assert report['purged'] == []
    assert report['skipped'] == []
    assert (root / candidate['archive_key']).is_file()
