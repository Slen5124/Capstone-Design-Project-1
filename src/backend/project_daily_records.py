"""Site-scoped daily photo intake for the vision candidate queue."""
import hashlib
import json
import math
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import date, time, timezone, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from fastapi.security import HTTPBearer
from sqlalchemy import and_, func, insert, or_, select, update

from project_vision_models import DailyFinalize, DailyRecordIntake, VisionClaim, VisionJobResult
from project_service import digest, fail
from project_vision_approval import mapping_allows_auto_finalize, mapping_config_digest
from project_daily_review import daily_review_projection


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _candidate_set_digest(rows):
    return digest([{
        'candidate_id': str(row['id']), 'status': row['status'],
        'input_fingerprint': row['input_fingerprint'],
        'manifest_sha256': row['manifest_sha256'],
    } for row in sorted(rows, key=lambda item: str(item['id']))])


def _live_timeout_receipt(row, payload, now):
    """Validate the server-saved receipt used after the PG claim check."""
    quality = row.get('quality_summary')
    receipt = quality.get('timeout_claim_receipt') if isinstance(quality, dict) else None
    if (row.get('status') != 'failed' or row.get('error_code') != 'inference_timeout'
            or payload.status != 'succeeded' or not isinstance(receipt, dict)):
        return False
    try:
        expiry = _as_utc(datetime.fromisoformat(str(receipt['claim_expires_at'])))
        saved_claim_id = UUID(str(receipt['claim_id']))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    if not receipt.get('claim_owner'):
        return False
    # These are all server-copied candidate values. The client cannot grant
    # itself a receipt by supplying a matching quality_summary or fingerprint.
    for field in ('input_fingerprint', 'source_sha256', 'model_fingerprint',
                  'roi_fingerprint', 'quality_policy_version', 'mapping_version'):
        if receipt.get(field) != row.get(field):
            return False
    return (saved_claim_id == payload.claim_id and
            expiry > _as_utc(now))


def _provisional_candidate(daily, candidates, approved_mapping_ids):
    if daily['selection_state'] != 'collecting':
        return None
    mapping_ids = {row['mapping_id'] for row in candidates}
    if (len(mapping_ids) != 1 or
            next(iter(mapping_ids)) not in approved_mapping_ids):
        return None
    eligible = [row for row in candidates
                if row['status'] == 'succeeded' and
                isinstance(row['quality_summary'], dict) and
                row['quality_summary'].get('eligible') is True]
    if not eligible:
        return None
    eligible.sort(key=lambda row: (
        -_as_utc(row['captured_at']).timestamp(), str(row['id'])))
    return eligible[0]


def _write_storage_file(service, relative_path, data):
    if ('\\' in relative_path or ':' in relative_path or relative_path.startswith('/') or
            any(part in {'', '.', '..'} for part in relative_path.split('/'))):
        fail(422, '결과 저장 키가 올바르지 않습니다.')
    root = service.root.resolve()
    parts = relative_path.split('/')
    lexical_target = root.joinpath(*parts)
    cursor = root
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            fail(409, '결과 저장 경로에 심볼릭 링크가 있어 중단했습니다.')
    target = lexical_target.resolve()
    if not target.is_relative_to(root):
        fail(422, '결과 파일 경로가 저장소를 벗어납니다.')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        fail(409, '결과 경로에 심볼릭 링크가 있어 저장을 중단했습니다.')
    sha = hashlib.sha256(data).hexdigest()
    if target.exists():
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            fail(409, '결과 경로에 다른 파일이 이미 있습니다.')
        return target, sha, False
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.vision-', suffix='.tmp',
                                         delete=False) as stream:
            temp_path = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, target)
        temp_path = None
        if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            target.unlink(missing_ok=True)
            fail(409, '결과 파일 해시 검증에 실패했습니다.')
        return target, sha, True
    finally:
        if temp_path:
            temp_path.unlink(missing_ok=True)


@contextmanager
def _camera_alias_cleanup():
    created = []
    try:
        yield created
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def _camera_original_photo(service, c, ctx, location, photo, captured_local, created):
    """Publish only a registered camera's machine-uploaded original, preserving upload replay."""
    code = str(location.get('code') or '')
    suffix = Path(photo['relative_path']).suffix.lower()
    expected_upload = f"sites/{ctx['site']['code']}/uploads/{photo['id']}_{photo['sha256']}{suffix}"
    if (ctx['identity'].get('kind') != 'vision' or location.get('camera_provider') != 'oxblue'
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', code) or code.startswith('demo-')
            or photo.get('uploaded_by') is not None or suffix not in {'.jpg', '.png', '.webp'}
            or photo['relative_path'] != expected_upload):
        return photo
    relative = f"sites/{ctx['site']['code']}/camera/{code}/{captured_local:%Y%m%d-%H%M%S}{suffix}"
    source = service.verify_bytes(photo)
    path, sha, is_new = _write_storage_file(service, relative, source.read_bytes())
    if is_new:
        created.append(path)
    if sha != photo['sha256']:
        fail(409, '카메라 원본 별칭의 SHA-256이 다릅니다.')
    file_id = uuid5(NAMESPACE_URL,
        f"aloha-oxblue-original:{ctx['site']['id']}:{location['id']}:{_as_utc(captured_local).isoformat()}:{sha}")
    row = dict(id=file_id, site_id=ctx['site']['id'], relative_path=relative, kind='photo',
        size_bytes=photo['size_bytes'], sha256=sha, status='ready', visibility=photo['visibility'],
        uploaded_by=None, created_at=service.clock())
    files = service.table('files')
    existing = c.execute(select(files).where(files.c.id == file_id)).mappings().first()
    if existing:
        if any(existing[key] != row[key] for key in
                ('site_id', 'relative_path', 'kind', 'size_bytes', 'sha256', 'status', 'visibility')):
            fail(409, '카메라 원본 파일 ID가 다른 파일과 충돌합니다.')
    else:
        c.execute(insert(files).values(**row))
    service.verify_bytes(row)
    return row


def create_router(service):
    router = APIRouter(prefix='/api/v1/sites/{site_code}', tags=['일일 비전 후보'])

    def identity(request: Request, credentials=Depends(
            HTTPBearer(auto_error=False, scheme_name='ProjectBearer'))):
        return service.authenticate(request)

    def public_result(daily, candidate, observation_date):
        return {
            'daily_record_id': str(daily['id']),
            'candidate_id': str(candidate['id']),
            'observation_date': observation_date.isoformat(),
            'status': daily.get('status') or 'pending',
            'selection_state': daily.get('selection_state') or 'collecting',
            'candidate_status': candidate['status'],
        }

    def manifest(c, ctx, candidate):
        daily_table = service.table('daily_records')
        daily = c.execute(select(daily_table).where(
            daily_table.c.site_id == ctx['site']['id'],
            daily_table.c.id == candidate['daily_record_id'])).mappings().first()
        mapping_table = service.table('vision_location_mappings')
        mapping = c.execute(select(mapping_table).where(
            mapping_table.c.site_id == ctx['site']['id'],
            mapping_table.c.id == candidate['mapping_id'])).mappings().first()
        if daily is None or mapping is None:
            fail(409, '후보의 일일 기록 또는 승인 매핑이 없습니다.')
        photo = service.file(c, ctx, candidate['photo_file_id'], kind='photo')
        return {
            'candidate_id': str(candidate['id']),
            'daily_record_id': str(daily['id']),
            'observation_date': daily['observation_date'].isoformat(),
            'captured_at': candidate['captured_at'],
            'input_fingerprint': candidate['input_fingerprint'],
            'source_sha256': candidate['source_sha256'],
            'photo': service.public_file(photo, ctx['site']['code']),
            'mapping_version': candidate['mapping_version'],
            'view_key': mapping['view_key'],
            'model_version_id': str(candidate['model_version_id']),
            'model_fingerprint': candidate['model_fingerprint'],
            'roi_fingerprint': candidate['roi_fingerprint'],
            'quality_policy_version': candidate['quality_policy_version'],
            'target_map': mapping['target_map'],
            'measurement_scope': ('semantic_detected_surface_union' if all(
                item.get('measurement_scope') == 'semantic_detected_surface_union'
                for item in mapping['target_map']) else 'fixed_target_roi'),
        }

    @router.get('/vision-intake-profile', summary='사진 등록 전 승인된 구도·모델 상태 확인')
    def intake_profile(site_code: str, location_id: UUID, schedule_id: UUID,
                       view_key: str = Query(min_length=1,max_length=128),
                       mapping_version: str = Query(min_length=1,max_length=64),
                       actor=Depends(identity)):
        with service.engine.connect() as c:
            ctx=service.scope(c,site_code,actor,schedule_id,roles={'vision'})
            locations=service.table('locations')
            location=c.execute(select(locations.c.id).where(
                locations.c.site_id==ctx['site']['id'],
                locations.c.id==location_id)).first()
            if location is None:
                fail(404,'이 매장에 등록된 장소가 없습니다.')
            mappings=service.table('vision_location_mappings')
            mapping=c.execute(select(mappings).where(
                mappings.c.site_id==ctx['site']['id'],
                mappings.c.location_id==location_id,
                mappings.c.schedule_id==schedule_id,
                mappings.c.view_key==view_key,
                mappings.c.mapping_version==mapping_version,
                mappings.c.status=='approved')).mappings().first()
            if mapping is None:
                fail(409,'요청한 장소·구도·작업 매핑이 승인되지 않았습니다.')
            models=service.table('model_versions')
            model=c.execute(select(models.c.model_type).where(
                models.c.id==mapping['model_version_id'])).first()
            if model is None or model[0]!='upernet':
                fail(409,'승인 매핑에 사용할 UPerNet 모델이 등록되지 않았습니다.')
            return {
                'site_code':site_code,'location_id':str(location_id),
                'schedule_id':str(schedule_id),'view_key':mapping['view_key'],
                'mapping_version':mapping['mapping_version'],'mapping_status':mapping['status'],
                'model_type':model[0],'model_fingerprint':mapping['model_fingerprint'],
                'roi_fingerprint':mapping['roi_fingerprint'],
                'quality_policy_version':mapping['quality_policy_version'],
                'official_write_approved':mapping_allows_auto_finalize(mapping),
            }

    def store_result_artifact(ctx, daily, candidate, data):
        relative = '/'.join(('sites', ctx['site']['code'], 'vision', 'temp',
            daily['observation_date'].isoformat(), str(daily['location_id']),
            str(candidate['id']), 'vision_result.json'))
        target, sha, created = _write_storage_file(service, relative, data)
        return target, relative, sha, created

    @router.post('/daily-records', status_code=201, summary='pending 일일 기록과 사진 후보 등록')
    def intake(site_code: str, payload: DailyRecordIntake, response: Response,
               actor=Depends(identity)):
        body = payload.model_dump(mode='json')
        request_digest = digest(body)
        with _camera_alias_cleanup() as created_photos, service.engine.begin() as c:
            ctx = service.scope(c, site_code, actor, payload.schedule_id,
                                roles={'vision'}, lock=True)
            site = ctx['site']
            local_now = service.clock().astimezone(ZoneInfo(site['timezone']))
            captured_local = payload.captured_at.astimezone(ZoneInfo(site['timezone']))
            if captured_local > local_now:
                fail(422, '미래 촬영 시각을 등록할 수 없습니다.')
            observation_date = captured_local.date()
            capture_slot = captured_local.replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)

            candidates = service.table('vision_photo_candidates')
            replay = c.execute(select(candidates).where(
                candidates.c.site_id == site['id'],
                candidates.c.request_id == payload.id)).mappings().first()
            if replay:
                if replay['request_digest'] != request_digest:
                    fail(409, '같은 요청 ID에 다른 내용을 보낼 수 없습니다.')
                daily_table = service.table('daily_records')
                daily = c.execute(select(daily_table).where(
                    daily_table.c.site_id == site['id'],
                    daily_table.c.id == replay['daily_record_id'])).mappings().first()
                if daily is None:
                    fail(409, '요청 후보와 일일 기록 연결이 손상되었습니다.')
                response.status_code = 200
                return public_result(daily, replay, observation_date)

            cutoff = datetime.combine(observation_date + timedelta(days=1), time(1, 0),
                                      ZoneInfo(site['timezone']))
            if local_now > cutoff:
                fail(409, '현지 날짜 마감 시각을 지난 일일 후보입니다.')

            locations = service.table('locations')
            location = c.execute(select(locations).where(
                locations.c.id == payload.location_id,
                locations.c.site_id == site['id'])).mappings().first()
            if location is None:
                fail(404, '이 매장에 등록된 장소가 없습니다.')

            mappings = service.table('vision_location_mappings')
            mapping = c.execute(select(mappings).where(
                mappings.c.site_id == site['id'],
                mappings.c.location_id == payload.location_id,
                mappings.c.schedule_id == payload.schedule_id,
                mappings.c.view_key == payload.view_key,
                mappings.c.mapping_version == payload.mapping_version,
                mappings.c.status == 'approved').with_for_update()).mappings().first()
            if mapping is None:
                fail(422, '승인된 장소·구도·작업 매핑을 찾을 수 없습니다.')
            model_versions = service.table('model_versions')
            model = c.execute(select(model_versions).where(
                model_versions.c.id == mapping['model_version_id'])).mappings().first()
            if model is None or model['model_type'] != 'upernet':
                fail(422, '승인 매핑은 등록된 UPerNet 모델 버전을 사용해야 합니다.')
            target_map = mapping['target_map']
            if not isinstance(target_map, list) or not target_map:
                fail(422, '승인 매핑에 AI 대상 작업이 없습니다.')
            target_keys, target_task_ids, task_surfaces = set(), set(), {}
            try:
                if not isinstance(target_map, list) or not 1 <= len(target_map) <= 100:
                    raise ValueError()
                for target in target_map:
                    key = target['target_key']
                    if target.get('measurement_scope') == 'semantic_detected_surface_union':
                        surface_type = target['surface_type']
                        if (surface_type not in {'wall', 'ceiling', 'floor'} or
                                key != 'surface.' + surface_type or key in target_keys or
                                any(item.get('measurement_scope') != 'semantic_detected_surface_union'
                                    for item in target_map) or 'roi' in target):
                            raise ValueError()
                        target_keys.add(key)
                        if target.get('task_id') is not None:
                            task_id = UUID(str(target['task_id']))
                            target_task_ids.add(task_id)
                            prior_surface = task_surfaces.setdefault(task_id, surface_type)
                            if prior_surface != surface_type:
                                raise ValueError()
                        continue
                    task_id = UUID(str(target['task_id']))
                    roi = target['roi']
                    surface_type = target['surface_type']
                    source_wh = roi['source_wh']
                    polygons = roi['polygons']
                    if (not isinstance(key, str) or not key.strip() or key in target_keys or
                            not isinstance(roi, dict) or roi.get('coordinate_space') != 'original' or
                            target.get('roi_confirmed') is not True or
                            surface_type not in {'wall', 'ceiling', 'floor'} or
                            not isinstance(source_wh, list) or len(source_wh) != 2 or
                            any(type(value) is not int or value <= 0 for value in source_wh) or
                            source_wh[0] * source_wh[1] > 25_000_000 or
                            not isinstance(polygons, list) or not polygons):
                        raise ValueError()
                    def validate_ring(points):
                        if not isinstance(points, list) or len(points) < 3:
                            raise ValueError()
                        for point in points:
                            if (not isinstance(point, list) or len(point) != 2 or
                                    any(type(value) not in (int, float) or not math.isfinite(value)
                                        for value in point) or
                                    not 0 <= point[0] < source_wh[0] or
                                    not 0 <= point[1] < source_wh[1]):
                                raise ValueError()
                    for polygon in polygons:
                        if not isinstance(polygon, dict):
                            raise ValueError()
                        validate_ring(polygon.get('exterior'))
                        holes = polygon.get('holes', [])
                        if not isinstance(holes, list):
                            raise ValueError()
                        for hole in holes:
                            validate_ring(hole)
                    exclusions = roi.get('exclusions', [])
                    if not isinstance(exclusions, list):
                        raise ValueError()
                    for exclusion in exclusions:
                        if not isinstance(exclusion, dict):
                            raise ValueError()
                        validate_ring(exclusion.get('points'))
                    target_keys.add(key)
                    target_task_ids.add(task_id)
                    prior_surface = task_surfaces.setdefault(task_id, surface_type)
                    if prior_surface != surface_type:
                        raise ValueError()
            except (KeyError, TypeError, ValueError):
                fail(409, '승인 매핑에는 확인된 원본 좌표 ROI 폴리곤과 작업 표면 정보가 필요합니다.')

            tasks = service.table('schedule_tasks')
            task_rows = c.execute(select(tasks).where(
                tasks.c.schedule_id == payload.schedule_id,
                tasks.c.id.in_(target_task_ids))).mappings().all()
            if len(task_rows) != len(target_task_ids) or any(
                    row['processing_route'] != 'ai' for row in task_rows):
                fail(422, '매핑 대상은 해당 공정표의 AI 작업이어야 합니다.')
            if any(row['surface_type'] != task_surfaces[row['id']] for row in task_rows):
                fail(422, 'ROI의 wall/ceiling/floor 표면과 간트 작업의 surface_type이 다릅니다.')
            links = service.table('schedule_task_locations')
            linked = set(c.execute(select(links.c.task_id).where(
                links.c.site_id == site['id'],
                links.c.schedule_id == payload.schedule_id,
                links.c.location_id == payload.location_id,
                links.c.task_id.in_(target_task_ids))).scalars().all())
            if linked != target_task_ids:
                fail(422, '승인된 AI 작업과 촬영 장소 연결을 먼저 등록해야 합니다.')

            photo = service.file(c, ctx, payload.photo_file_id, kind='photo')
            service.verify_bytes(photo)
            input_fingerprint = digest({
                'site_id': str(site['id']), 'location_id': str(payload.location_id),
                'observation_date': observation_date.isoformat(),
                'captured_at': payload.captured_at.isoformat(), 'photo_sha256': photo['sha256'],
                'mapping_id': str(mapping['id']), 'model_fingerprint': mapping['model_fingerprint'],
                'roi_fingerprint': mapping['roi_fingerprint'],
            })
            same_input = c.execute(select(candidates).where(
                candidates.c.site_id == site['id'],
                candidates.c.input_fingerprint == input_fingerprint)).mappings().first()
            if same_input:
                response.status_code = 200
                daily_table = service.table('daily_records')
                daily = c.execute(select(daily_table).where(
                    daily_table.c.site_id == site['id'],
                    daily_table.c.id == same_input['daily_record_id'])).mappings().first()
                if daily is None:
                    fail(409, '중복 후보의 일일 기록 연결이 손상되었습니다.')
                return public_result(daily, same_input, observation_date)

            intake_photo = _camera_original_photo(
                service, c, ctx, location, photo, captured_local, created_photos)
            daily_records = service.table('daily_records')
            daily = c.execute(select(daily_records).where(
                daily_records.c.site_id == site['id'],
                daily_records.c.location_id == payload.location_id,
                daily_records.c.observation_date == observation_date).with_for_update()).mappings().first()
            if daily and (daily.get('selection_state') == 'finalized' or daily.get('status') == 'completed'):
                fail(409, '이미 확정된 일일 기록에는 추가 후보를 등록할 수 없습니다.')
            if daily is None:
                daily_id = uuid4()
                daily_row = {
                    'id': daily_id, 'site_id': site['id'], 'location_id': payload.location_id,
                    'observation_date': observation_date, 'captured_at': payload.captured_at,
                    'photo_file_id': intake_photo['id'], 'schedule_id': payload.schedule_id,
                    'status': 'pending', 'selection_state': 'collecting', 'selection_version': 0,
                }
                c.execute(insert(daily_records).values(**daily_row))
                daily = daily_row
            elif daily['schedule_id'] != payload.schedule_id:
                fail(409, '같은 장소의 일일 기록은 하나의 공정표에만 연결할 수 있습니다.')
            existing_candidates = c.execute(select(candidates.c.mapping_id).where(
                candidates.c.site_id == site['id'],
                candidates.c.daily_record_id == daily['id'])).scalars().all()
            if any(mapping_id != mapping['id'] for mapping_id in existing_candidates):
                fail(409, '같은 장소·날짜의 후보는 하나의 승인 구도·ROI 매핑을 사용해야 합니다.')

            from sqlalchemy import and_
            occupied_slot = c.execute(select(candidates.c.id).select_from(
                candidates.join(daily_records, and_(
                    candidates.c.site_id == daily_records.c.site_id,
                    candidates.c.daily_record_id == daily_records.c.id))).where(
                candidates.c.site_id == site['id'],
                candidates.c.capture_slot == capture_slot,
                daily_records.c.observation_date == observation_date)).first()
            if occupied_slot:
                fail(409, '매장당 시간대별 사진 한 장 제한에 도달했습니다.')

            candidate_row = {
                'id': payload.id, 'site_id': site['id'], 'daily_record_id': daily['id'],
                'photo_file_id': intake_photo['id'], 'captured_at': payload.captured_at,
                'view_key': payload.view_key, 'mapping_id': mapping['id'],
                'model_version_id': mapping['model_version_id'],
                'mapping_version': payload.mapping_version,
                'model_fingerprint': mapping['model_fingerprint'],
                'roi_fingerprint': mapping['roi_fingerprint'],
                'quality_policy_version': mapping['quality_policy_version'],
                'source_sha256': photo['sha256'],
                'capture_slot': capture_slot,
                'request_id': payload.id, 'request_digest': request_digest,
                'input_fingerprint': input_fingerprint, 'status': 'queued',
                'quality_summary': ({'mapping_config_digest': mapping_config_digest(mapping)}
                    if all(t.get('measurement_scope') == 'semantic_detected_surface_union' for t in target_map)
                    else None),
                'attempt_count': 0, 'created_at': service.clock(),
            }
            c.execute(insert(candidates).values(**candidate_row))
            return public_result(daily, candidate_row, observation_date)

    @router.get('/daily-records', summary='일정·현지 날짜별 비전 처리 목록 조회')
    def list_daily_records(site_code: str, schedule_id: UUID,
                          date_from: date, date_to: date,
                          location_id: UUID | None = None,
                          task_id: UUID | None = None,
                          limit: int = Query(default=50, ge=1, le=100),
                          offset: int = Query(default=0, ge=0),
                          actor=Depends(identity)):
        if date_to < date_from or (date_to - date_from).days > 30:
            fail(422, '조회 기간은 순서가 맞는 최대 31일이어야 합니다.')
        with service.engine.connect() as c:
            ctx = service.scope(c, site_code, actor, schedule_id,
                                task_id=task_id,
                                roles={'vision', 'hq', 'field', 'viewer'})
            daily_table = service.table('daily_records')
            filters = [daily_table.c.site_id == ctx['site']['id'],
                       daily_table.c.schedule_id == schedule_id,
                       daily_table.c.observation_date >= date_from,
                       daily_table.c.observation_date <= date_to]
            if location_id is not None:
                filters.append(daily_table.c.location_id == location_id)
            task_targets = {}
            if task_id is not None:
                mapping_table = service.table('vision_location_mappings')
                mapping_rows = c.execute(select(mapping_table.c.id, mapping_table.c.location_id,
                                                mapping_table.c.target_map).where(
                    mapping_table.c.site_id == ctx['site']['id'],
                    mapping_table.c.schedule_id == schedule_id,
                    mapping_table.c.status == 'approved')).mappings().all()
                locations = set()
                for mapping in mapping_rows:
                    targets = mapping['target_map'] or []
                    matching = [target for target in targets
                                if target.get('task_id') == str(task_id)]
                    if matching:
                        locations.add(mapping['location_id'])
                        task_targets[mapping['location_id']] = matching
                surface_mappings = {}
                surface = ctx['task'].get('surface_type')
                if ctx['task'].get('processing_route') == 'ai' and surface in {'wall', 'ceiling', 'floor'}:
                    for mapping in mapping_rows:
                        targets = mapping['target_map'] or []
                        if (targets and all(target.get('task_id') is None and
                                target.get('measurement_scope') == 'semantic_detected_surface_union'
                                for target in targets) and
                                any(target.get('surface_type') == surface for target in targets)):
                            surface_mappings[mapping['id']] = mapping['location_id']
                surface_daily_ids = set()
                if surface_mappings:
                    surface_days = c.execute(select(daily_table).where(*filters,
                        daily_table.c.location_id.in_(set(surface_mappings.values())))).mappings().all()
                    candidate_table = service.table('vision_photo_candidates')
                    context_candidates = c.execute(select(candidate_table).where(
                        candidate_table.c.site_id == ctx['site']['id'],
                        candidate_table.c.daily_record_id.in_([day['id'] for day in surface_days])
                    )).mappings().all()
                    for day in surface_days:
                        candidates = [row for row in context_candidates if row['daily_record_id'] == day['id']]
                        display = next((row for row in candidates if row['id'] == day['selected_candidate_id']), None)
                        display = display or _provisional_candidate(day, candidates, set(surface_mappings))
                        quality = (display or {}).get('quality_summary') or {}
                        if (display and surface_mappings.get(display['mapping_id']) == day['location_id'] and
                                quality.get('mapping_role') == 'surface_context' and
                                quality.get('measurement_scope') == 'semantic_detected_surface_union' and
                                any(isinstance(item, dict) and item.get('task_id') == str(task_id) and
                                    item.get('surface_type') == surface and
                                    item.get('mapping_role') == 'surface_context' and
                                    item.get('is_task_progress') is False
                                    for item in quality.get('related_task_context', []))):
                            surface_daily_ids.add(day['id'])
                if not locations and not surface_daily_ids:
                    return {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
                filters.append(or_(daily_table.c.location_id.in_(locations),
                                   daily_table.c.id.in_(surface_daily_ids)))
            total = c.execute(select(func.count()).select_from(daily_table).where(*filters)).scalar_one()
            daily_rows = c.execute(select(daily_table).where(*filters).order_by(
                daily_table.c.observation_date.desc(), daily_table.c.id.asc()
            ).limit(limit).offset(offset)).mappings().all()
            if not daily_rows:
                return {'items': [], 'total': total, 'limit': limit, 'offset': offset}

            candidate_table = service.table('vision_photo_candidates')
            daily_ids = [row['id'] for row in daily_rows]
            candidate_rows = c.execute(select(candidate_table).where(
                candidate_table.c.site_id == ctx['site']['id'],
                candidate_table.c.daily_record_id.in_(daily_ids)
            ).order_by(candidate_table.c.created_at, candidate_table.c.id)).mappings().all()
            by_daily = {}
            for candidate in candidate_rows:
                by_daily.setdefault(candidate['daily_record_id'], []).append(candidate)

            mapping_ids = {row['mapping_id'] for row in candidate_rows if row['mapping_id']}
            approved_mapping_ids = set()
            if mapping_ids:
                mapping_table = service.table('vision_location_mappings')
                mapping_rows = c.execute(select(mapping_table.c.id).where(
                    mapping_table.c.site_id == ctx['site']['id'],
                    mapping_table.c.id.in_(mapping_ids),
                    mapping_table.c.status == 'approved')).scalars().all()
                approved_mapping_ids = set(mapping_rows)

            items = []
            for daily in daily_rows:
                candidates = by_daily.get(daily['id'], [])
                selected = next((row for row in candidates
                                 if row['id'] == daily['selected_candidate_id']), None)
                provisional = (_provisional_candidate(daily, candidates, approved_mapping_ids)
                               if selected is None else None)
                display_candidate = selected or provisional
                official = bool(selected and daily['selection_state'] == 'finalized')
                successful_count = sum(row['status'] == 'succeeded' for row in candidates)
                state = daily['selection_state']
                phase = ('official' if official else 'recommendation' if selected else
                         'no_representative' if state == 'held' else
                         'provisional' if state == 'collecting' else 'pending')
                result_id = daily['result_file_id'] if official else (
                    display_candidate['result_file_id'] if display_candidate else None)
                photo_id = (display_candidate['photo_file_id'] if display_candidate else
                            daily['photo_file_id'] if state == 'legacy' else None)
                counts = {value: sum(row['status'] == value for row in candidates)
                          for value in ('queued', 'processing', 'succeeded', 'failed', 'late')}
                quality = ((display_candidate['quality_summary'] or {})
                           if display_candidate else {})
                has_eligible_candidate = any(
                    row['status'] == 'succeeded' and isinstance(row['quality_summary'], dict) and
                    row['quality_summary'].get('eligible') is True for row in candidates)
                hold_reason = (None if official else
                    'site_accuracy_not_approved' if display_candidate else
                    'no_successful_inference' if state == 'held' and not successful_count else
                    'mapping_changed' if has_eligible_candidate else
                    'quality_thresholds_not_met' if state == 'held' or successful_count else None)
                items.append({
                    'daily_record_id': str(daily['id']),
                    'schedule_id': str(daily['schedule_id']),
                    'location_id': str(daily['location_id']),
                    'targets': task_targets.get(daily['location_id'], []),
                    'observation_date': daily['observation_date'].isoformat(),
                    'captured_at': (display_candidate['captured_at'] if display_candidate else
                                    daily['captured_at'] if state == 'legacy' else None),
                    'analyzed_at': quality.get('generated_utc') or (display_candidate['finished_at'] if display_candidate else None),
                    'status': daily['status'], 'selection_state': state,
                    'selection_version': daily['selection_version'],
                    'display_phase': phase,
                    'candidate_count': len(candidates),
                    'candidate_status_counts': counts,
                    'selected_candidate_id': str(selected['id']) if selected else None,
                    'selected_candidate_is_official': official,
                    'recommendation_candidate_id': (
                        str(display_candidate['id']) if display_candidate and not official else None),
                    'recommendation_is_provisional': provisional is not None,
                    'quality_summary': quality,
                    'target_results': quality.get('targets', []),
                    'selected_photo_download_url': (f"/api/v1/sites/{site_code}/files/{photo_id}"
                                                    if photo_id and (selected or state == 'legacy') else None),
                    'recommendation_photo_download_url': (f"/api/v1/sites/{site_code}/files/{display_candidate['photo_file_id']}"
                                                          if display_candidate and not official else None),
                    'recommendation_result_download_url': (
                        f"/api/v1/sites/{site_code}/files/{result_id}"
                        if display_candidate and not official and result_id else None),
                    'result_download_url': (f"/api/v1/sites/{site_code}/files/{daily['result_file_id']}"
                                            if official and daily['result_file_id'] else None),
                    'hold_reason': hold_reason,
                    **daily_review_projection(service, c, ctx['site']['id'], daily['id'], display_candidate, official),
                })
            return {'items': items, 'total': total, 'limit': limit, 'offset': offset}

    @router.get('/daily-records/{daily_record_id}', summary='일일 비전 처리 상태 조회')
    def get_daily(site_code: str, daily_record_id: UUID, actor=Depends(identity)):
        with service.engine.connect() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision', 'hq', 'field'})
            daily_table = service.table('daily_records')
            daily = c.execute(select(daily_table).where(
                daily_table.c.site_id == ctx['site']['id'],
                daily_table.c.id == daily_record_id)).mappings().first()
            if daily is None:
                fail(404, '이 매장의 일일 기록이 없습니다.')
            candidate_table = service.table('vision_photo_candidates')
            candidate_rows = c.execute(select(candidate_table).where(
                candidate_table.c.site_id == ctx['site']['id'],
                candidate_table.c.daily_record_id == daily_record_id)).mappings().all()
            candidates_digest = _candidate_set_digest(candidate_rows)
            selected = next((row for row in candidate_rows
                             if row['id'] == daily['selected_candidate_id']), None)
            candidate_mapping_ids = {row['mapping_id'] for row in candidate_rows
                                     if row['mapping_id']}
            approved_mapping_ids = set()
            if candidate_mapping_ids:
                mapping_table = service.table('vision_location_mappings')
                approved_mapping_ids = set(c.execute(select(mapping_table.c.id).where(
                    mapping_table.c.site_id == ctx['site']['id'],
                    mapping_table.c.id.in_(candidate_mapping_ids),
                    mapping_table.c.status == 'approved')).scalars().all())
            provisional = (_provisional_candidate(daily, candidate_rows, approved_mapping_ids)
                           if selected is None else None)
            display_candidate = selected or provisional
            quality_eligible = selected is not None
            official = quality_eligible and daily['selection_state'] == 'finalized'
            recommendation_file_id = (display_candidate['result_file_id']
                                      if display_candidate and not official else None)
            recommendation_photo_id = (display_candidate['photo_file_id']
                                       if display_candidate and not official else None)
            official_result_file_id = daily['result_file_id']
            successful_count = sum(row['status'] == 'succeeded' for row in candidate_rows)
            state = daily['selection_state']
            counts = {value: sum(row['status'] == value for row in candidate_rows)
                      for value in ('queued', 'processing', 'succeeded', 'failed', 'late')}
            quality = ((display_candidate['quality_summary'] or {})
                       if display_candidate else {})
            has_eligible_candidate = any(
                row['status'] == 'succeeded' and isinstance(row['quality_summary'], dict) and
                row['quality_summary'].get('eligible') is True for row in candidate_rows)
            hold_reason = (None if official else
                           'site_accuracy_not_approved' if display_candidate else
                           'no_successful_inference' if state == 'held' and not successful_count else
                           'mapping_changed' if has_eligible_candidate else
                           'quality_thresholds_not_met' if state == 'held' or successful_count else None)
            return {
                'daily_record_id': str(daily['id']),
                'observation_date': daily['observation_date'].isoformat(),
                'captured_at': (display_candidate['captured_at'] if display_candidate else
                                daily['captured_at'] if state == 'legacy' else None),
                'status': daily['status'],
                'selection_state': state,
                'selection_version': daily['selection_version'],
                'display_phase': ('official' if official else
                                  'recommendation' if selected else
                                  'no_representative' if state == 'held' else
                                  'provisional' if provisional else 'pending'),
                'selected_candidate_id': (str(daily['selected_candidate_id'])
                                          if daily['selected_candidate_id'] else None),
                'recommendation_candidate_id': (
                    str(display_candidate['id']) if display_candidate and not official else None),
                'recommendation_is_provisional': provisional is not None,
                'result_file_id': str(daily['result_file_id']) if daily['result_file_id'] else None,
                'result_download_url': (f"/api/v1/sites/{site_code}/files/{official_result_file_id}"
                                        if official_result_file_id else None),
                'selection_file_id': (str(daily['selection_file_id'])
                                      if daily['selection_file_id'] else None),
                'selection_download_url': (f"/api/v1/sites/{site_code}/files/{daily['selection_file_id']}"
                                           if daily['selection_file_id'] else None),
                'selected_candidate_is_quality_eligible': quality_eligible,
                'selected_candidate_is_official': official,
                'selected_photo_file_id': (str(selected['photo_file_id']) if selected else None),
                'selected_photo_download_url': (f"/api/v1/sites/{site_code}/files/{selected['photo_file_id']}"
                                                if selected else None),
                'recommendation_result_file_id': (str(recommendation_file_id)
                                                  if recommendation_file_id else None),
                'recommendation_download_url': (f"/api/v1/sites/{site_code}/files/{recommendation_file_id}"
                                                if recommendation_file_id else None),
                'recommendation_photo_file_id': (str(recommendation_photo_id)
                                                 if recommendation_photo_id else None),
                'recommendation_photo_download_url': (f"/api/v1/sites/{site_code}/files/{recommendation_photo_id}"
                                                      if recommendation_photo_id else None),
                'quality_summary': quality,
                'target_results': quality.get('targets', []),
                'hold_reason': hold_reason,
                **daily_review_projection(service, c, ctx['site']['id'], daily['id'], display_candidate, official),
                'candidate_count': len(candidate_rows),
                'candidates_digest': candidates_digest,
                'candidate_status_counts': counts,
            }

    @router.get('/daily-records/{daily_record_id}/candidates', summary='후보 상태와 순위 조회')
    def list_candidates(site_code: str, daily_record_id: UUID,
                        limit: int = Query(default=50, ge=1, le=100),
                        offset: int = Query(default=0, ge=0), actor=Depends(identity)):
        with service.engine.connect() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision', 'hq', 'field'})
            daily_table = service.table('daily_records')
            daily = c.execute(select(daily_table.c.selected_candidate_id,
                                    daily_table.c.selection_state).where(
                daily_table.c.site_id == ctx['site']['id'],
                daily_table.c.id == daily_record_id)).mappings().first()
            if daily is None:
                fail(404, '이 매장의 일일 기록이 없습니다.')
            candidate_table = service.table('vision_photo_candidates')
            rows = c.execute(select(candidate_table).where(
                candidate_table.c.site_id == ctx['site']['id'],
                candidate_table.c.daily_record_id == daily_record_id
            ).order_by(candidate_table.c.created_at, candidate_table.c.id)
                .limit(limit).offset(offset)).mappings().all()
            return {
                'items': [{
                    'candidate_id': str(row['id']),
                    'captured_at': row['captured_at'],
                    'view_key': row['view_key'],
                    'photo_file_id': str(row['photo_file_id']),
                    'photo_download_url': f"/api/v1/sites/{site_code}/files/{row['photo_file_id']}",
                    'status': row['status'],
                    'attempt_count': row['attempt_count'],
                    'rank': row['rank'],
                    'selection_reason': row['selection_reason'],
                    'manifest_sha256': row['manifest_sha256'],
                    'quality_summary': row['quality_summary'],
                    'result_file_id': (str(row['result_file_id']) if row['result_file_id'] else None),
                    'result_download_url': (f"/api/v1/sites/{site_code}/files/{row['result_file_id']}"
                                            if row['result_file_id'] else None),
                    'is_daily_recommendation': row['id'] == daily['selected_candidate_id'],
                    'is_official': (row['id'] == daily['selected_candidate_id'] and
                                    daily['selection_state'] == 'finalized'),
                } for row in rows],
                'limit': limit, 'offset': offset,
            }

    @router.get('/vision-jobs', summary='실행 가능한 비전 후보 조회')
    def vision_jobs(site_code: str, limit: int = Query(default=20, ge=1, le=100),
                    analysis_mode: Literal['surface', 'fixed_roi'] = 'fixed_roi',
                    actor=Depends(identity)):
        with service.engine.connect() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision'})
            candidates = service.table('vision_photo_candidates')
            daily_table = service.table('daily_records')
            now = service.clock()
            mode_filter = True
            if analysis_mode is not None:
                mappings = service.table('vision_location_mappings')
                scope = mappings.c.target_map[0]['measurement_scope'].as_string()
                condition = (scope == 'semantic_detected_surface_union' if analysis_mode == 'surface'
                             else or_(scope.is_(None), scope != 'semantic_detected_surface_union'))
                mode_filter = candidates.c.mapping_id.in_(select(mappings.c.id).where(
                    mappings.c.site_id == ctx['site']['id'], condition))
            rows = c.execute(select(candidates, daily_table.c.observation_date).select_from(
                candidates.join(daily_table, and_(
                    candidates.c.site_id == daily_table.c.site_id,
                    candidates.c.daily_record_id == daily_table.c.id))).where(
                candidates.c.site_id == ctx['site']['id'],
                mode_filter,
                candidates.c.attempt_count < 3,
                or_(and_(candidates.c.status.in_(['queued', 'failed']),
                         or_(candidates.c.next_attempt_at.is_(None), candidates.c.next_attempt_at <= now)),
                    and_(candidates.c.status == 'processing',
                         or_(candidates.c.claim_expires_at.is_(None), candidates.c.claim_expires_at <= now)))
            ).order_by(candidates.c.created_at, candidates.c.id).limit(limit)).mappings().all()
            local_now = _as_utc(now).astimezone(ZoneInfo(ctx['site']['timezone']))
            visible = []
            for row in rows:
                deadline = datetime.combine(row['observation_date'] + timedelta(days=1), time(1, 0),
                                            ZoneInfo(ctx['site']['timezone'])) + timedelta(hours=1)
                if local_now <= deadline:
                    visible.append({
                        'candidate_id': str(row['id']),
                        'status': 'queued' if row['status'] == 'processing' else row['status'],
                        'attempt_count': row['attempt_count'], 'created_at': row['created_at'],
                    })
            return {'items': visible, 'limit': limit}

    @router.get('/vision-daily-closures', summary='일일 비전 후보 마감 대상 조회')
    def vision_daily_closures(site_code: str, limit: int = Query(default=20, ge=1, le=100),
                              actor=Depends(identity)):
        with service.engine.connect() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision'})
            daily_table = service.table('daily_records')
            candidates = service.table('vision_photo_candidates')
            now = service.clock()
            local_now = _as_utc(now).astimezone(ZoneInfo(ctx['site']['timezone']))
            rows = c.execute(select(daily_table).where(
                daily_table.c.site_id == ctx['site']['id'],
                daily_table.c.selection_state == 'collecting'
            ).order_by(daily_table.c.observation_date, daily_table.c.id).limit(limit * 4)).mappings().all()
            items = []
            for daily in rows:
                cutoff = datetime.combine(daily['observation_date'] + timedelta(days=1), time(1, 0),
                                          ZoneInfo(ctx['site']['timezone']))
                deadline = cutoff + timedelta(hours=1)
                if local_now < cutoff:
                    continue
                candidate_rows = [dict(row) for row in c.execute(select(candidates).where(
                    candidates.c.site_id == ctx['site']['id'],
                    candidates.c.daily_record_id == daily['id']
                ).order_by(candidates.c.id)).mappings().all()]
                if not candidate_rows:
                    continue
                retryable = any(row['status'] in {'queued', 'processing'} or
                                (row['status'] == 'failed' and row['attempt_count'] < 3)
                                for row in candidate_rows)
                if retryable and local_now < deadline:
                    continue
                status_counts = {}
                for row in candidate_rows:
                    status_counts[row['status']] = status_counts.get(row['status'], 0) + 1
                items.append({
                    'daily_record_id': str(daily['id']),
                    'observation_date': daily['observation_date'].isoformat(),
                    'expected_selection_version': daily['selection_version'],
                    'candidates_digest': _candidate_set_digest(candidate_rows),
                    'candidate_counts': status_counts,
                    'deadline_reached': local_now >= deadline,
                })
                if len(items) >= limit:
                    break
            return {'items': items, 'limit': limit, 'site_code': site_code}

    @router.post('/vision-jobs/{candidate_id}/claim', summary='후보 독점 처리 lease 획득')
    def claim_job(site_code: str, candidate_id: UUID, payload: VisionClaim,
                  response: Response, actor=Depends(identity)):
        with service.engine.begin() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision'}, lock=True)
            candidates = service.table('vision_photo_candidates')
            row = c.execute(select(candidates).where(
                candidates.c.site_id == ctx['site']['id'],
                candidates.c.id == candidate_id).with_for_update()).mappings().first()
            if row is None:
                fail(404, '이 매장의 비전 후보가 없습니다.')
            row = dict(row)
            now = service.clock()
            daily_table = service.table('daily_records')
            daily = c.execute(select(daily_table).where(
                daily_table.c.site_id == ctx['site']['id'],
                daily_table.c.id == row['daily_record_id'])).mappings().first()
            if daily is None:
                fail(409, '후보의 일일 기록이 없습니다.')
            claim_deadline = datetime.combine(
                daily['observation_date'] + timedelta(days=1), time(1, 0),
                ZoneInfo(ctx['site']['timezone'])) + timedelta(hours=1)
            if _as_utc(now).astimezone(ZoneInfo(ctx['site']['timezone'])) > claim_deadline:
                response.status_code = 409
                c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                    status='failed', claim_id=None, claim_owner=None, claim_expires_at=None,
                    next_attempt_at=None, error_code='inference_window_closed', finished_at=now))
                return {'detail': '후보 처리 시간이 마감되었습니다.'}
            claim_expiry = _as_utc(row['claim_expires_at']) if row['claim_expires_at'] else None
            if row['status'] == 'processing' and claim_expiry and claim_expiry > _as_utc(now):
                if row['claim_id'] != payload.id or row['claim_owner'] != payload.worker_id:
                    fail(409, '다른 워커가 후보를 처리하고 있습니다.')
                response.status_code = 200
                return {**manifest(c, ctx, row), 'claim_id': str(payload.id),
                        'claim_expires_at': row['claim_expires_at'], 'attempt_count': row['attempt_count']}
            if row['status'] == 'succeeded' or row['status'] == 'late':
                fail(409, '이미 처리된 후보입니다.')
            if row['attempt_count'] >= 3:
                response.status_code = 409
                c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                    status='failed',
                    claim_id=None, claim_owner=None, claim_expires_at=None,
                    error_code=row['error_code'] or 'attempts_exhausted'))
                return {'detail': '후보 재시도 한도를 초과했습니다.'}
            next_attempt = _as_utc(row['next_attempt_at']) if row['next_attempt_at'] else None
            if row['status'] == 'failed' and next_attempt and next_attempt > _as_utc(now):
                fail(409, '후보 재시도 대기 시간이 남아 있습니다.')
            expiry = now + timedelta(minutes=15)
            next_attempt = row['attempt_count'] + 1
            c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                status='processing', claim_id=payload.id, claim_owner=payload.worker_id,
                claim_expires_at=expiry, attempt_count=next_attempt,
                next_attempt_at=None, error_code=None))
            row.update(status='processing', claim_id=payload.id, claim_owner=payload.worker_id,
                       claim_expires_at=expiry, attempt_count=next_attempt)
            return {**manifest(c, ctx, row), 'claim_id': str(payload.id),
                    'claim_expires_at': expiry, 'attempt_count': next_attempt}

    @router.post('/vision-jobs/{candidate_id}/result', summary='비전 결과 검증·JSON 파일 저장')
    def accept_result(site_code: str, candidate_id: UUID, payload: VisionJobResult,
                      response: Response, actor=Depends(identity)):
        payload_digest = digest(payload.model_dump(mode='json'))
        created_artifact = None
        created_surface_artifacts = []
        try:
            with service.engine.begin() as c:
                ctx = service.scope(c, site_code, actor, roles={'vision'}, lock=True)
                candidates = service.table('vision_photo_candidates')
                row = c.execute(select(candidates).where(
                    candidates.c.site_id == ctx['site']['id'],
                    candidates.c.id == candidate_id).with_for_update()).mappings().first()
                if row is None:
                    fail(404, '이 매장의 비전 후보가 없습니다.')
                row = dict(row)
                now = service.clock()
                claim_expiry = _as_utc(row['claim_expires_at']) if row['claim_expires_at'] else None
                # A closer timeout is a terminal daily-selection state, not a
                # revocation of a still-live worker lease. PostgreSQL requires
                # failed rows to have empty claim columns, so the closer saves
                # the receipt inside the server-owned quality summary instead.
                live_timeout_receipt = _live_timeout_receipt(row, payload, now)
                if row['status'] in {'succeeded', 'failed', 'late'} and not live_timeout_receipt:
                    if row['result_digest'] != payload_digest:
                        fail(409, '같은 후보에 다른 결과를 다시 등록할 수 없습니다.')
                    response.status_code = 200
                    result_file_id = row.get('result_file_id')
                    download_url = (f"/api/v1/sites/{site_code}/files/{result_file_id}"
                                    if result_file_id else None)
                    return {'candidate_id': str(candidate_id), 'status': row['status'],
                            'result_file_id': str(result_file_id) if result_file_id else None,
                            'download_url': download_url}
                if (not live_timeout_receipt and
                        (row['status'] != 'processing' or row['claim_id'] != payload.claim_id or
                         claim_expiry is None or claim_expiry <= _as_utc(now))):
                    fail(409, '유효한 후보 claim이 아닙니다.')
                if row['input_fingerprint'] != payload.input_fingerprint:
                    fail(409, '추론 입력 fingerprint가 후보와 다릅니다.')
                if payload.status == 'failed':
                    delay_minutes = min(60, 2 ** row['attempt_count'])
                    c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                        status='failed', claim_id=None, claim_owner=None, claim_expires_at=None,
                        result_digest=payload_digest, error_code=payload.error_code,
                        next_attempt_at=(now + timedelta(minutes=delay_minutes)
                                         if row['attempt_count'] < 3 else None),
                        finished_at=now))
                    return {'candidate_id': str(candidate_id), 'status': 'failed',
                            'error_code': payload.error_code}

                if payload.surface_result is not None:
                    mapping_table = service.table('vision_location_mappings')
                    mapping = c.execute(select(mapping_table).where(
                        mapping_table.c.site_id == ctx['site']['id'],
                        mapping_table.c.id == row['mapping_id'])).mappings().first()
                    daily_table = service.table('daily_records')
                    daily = c.execute(select(daily_table).where(
                        daily_table.c.site_id == ctx['site']['id'],
                        daily_table.c.id == row['daily_record_id'])).mappings().first()
                    if mapping is None or daily is None or not all(
                            item.get('measurement_scope') == 'semantic_detected_surface_union'
                            for item in mapping['target_map']):
                        fail(409, '자동 표면 결과에는 등록된 표면 분석 매핑이 필요합니다.')
                    if ((row['quality_summary'] or {}).get('mapping_config_digest') != mapping_config_digest(mapping)
                            or any(row[field] != mapping[field] for field in
                                   ('model_fingerprint', 'roi_fingerprint', 'quality_policy_version', 'mapping_version'))):
                        fail(409, '접수 이후 표면 분석 설정이 변경되었습니다.')
                    service.verify_bytes(service.file(c, ctx, row['photo_file_id'], kind='photo'))
                    deadline = datetime.combine(daily['observation_date'] + timedelta(days=1),
                        time(2, 0), ZoneInfo(ctx['site']['timezone']))
                    result_status = 'late' if _as_utc(now) > deadline or daily['selection_state'] in {'held','finalized'} else 'succeeded'
                    from project_surface_import import persist_surface_result
                    file_id, key, artifact_sha, quality = persist_surface_result(
                        service, c, ctx, daily, row, payload.surface_result,
                        _write_storage_file, created_surface_artifacts, late=result_status == 'late')
                    c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                        status=result_status, claim_id=None, claim_owner=None, claim_expires_at=None,
                        result_file_id=file_id, result_digest=payload_digest, manifest_sha256=artifact_sha,
                        quality_summary=quality, artifact_state='archived' if result_status=='late' else 'temp',
                        temp_key=None if result_status=='late' else key,
                        archive_key=key if result_status=='late' else None,
                        archive_expires_at=now+timedelta(days=14) if result_status=='late' else None,
                        finished_at=now, next_attempt_at=None))
                    return {'candidate_id': str(candidate_id), 'status': result_status,
                        'result_file_id': str(file_id), 'manifest_sha256': artifact_sha,
                        'raw_result_file_id': quality['raw_result_file_id'],
                        'raw_result_sha256': quality['raw_result_sha256'], 'quality_summary': quality,
                        'download_url': f'/api/v1/sites/{site_code}/files/{file_id}'}

                result = payload.result.model_dump(mode='json')
                if (str(result['candidate_id']) != str(candidate_id) or
                        result['source_sha256'] != row['source_sha256'] or
                        result['model_fingerprint'] != row['model_fingerprint'] or
                        result['roi_fingerprint'] != row['roi_fingerprint'] or
                        result['quality_policy_version'] != row['quality_policy_version']):
                    fail(409, '결과의 후보·원본·모델·ROI 정책 fingerprint가 일치하지 않습니다.')
                mapping_table = service.table('vision_location_mappings')
                mapping = c.execute(select(mapping_table).where(
                    mapping_table.c.site_id == ctx['site']['id'],
                    mapping_table.c.id == row['mapping_id'])).mappings().first()
                daily_table = service.table('daily_records')
                daily = c.execute(select(daily_table).where(
                    daily_table.c.site_id == ctx['site']['id'],
                    daily_table.c.id == row['daily_record_id'])).mappings().first()
                if mapping is None or daily is None:
                    fail(409, '후보의 승인 매핑 또는 일일 기록을 찾을 수 없습니다.')
                allowed_targets = {target['target_key'] for target in mapping['target_map']}
                if any(target['target_key'] not in allowed_targets for target in result['targets']):
                    fail(422, '결과에 승인 매핑 밖의 작업 대상이 포함되어 있습니다.')
                computed_targets = []
                for target in result['targets']:
                    measured = target['installed_px'] + target['not_installed_px']
                    observed_fraction = measured / target['roi_px']
                    target.update(
                        observed_fraction=observed_fraction,
                        occlusion_fraction=target['occluded_px'] / target['roi_px'],
                        installed_ratio=(target['installed_px'] / measured if measured else None),
                        roi_confirmed=True)
                    computed_targets.append(target)
                from project_vision_selection import rank_candidates
                daily_context = {
                    **row, 'site_code': site_code,
                    'location_id': str(daily['location_id']),
                    'observation_date': daily['observation_date'].isoformat(),
                    'captured_at': _as_utc(row['captured_at']),
                    'view_confirmed': True, 'targets': computed_targets,
                }
                ranked_result = rank_candidates([daily_context], sorted(allowed_targets),
                                                row['quality_policy_version'])[0]
                computed_targets = ranked_result['targets']
                quality = {
                    **ranked_result['rank_metrics'],
                    'eligible': ranked_result['eligible'],
                    'selection_reason': ranked_result['selection_reason'],
                    'targets': [{
                        'target_key': target['target_key'],
                        'installed_percent': (round(target['installed_ratio'] * 100, 2)
                                              if target.get('installed_ratio') is not None else None),
                        'quality_pass': target['quality_pass'],
                        'hold_reason': target.get('hold_reason'),
                    } for target in ranked_result['targets']],
                }
                for target in computed_targets:
                    target['status'] = 'observed' if target['quality_pass'] else 'held'
                artifact = {**result, 'targets': computed_targets, 'quality_summary': quality}
                artifact_bytes = json.dumps(artifact, sort_keys=True, separators=(',', ':'),
                                            ensure_ascii=False, allow_nan=False).encode('utf-8')
                if len(artifact_bytes) > 2 * 1024 * 1024:
                    fail(413, '비전 결과 JSON은 2MB 이하여야 합니다.')
                path, relative_path, artifact_sha, created = store_result_artifact(
                    ctx, daily, row, artifact_bytes)
                if created:
                    created_artifact = path
                file_id = uuid5(NAMESPACE_URL, f"aloha-vision-result:{ctx['site']['id']}:{candidate_id}:{artifact_sha}")
                files = service.table('files')
                existing_file = c.execute(select(files).where(files.c.id == file_id)).mappings().first()
                if existing_file:
                    if (existing_file['site_id'] != ctx['site']['id'] or
                            existing_file['relative_path'] != relative_path or
                            existing_file['sha256'] != artifact_sha):
                        fail(409, '결과 JSON 파일 ID가 다른 파일과 충돌합니다.')
                else:
                    c.execute(insert(files).values(
                        id=file_id, site_id=ctx['site']['id'], relative_path=relative_path,
                        kind='vision_result_json', size_bytes=len(artifact_bytes), sha256=artifact_sha,
                        status='ready', visibility='internal', uploaded_by=ctx['user_id'], created_at=now))
                summary = quality
                local_now = _as_utc(now).astimezone(ZoneInfo(ctx['site']['timezone']))
                result_cutoff = datetime.combine(
                    daily['observation_date'] + timedelta(days=1), time(1, 0),
                    ZoneInfo(ctx['site']['timezone'])) + timedelta(hours=1)
                result_status = 'late' if local_now > result_cutoff else 'succeeded'
                c.execute(update(candidates).where(candidates.c.id == candidate_id).values(
                    status=result_status, claim_id=None, claim_owner=None, claim_expires_at=None,
                    result_file_id=file_id, result_digest=payload_digest,
                    manifest_sha256=artifact_sha, quality_summary=summary,
                    artifact_state='temp', temp_key=relative_path,
                    finished_at=now, next_attempt_at=None))
                service.verify_bytes({**dict(existing_file or {}), 'relative_path': relative_path,
                                      'size_bytes': len(artifact_bytes), 'sha256': artifact_sha})
                return {'candidate_id': str(candidate_id), 'status': result_status,
                        'result_file_id': str(file_id), 'download_url':
                            f'/api/v1/sites/{site_code}/files/{file_id}',
                        'manifest_sha256': artifact_sha, 'quality_summary': summary}
        except BaseException:
            for path in created_surface_artifacts:
                path.unlink(missing_ok=True)
            if created_artifact is not None:
                created_artifact.unlink(missing_ok=True)
            raise

    @router.post('/daily-records/{daily_record_id}/finalize', summary='대표 후보 확정·작업 관측 등록')
    def finalize_daily(site_code: str, daily_record_id: UUID, payload: DailyFinalize,
                       response: Response, background_tasks: BackgroundTasks, actor=Depends(identity)):
        cleanup_paths = []
        output = None
        with service.engine.begin() as c:
            ctx = service.scope(c, site_code, actor, roles={'vision'}, lock=True)
            daily_table = service.table('daily_records')
            daily = c.execute(select(daily_table).where(
                daily_table.c.site_id == ctx['site']['id'],
                daily_table.c.id == daily_record_id).with_for_update()).mappings().first()
            if daily is None:
                fail(404, '이 매장의 일일 기록이 없습니다.')
            daily = dict(daily)
            candidates_table = service.table('vision_photo_candidates')
            candidate_rows = [dict(row) for row in c.execute(select(candidates_table).where(
                candidates_table.c.site_id == ctx['site']['id'],
                candidates_table.c.daily_record_id == daily_record_id
            ).order_by(candidates_table.c.id).with_for_update()).mappings().all()]
            if not candidate_rows:
                fail(409, '마감할 비전 후보가 없습니다.')
            current_digest = _candidate_set_digest(candidate_rows)
            if daily['selection_state'] in {'finalized', 'held'}:
                if (daily['finalize_request_id'] != payload.id or
                        daily['selection_digest'] != payload.candidates_digest):
                    fail(409, '이미 확정된 후보 집합은 다른 요청으로 변경할 수 없습니다.')
                response.status_code = 200
                count = c.execute(select(service.table('task_observations').c.id).where(
                    service.table('task_observations').c.daily_record_id == daily_record_id)).all()
                selected_candidate = (c.execute(select(candidates_table).where(
                    candidates_table.c.id == daily['selected_candidate_id'])).mappings().first()
                    if daily['selected_candidate_id'] else None)
                quality_eligible = selected_candidate is not None
                official = quality_eligible and daily['selection_state'] == 'finalized'
                recommendation_file_id = (selected_candidate['result_file_id']
                                          if quality_eligible and not official else None)
                recommendation_photo_id = (selected_candidate['photo_file_id']
                                           if quality_eligible and not official else None)
                return {
                    'daily_record_id': str(daily_record_id), 'status': daily['status'],
                    'selection_state': daily['selection_state'],
                    'selection_version': daily['selection_version'],
                    'selected_candidate_id': (str(daily['selected_candidate_id'])
                                              if daily['selected_candidate_id'] else None),
                    'selected_candidate_is_quality_eligible': quality_eligible,
                    'selected_candidate_is_official': official,
                    'target_results': ((selected_candidate['quality_summary'] or {}).get('targets', [])
                                       if selected_candidate else []),
                    'recommendation_photo_file_id': (str(recommendation_photo_id)
                                                     if recommendation_photo_id else None),
                    'recommendation_photo_download_url': (
                        f"/api/v1/sites/{site_code}/files/{recommendation_photo_id}"
                        if recommendation_photo_id else None),
                    'result_file_id': str(daily['result_file_id']) if daily['result_file_id'] else None,
                    'result_download_url': (f"/api/v1/sites/{site_code}/files/{daily['result_file_id']}"
                                            if daily['result_file_id'] else None),
                    'recommendation_result_file_id': (str(recommendation_file_id)
                                                      if recommendation_file_id else None),
                    'recommendation_download_url': (
                        f"/api/v1/sites/{site_code}/files/{recommendation_file_id}"
                        if recommendation_file_id else None),
                    'hold_reason': (None if official else
                                    'site_accuracy_not_approved' if quality_eligible else
                                    'quality_thresholds_not_met' if any(
                                        row['status']=='succeeded' for row in candidate_rows) else
                                    'no_successful_inference'),
                    'selection_file_id': str(daily['selection_file_id']),
                    'observations_created': len(count),
                }
            if daily['selection_state'] != 'collecting':
                fail(409, '현재 일일 기록은 후보를 확정할 수 있는 상태가 아닙니다.')
            if payload.expected_selection_version != daily['selection_version']:
                fail(409, '일일 선정 버전이 변경되었습니다. 최신 상태를 다시 조회하세요.')

            now = service.clock()
            local_now = _as_utc(now).astimezone(ZoneInfo(ctx['site']['timezone']))
            cutoff = datetime.combine(daily['observation_date'] + timedelta(days=1), time(1, 0),
                                      ZoneInfo(ctx['site']['timezone']))
            deadline = cutoff + timedelta(hours=1)
            if local_now < cutoff:
                fail(409, '현지 날짜의 후보 수집 마감 전에는 대표를 확정할 수 없습니다.')
            pending = [row for row in candidate_rows if row['status'] in {'queued', 'processing'}]
            retryable_failed = [row for row in candidate_rows
                                if row['status'] == 'failed' and row['attempt_count'] < 3]
            if (pending or retryable_failed) and local_now < deadline:
                response.status_code = 409
                return {'detail': '처리 중 후보가 있습니다. 02:00 마감 대기 후 다시 시도하세요.'}
            if pending:
                for row in pending:
                    # Preserve an unexpired processing receipt so the worker
                    # can submit the already-authorized result after the
                    # daily selection is held.  Queued rows and expired
                    # processing leases have no authorization to receive a
                    # late result and are cleared normally.
                    preserve_receipt = (
                        row['status'] == 'processing' and
                        row['claim_id'] is not None and
                        row['claim_owner'] is not None and
                        row['claim_expires_at'] is not None and
                        _as_utc(row['claim_expires_at']) > _as_utc(now)
                    )
                    timeout_values = {
                        'status': 'failed', 'next_attempt_at': None,
                        'error_code': 'inference_timeout', 'finished_at': now,
                        'claim_id': None, 'claim_owner': None,
                        'claim_expires_at': None,
                    }
                    if preserve_receipt:
                        quality_summary = dict(row['quality_summary'] or {})
                        quality_summary['timeout_claim_receipt'] = {
                            'claim_id': str(row['claim_id']),
                            'claim_owner': row['claim_owner'],
                            'claim_expires_at': _as_utc(row['claim_expires_at']).isoformat(),
                            'input_fingerprint': row['input_fingerprint'],
                            'source_sha256': row['source_sha256'],
                            'model_fingerprint': row['model_fingerprint'],
                            'roi_fingerprint': row['roi_fingerprint'],
                            'quality_policy_version': row['quality_policy_version'],
                            'mapping_version': row['mapping_version'],
                        }
                        timeout_values['quality_summary'] = quality_summary
                    c.execute(update(candidates_table).where(
                        candidates_table.c.id == row['id']).values(**timeout_values))
                response.status_code = 409
                return {'detail': '처리 마감 후보를 실패로 닫았습니다. 상태를 다시 조회한 뒤 확정 요청을 재시도하세요.'}
            if current_digest != payload.candidates_digest:
                fail(409, '후보 집합이 변경되었습니다. 최신 digest로 다시 요청하세요.')

            succeeded = [row for row in candidate_rows if row['status'] == 'succeeded']
            mapping_table = service.table('vision_location_mappings')
            mapping_id = succeeded[0]['mapping_id'] if succeeded else candidate_rows[0]['mapping_id']
            mapping = c.execute(select(mapping_table).where(
                mapping_table.c.site_id == ctx['site']['id'],
                mapping_table.c.id == mapping_id).with_for_update()).mappings().first()
            if mapping is None or any(row['mapping_id'] != mapping_id for row in candidate_rows):
                fail(409, '같은 장소·날짜 후보의 승인 매핑이 일치하지 않습니다.')
            target_map = mapping['target_map']
            required_targets = sorted(target['target_key'] for target in target_map)

            if all(item.get('measurement_scope') == 'semantic_detected_surface_union' for item in target_map):
                from project_surface_selection import finalize_surface, cleanup_promoted_temp
                originals = []
                result = finalize_surface(service, c, ctx, daily, mapping, candidate_rows,
                    payload, current_digest, now, _write_storage_file, originals)
                background_tasks.add_task(cleanup_promoted_temp, service, originals)
                return result

            result_by_candidate, ranking_inputs = {}, []
            files = service.table('files')
            for candidate in succeeded:
                file_row = service.file(c, ctx, candidate['result_file_id'], kind='vision_result_json')
                path = service.verify_bytes(file_row)
                try:
                    artifact = json.loads(path.read_text(encoding='utf-8'))
                except (UnicodeError, json.JSONDecodeError):
                    fail(409, '저장된 후보 JSON을 읽을 수 없습니다.')
                if (artifact.get('candidate_id') != str(candidate['id']) or
                        artifact.get('source_sha256') != candidate['source_sha256'] or
                        candidate['manifest_sha256'] != file_row['sha256']):
                    fail(409, '후보 결과 파일과 원본 manifest hash가 일치하지 않습니다.')
                result_by_candidate[str(candidate['id'])] = (candidate, file_row, path, artifact)
                ranking_inputs.append({
                    **candidate, 'id': str(candidate['id']), 'site_code': site_code,
                    'location_id': str(daily['location_id']),
                    'observation_date': daily['observation_date'].isoformat(),
                    'captured_at': _as_utc(candidate['captured_at']), 'view_confirmed': True,
                    'targets': artifact.get('targets', []),
                })
            from project_vision_selection import rank_candidates
            ranked = rank_candidates(ranking_inputs, required_targets,
                                     mapping['quality_policy_version'])
            recommendation = next((item for item in ranked if item['eligible']), None)
            selected_id = recommendation['id'] if recommendation else None
            quality_eligible = recommendation is not None
            auto_finalize_approved = mapping_allows_auto_finalize(mapping)
            is_eligible = quality_eligible and auto_finalize_approved
            selection_version = daily['selection_version'] + 1
            selection_state = 'finalized' if is_eligible else 'held'
            selection_info = {
                'schema_version': 'vision-selection-v1',
                'daily_record_id': str(daily_record_id),
                'observation_date': daily['observation_date'].isoformat(),
                'selection_version': selection_version,
                'selection_state': selection_state,
                'policy_version': mapping['quality_policy_version'],
                'candidate_set_digest': current_digest,
                'selected_candidate_id': selected_id,
                'selected_candidate_is_official': is_eligible,
                'selected_candidate_is_quality_eligible': quality_eligible,
                'automatic_official_write_approved': auto_finalize_approved,
                'hold_reason': (None if is_eligible else
                                'no_successful_inference' if not succeeded else
                                'site_accuracy_not_approved' if quality_eligible else
                                'quality_thresholds_not_met'),
                'late_candidates': [{
                    'candidate_id': str(row['id']),
                    'manifest_sha256': row['manifest_sha256'],
                    'selection_reason': 'result_after_deadline',
                } for row in candidate_rows if row['status'] == 'late'],
                'ranking': [{
                    'candidate_id': item['id'], 'rank': item['rank'],
                    'eligible': item['eligible'], 'selection_reason': item['selection_reason'],
                    'rank_metrics': item['rank_metrics'],
                } for item in ranked],
            }
            selection_bytes = json.dumps(selection_info, sort_keys=True, separators=(',', ':'),
                                         ensure_ascii=False, allow_nan=False).encode('utf-8')
            if len(selection_bytes) > 2 * 1024 * 1024:
                fail(413, '선정 JSON은 2MB 이하여야 합니다.')
            selection_sha = hashlib.sha256(selection_bytes).hexdigest()
            version_key = f'v{selection_version}'
            base_key = '/'.join(('sites', site_code, 'vision', 'daily',
                daily['observation_date'].isoformat(), str(daily['location_id']), version_key))
            selection_key = base_key + '/selection.json'
            _, _, _ = _write_storage_file(service, selection_key, selection_bytes)
            selection_file_id = uuid5(NAMESPACE_URL,
                f'aloha-vision-selection:{daily_record_id}:{selection_version}:{selection_sha}')

            permanent_keys = {}
            for item in ranked:
                candidate_id_text = item['id']
                candidate, file_row, source_path, artifact = result_by_candidate[candidate_id_text]
                chosen = candidate_id_text == selected_id
                target_key = (base_key + '/vision_result.json' if is_eligible and chosen else
                    '/'.join(('sites', site_code, 'vision', 'recommendations',
                        daily['observation_date'].isoformat(), str(daily['location_id']),
                        version_key, 'vision_result.json')) if chosen else
                    '/'.join(('sites', site_code, 'vision', 'archive',
                        daily['observation_date'].isoformat(), str(daily['location_id']),
                        candidate_id_text, 'vision_result.json')))
                target_path, target_sha, _ = _write_storage_file(service, target_key, source_path.read_bytes())
                if target_sha != file_row['sha256'] or hashlib.sha256(target_path.read_bytes()).hexdigest() != file_row['sha256']:
                    fail(409, '영구 후보 파일의 SHA-256 검증에 실패했습니다.')
                permanent_keys[candidate_id_text] = (target_key, chosen)
                cleanup_paths.append(source_path)

            for candidate in candidate_rows:
                if candidate['status'] != 'late' or not candidate['result_file_id']:
                    continue
                file_row = service.file(c, ctx, candidate['result_file_id'], kind='vision_result_json')
                source_path = service.verify_bytes(file_row)
                target_key = '/'.join(('sites', site_code, 'vision', 'archive',
                    daily['observation_date'].isoformat(), str(daily['location_id']),
                    str(candidate['id']), 'vision_result.json'))
                target_path, target_sha, _ = _write_storage_file(service, target_key, source_path.read_bytes())
                if target_sha != file_row['sha256'] or hashlib.sha256(target_path.read_bytes()).hexdigest() != file_row['sha256']:
                    fail(409, '지연 후보 archive의 SHA-256 검증에 실패했습니다.')
                c.execute(update(files).where(files.c.id == candidate['result_file_id']).values(
                    relative_path=target_key))
                c.execute(update(candidates_table).where(candidates_table.c.id == candidate['id']).values(
                    artifact_state='archived', archive_key=target_key,
                    archive_expires_at=now + timedelta(days=14), temp_key=None,
                    selection_reason='result_after_deadline'))
                cleanup_paths.append(source_path)

            selected_candidate = result_by_candidate[selected_id][0] if selected_id else None
            selected_artifact = result_by_candidate[selected_id][3] if selected_id else {}
            existing_selection = c.execute(select(files).where(files.c.id == selection_file_id)).mappings().first()
            if existing_selection:
                if existing_selection['sha256'] != selection_sha or existing_selection['relative_path'] != selection_key:
                    fail(409, '선정 JSON 파일 ID가 충돌했습니다.')
            else:
                c.execute(insert(files).values(
                    id=selection_file_id, site_id=ctx['site']['id'], relative_path=selection_key,
                    kind='vision_selection_json', size_bytes=len(selection_bytes), sha256=selection_sha,
                    status='ready', visibility='internal', uploaded_by=ctx['user_id'], created_at=now))
            service.verify_bytes({'relative_path': selection_key, 'size_bytes': len(selection_bytes), 'sha256': selection_sha})

            for item in ranked:
                candidate_id_text = item['id']
                candidate = result_by_candidate[candidate_id_text][0]
                target_key, chosen = permanent_keys[candidate_id_text]
                c.execute(update(files).where(files.c.id == candidate['result_file_id']).values(
                    relative_path=target_key))
                c.execute(update(candidates_table).where(candidates_table.c.id == candidate['id']).values(
                    rank=item['rank'], selection_reason=item['selection_reason'],
                    artifact_state='selected' if chosen else 'archived', archive_key=target_key,
                    archive_expires_at=None if chosen else now + timedelta(days=14), temp_key=None))

            daily_values = {
                'status': 'completed', 'selection_state': selection_state,
                'selection_version': selection_version,
                'selected_candidate_id': selected_candidate['id'] if selected_candidate else None,
                'selection_file_id': selection_file_id, 'selection_policy_version': mapping['quality_policy_version'],
                'finalize_request_id': payload.id, 'selection_digest': current_digest,
                'finalized_at': now,
                'result_file_id': selected_candidate['result_file_id'] if is_eligible else None,
                'model_version_id': selected_candidate['model_version_id'] if is_eligible else None,
            }
            if quality_eligible:
                daily_values['photo_file_id'] = selected_candidate['photo_file_id']
                daily_values['captured_at'] = selected_candidate['captured_at']
            else:
                # A terminal held record with no quality-eligible candidate has
                # no representative photo. Clear the intake photo pointer too.
                daily_values['photo_file_id'] = None
                daily_values['captured_at'] = None
            c.execute(update(daily_table).where(daily_table.c.id == daily_record_id).values(**daily_values))

            observations_created = 0
            if is_eligible:
                observations = service.table('task_observations')
                measured = {target['target_key']: target
                            for target in selected_artifact.get('targets', [])}
                for target_map_item in target_map:
                    target_key = target_map_item['target_key']
                    target_result = measured.get(target_key)
                    observed = bool(target_result and target_result.get('quality_pass') and
                                    target_result.get('installed_ratio') is not None)
                    observation_id = uuid5(NAMESPACE_URL,
                        f'aloha-observation:{daily_record_id}:{selection_version}:{target_key}:{mapping["view_key"]}')
                    c.execute(insert(observations).values(
                        id=observation_id, site_id=ctx['site']['id'], schedule_id=daily['schedule_id'],
                        task_id=UUID(str(target_map_item['task_id'])), daily_record_id=daily_record_id,
                        target_key=target_key, view_key=mapping['view_key'], revision=selection_version,
                        installed_ratio=(target_result['installed_ratio'] if observed else None),
                        status='observed' if observed else 'held',
                        hold_reason=(None if observed else (target_result or {}).get('hold_reason')
                                     or 'target_not_observed'), overlay_file_id=None, created_at=now))
                    observations_created += 1
            output = {
                'daily_record_id': str(daily_record_id), 'status': 'completed',
                'selection_state': selection_state, 'selection_version': selection_version,
                'selected_candidate_id': selected_id, 'selected_candidate_is_official': is_eligible,
                'selected_candidate_is_quality_eligible': quality_eligible,
                'automatic_official_write_approved': auto_finalize_approved,
                'hold_reason': (None if is_eligible else
                                'no_successful_inference' if not succeeded else
                                'site_accuracy_not_approved' if quality_eligible else
                                'quality_thresholds_not_met'),
                'result_file_id': str(selected_candidate['result_file_id']) if is_eligible else None,
                'result_download_url': (
                    f"/api/v1/sites/{site_code}/files/{selected_candidate['result_file_id']}"
                    if is_eligible else None),
                'recommendation_result_file_id': (
                    str(selected_candidate['result_file_id']) if quality_eligible and not is_eligible else None),
                'recommendation_download_url': (
                    f"/api/v1/sites/{site_code}/files/{selected_candidate['result_file_id']}"
                    if quality_eligible and not is_eligible else None),
                'recommendation_photo_file_id': (
                    str(selected_candidate['photo_file_id']) if quality_eligible and not is_eligible else None),
                'recommendation_photo_download_url': (
                    f"/api/v1/sites/{site_code}/files/{selected_candidate['photo_file_id']}"
                    if quality_eligible and not is_eligible else None),
                'selection_file_id': str(selection_file_id), 'selection_digest': current_digest,
                'observations_created': observations_created, 'archive_retention_days': 14,
            }
        for source_path in cleanup_paths:
            source_path.unlink(missing_ok=True)
        return output

    return router
