"""Daily selection for ROI-free surface evidence, retaining original JSON."""
import json
from datetime import timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import insert, select, update
from project_daily_review import daily_review_state
from project_service import fail
from project_vision_approval import mapping_allows_auto_finalize, mapping_config_digest


def cleanup_promoted_temp(service, originals):
    """Run after commit; remove only verified generated files no registry row uses."""
    files = service.table('files')
    with service.engine.connect() as c:
        for original in originals:
            key = original['relative_path']
            if '/vision/temp/' not in key or not key.startswith('sites/'):
                continue
            if c.execute(select(files.c.id).where(files.c.relative_path == key)).first():
                continue
            path = service.verify_bytes(original)
            path.unlink(missing_ok=True)


def finalize_surface(service, c, ctx, daily, mapping, candidates, payload, candidates_digest, now, write_file, originals=None):
    files = service.table('files')
    candidate_table = service.table('vision_photo_candidates')
    succeeded = [r for r in candidates if r['status'] == 'succeeded']
    def order(row):
        stamp = row['captured_at']
        stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
        return (-stamp.timestamp(), str(row['id']))
    ranked = sorted(succeeded, key=order)
    def config_matches(row):
        return (all(row[field] == mapping[field] for field in
                    ('model_fingerprint', 'roi_fingerprint', 'quality_policy_version', 'mapping_version'))
                and (row['quality_summary'] or {}).get('mapping_config_digest') == mapping_config_digest(mapping))
    eligible = [r for r in ranked if (r['quality_summary'] or {}).get('eligible') is True and config_matches(r)]
    review = daily_review_state(service, c, ctx['site']['id'], daily['id'])
    chosen = eligible[0] if eligible else None
    if review:
        chosen = next((r for r in eligible if str(r['id']) == review['details']['candidate_id']), None)
    official = chosen is not None and not review and mapping_allows_auto_finalize(mapping)
    version = daily['selection_version'] + 1
    state = 'finalized' if official else 'held'
    reason = ('daily_evidence_rejected' if review else None if official else
              'site_accuracy_not_approved' if chosen else
              'mapping_changed' if any(not config_matches(r) for r in succeeded) else
              'quality_thresholds_not_met' if succeeded else 'no_successful_inference')
    base = '/'.join(('sites', ctx['site']['code'], 'vision', 'daily',
                     daily['observation_date'].isoformat(), str(daily['location_id']), f'v{version}'))
    audit = {'schema_version': 'vision-surface-selection/1', 'daily_record_id': str(daily['id']),
        'selection_version': version, 'candidate_set_digest': candidates_digest,
        'selected_candidate_id': str(chosen['id']) if chosen else None,
        'measurement_scope': 'semantic_detected_surface_union',
        'selected_candidate_is_official': bool(official), 'hold_reason': reason,
        'ranking': [{'candidate_id': str(r['id']), 'rank': i+1,
                     'eligible': (r['quality_summary'] or {}).get('eligible') is True}
                    for i,r in enumerate(ranked)]}
    data = json.dumps(audit, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    selection_key = base + '/selection.json'
    _, selection_sha, _ = write_file(service, selection_key, data)
    selection_id = uuid5(NAMESPACE_URL, f'aloha-surface-selection:{daily["id"]}:{version}:{selection_sha}')
    c.execute(insert(files).values(id=selection_id, site_id=ctx['site']['id'], relative_path=selection_key,
        kind='vision_selection_json', size_bytes=len(data), sha256=selection_sha,
        status='ready', visibility='internal', uploaded_by=ctx['user_id'], created_at=now))
    archive_rows = sorted([r for r in candidates if r['status'] in {'succeeded', 'late'}], key=order)
    for rank, row in enumerate(archive_rows, 1):
        selected = chosen is not None and row['id'] == chosen['id']
        root = (base if selected and official else base.replace('/daily/', '/recommendations/')
                if selected else '/'.join(('sites', ctx['site']['code'], 'vision', 'archive',
                    daily['observation_date'].isoformat(), str(daily['location_id']), str(row['id']))))
        result_file = service.file(c, ctx, row['result_file_id'], kind='vision_result_json')
        if originals is not None:
            originals.append(dict(result_file))
        content = service.verify_bytes(result_file).read_bytes()
        artifact = json.loads(content)
        if (artifact.get('candidate_id') != str(row['id']) or artifact.get('source_sha256') != row['source_sha256']
                or row['manifest_sha256'] != result_file['sha256']):
            fail(409, '표면 결과와 후보 manifest가 다릅니다.')
        key = root + '/vision_result.json'
        _, copied_sha, _ = write_file(service, key, content)
        if copied_sha != result_file['sha256']:
            fail(409, '표면 결과 archive SHA가 다릅니다.')
        c.execute(update(files).where(files.c.id == row['result_file_id']).values(relative_path=key))
        raw_id = (row['quality_summary'] or {}).get('raw_result_file_id')
        if raw_id:
            from uuid import UUID
            raw_file = service.file(c, ctx, UUID(raw_id), kind='vision_result_json')
            if originals is not None:
                originals.append(dict(raw_file))
            raw = service.verify_bytes(raw_file).read_bytes()
            raw_key = root + '/raw_result.json'
            _, raw_sha, _ = write_file(service, raw_key, raw)
            if raw_sha != raw_file['sha256']:
                fail(409, '원본 JSON archive SHA가 다릅니다.')
            c.execute(update(files).where(files.c.id == raw_file['id']).values(relative_path=raw_key))
        for item in (row['quality_summary'] or {}).get('artifact_files', []):
            from uuid import UUID
            artifact_file = service.file(c, ctx, UUID(item['file_id']), kind='vision_artifact')
            if originals is not None:
                originals.append(dict(artifact_file))
            binary = service.verify_bytes(artifact_file).read_bytes()
            filename = item['filename']
            if filename != filename.replace('\\', '/').split('/')[-1] or filename in ('.', '..'):
                fail(409, '표면 artifact 파일명이 잘못되었습니다.')
            artifact_key = root + '/artifacts/' + filename
            _, artifact_sha, _ = write_file(service, artifact_key, binary)
            if artifact_sha != artifact_file['sha256'] or artifact_sha != item['sha256']:
                fail(409, '표면 artifact archive SHA가 다릅니다.')
            c.execute(update(files).where(files.c.id == artifact_file['id']).values(relative_path=artifact_key))
        c.execute(update(candidate_table).where(candidate_table.c.id == row['id']).values(
            rank=rank, selection_reason=reason if selected else 'nonselected_surface_candidate',
            artifact_state='selected' if selected else 'archived', archive_key=key,
            archive_expires_at=None if selected else now+timedelta(days=14), temp_key=None))
    daily_table = service.table('daily_records')
    c.execute(update(daily_table).where(daily_table.c.id == daily['id']).values(
        status='completed', selection_state=state, selection_version=version,
        selected_candidate_id=chosen['id'] if chosen else None,
        photo_file_id=chosen['photo_file_id'] if chosen else None,
        captured_at=chosen['captured_at'] if chosen else None,
        result_file_id=chosen['result_file_id'] if official else None,
        model_version_id=chosen['model_version_id'] if official else None,
        selection_file_id=selection_id, selection_policy_version=mapping['quality_policy_version'],
        finalize_request_id=payload.id, selection_digest=candidates_digest, finalized_at=now))
    return {'daily_record_id': str(daily['id']), 'status': 'completed',
        'selection_state': state, 'selection_version': version,
        'selected_candidate_id': str(chosen['id']) if chosen else None,
        'selected_candidate_is_official': bool(official),
        'selected_candidate_is_quality_eligible': chosen is not None,
        'measurement_scope': 'semantic_detected_surface_union', 'hold_reason': reason,
        'selection_file_id': str(selection_id), 'observations_created': 0,
        'result_file_id': str(chosen['result_file_id']) if official else None,
        'archive_retention_days': 14}
