"""Persist original ROI-free results separately from backend linking metadata."""
import base64
import json
import re
import io
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import insert, select
from project_service import fail
from project_vision_approval import mapping_config_digest


EXPECTED_CHECKPOINT_SHA256 = 'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f'


def schedule_context(service, c, daily):
    tasks = service.table('schedule_tasks')
    captured = daily['observation_date']
    start = captured - timedelta(days=captured.weekday())
    finish = start + timedelta(days=6)
    context, active = [], []
    for row in c.execute(select(tasks).where(tasks.c.schedule_id == daily['schedule_id'])
                         .order_by(tasks.c.display_order, tasks.c.id)).mappings():
        a, b = row.get('effective_start') or row['start'], row.get('effective_finish') or row['finish']
        if a is None or b is None or a > finish or b < start:
            continue
        surface = row.get('surface_type')
        if surface is None:
            hints = [kind for kind, pattern in (('wall', r'\bwalls?\b'),
                ('ceiling', r'\bceilings?\b'), ('floor', r'\bfloor(?:ing|s)?\b'))
                if re.search(pattern, row['task_name'], re.I)]
            surface = hints[0] if len(hints) == 1 else None
        is_active = a <= captured <= b
        context.append({'task_id': str(row['id']), 'source_task_id': row['source_task_id'],
            'task_name': row['task_name'], 'surface_type': surface,
            'context_type': 'active_on_capture' if is_active else 'same_week',
            'mapping_role': 'surface_context', 'is_task_progress': False})
        if is_active:
            active.append(str(row['id']))
    return {'week_start': start.isoformat(), 'related_task_context': context,
            'related_task_ids': [item['task_id'] for item in context],
            'week_context_task_ids': [item['task_id'] for item in context],
            'active_on_capture_task_ids': active}


def persist_surface_result(service, c, ctx, daily, candidate, payload, write_file, created_paths, *, late=False):
    # Deployment copies the same tested pure validator into the API release.
    try:
        from surface_normalization import normalize_surface_result
    except ModuleNotFoundError:
        from src.vision.surface_normalization import normalize_surface_result
    raw_bytes = base64.b64decode(payload.raw_result_bytes_base64, validate=True)
    photo = service.verify_bytes(service.file(c, ctx, candidate['photo_file_id'], kind='photo')).read_bytes()
    try:
        normalized = normalize_surface_result(raw_bytes, candidate_id=str(candidate['id']),
            expected_source_sha256=candidate['source_sha256'],
            expected_model_fingerprint=EXPECTED_CHECKPOINT_SHA256, photo_bytes=photo)
    except ValueError as exc:
        fail(422, '표면 분석 manifest 검증 실패: ' + str(exc))
    if normalized.selection_quality.get('policy_version') != candidate['quality_policy_version']:
        fail(409, '표면 선정 정책 버전이 후보와 다릅니다.')
    scope = 'semantic_detected_surface_union'
    files = service.table('files')
    base = '/'.join(('sites', ctx['site']['code'], 'vision', 'archive' if late else 'temp',
                     daily['observation_date'].isoformat(), str(daily['location_id']), str(candidate['id'])))

    def register(name, data, kind='vision_result_json', visibility='internal'):
        key = base + '/' + name
        path, sha, created = write_file(service, key, data)
        if created:
            created_paths.append(path)
        file_id = uuid5(NAMESPACE_URL, f'aloha-surface-file:{ctx["site"]["id"]}:{candidate["id"]}:{name}:{sha}')
        existing = c.execute(select(files).where(files.c.id == file_id)).mappings().first()
        if existing:
            if existing['site_id'] != ctx['site']['id'] or existing['sha256'] != sha or existing['relative_path'] != key:
                fail(409, '표면 결과 파일 ID가 다른 파일과 충돌했습니다.')
        else:
            c.execute(insert(files).values(id=file_id, site_id=ctx['site']['id'], relative_path=key,
                kind=kind, status='ready', visibility=visibility,
                size_bytes=len(data), sha256=sha, uploaded_by=ctx['user_id'], created_at=service.clock()))
        service.verify_bytes({'relative_path': key, 'size_bytes': len(data), 'sha256': sha})
        return file_id, key, sha

    raw_id, _, raw_sha = register('raw_result.json', raw_bytes)
    artifact_files = []
    allowed_names = {'preview.jpg', 'semantic_mask.png', 'state_mask.png', 'image_content_mask.png',
        'surfaces_overlay.png', 'installation_overlay.png',
        *(surface+suffix for surface in ('wall','ceiling','floor')
          for suffix in ('_surface_mask.png','_installation_overlay.png'))}
    from PIL import Image
    for record in payload.artifacts:
        if record.filename not in allowed_names:
            fail(422, '허용되지 않은 Vision artifact 파일입니다.')
        content = base64.b64decode(record.bytes_base64, validate=True)
        try:
            with Image.open(io.BytesIO(content)) as image:
                if image.format not in {'PNG','JPEG'} or image.width*image.height > 25_000_000:
                    raise ValueError('Unsupported artifact image')
                image.verify()
        except (OSError, ValueError) as exc:
            fail(422, 'Vision artifact 이미지가 손상되었습니다.')
        file_id, _, sha = register('artifacts/'+record.filename, content, 'vision_artifact', 'site')
        artifact_files.append({'artifact_key':record.artifact_key,'file_id':str(file_id),
            'filename':record.filename,'sha256':sha,'size_bytes':len(content),
            'download_url':f'/api/v1/sites/{ctx["site"]["code"]}/files/{file_id}'})
    measurements = [dict(normalized.surface_measurements[key]) for key in ('wall', 'ceiling', 'floor')]
    by_key = {item['artifact_key']:item for item in artifact_files}
    for measured in measurements:
        overlay = by_key.get(measured['surface']+'_installation_overlay')
        mask = by_key.get(measured['surface']+'_surface_mask')
        if overlay:
            measured.update(overlay_file_id=overlay['file_id'],overlay_download_url=overlay['download_url'])
        if mask:
            measured.update(surface_mask_file_id=mask['file_id'],surface_mask_download_url=mask['download_url'])
    quality = dict(normalized.selection_quality)
    model_identity = {key: normalized.raw_result['model'][key]
        for key in ('encoder', 'decoder', 'model_id', 'checkpoint_sha256', 'seed', 'epoch')
        if key in normalized.raw_result['model']}
    mapping_table = service.table('vision_location_mappings')
    mapping = c.execute(select(mapping_table).where(mapping_table.c.id == candidate['mapping_id'],
        mapping_table.c.site_id == ctx['site']['id'])).mappings().one()
    quality['mapping_config_digest'] = mapping_config_digest(mapping)
    quality.update(eligible=quality.get('decision') == 'pass', measurement_scope=scope,
                   inference_id=normalized.inference_id, generated_utc=normalized.raw_result.get('generated_utc'),
                   model=model_identity, source_type='vision_runtime',
                   raw_result_file_id=str(raw_id), raw_result_sha256=raw_sha,
                   surface_measurements=measurements, mapping_role='surface_context',
                   artifact_files=artifact_files, primary_task_id=None, targets=[], **schedule_context(service, c, daily))
    projection = {'schema_version': 'vision-surface-projection/1',
        'candidate_id': str(candidate['id']), 'source_sha256': candidate['source_sha256'],
        'inference_id': normalized.inference_id, 'model_fingerprint': candidate['model_fingerprint'],
        'generated_utc': normalized.raw_result.get('generated_utc'),
        'model': model_identity, 'source_type': 'vision_runtime',
        'measurement_scope': scope, 'raw_result_file_id': str(raw_id), 'raw_result_sha256': raw_sha,
        'quality_summary': quality, 'surface_measurements': measurements,'artifact_files':artifact_files}
    data = json.dumps(projection, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    result_id, key, sha = register('vision_result.json', data)
    return result_id, key, sha, quality
