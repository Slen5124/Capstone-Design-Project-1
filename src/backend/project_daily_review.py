"""Site-scoped rejection of daily evidence without manufacturing a task."""
from datetime import timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPBearer
from pydantic import Field
from sqlalchemy import insert, select

from project_models import Input
from project_service import digest, fail


class DailyEvidenceReview(Input):
    id: UUID
    candidate_id: UUID
    expected_selection_version: int = Field(strict=True, ge=0)
    raw_result_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    outcome: Literal['reject']
    body: str = Field(min_length=1, max_length=4000)


def daily_review_state(service, c, site_id, daily_id, as_of=None):
    events = service.table('task_events')
    query = select(events).where(events.c.site_id == site_id, events.c.event_type == 'workflow_state')
    if as_of is not None:
        query = query.where(events.c.occurred_at < as_of)
    rows = c.execute(query.order_by(events.c.occurred_at, events.c.id)).mappings()
    matches = [dict(row) for row in rows if row['details'].get('kind') == 'vision_daily_review'
               and row['details'].get('daily_record_id') == str(daily_id)]
    return matches[-1] if matches else None


def daily_review_projection(service, c, site_id, daily_id, candidate=None, official=False):
    review = daily_review_state(service, c, site_id, daily_id)
    quality = (candidate or {}).get('quality_summary') or {}
    rejected = review is not None
    measurements = []
    for original in quality.get('surface_measurements', []):
        item = dict(original)
        surface_quality = quality.get('surfaces', {}).get(item.get('surface'), {})
        item['raw_status'] = original.get('status')
        item['raw_held'] = original.get('held')
        item['raw_reasons'] = list(original.get('reasons') or [])
        item['held'] = bool(rejected or not official or quality.get('eligible') is not True or
                            original.get('status') != 'estimated' or surface_quality.get('held', True))
        reasons = [*item['raw_reasons'], *(surface_quality.get('reasons') or [])]
        if quality.get('eligible') is not True:
            reasons.extend(quality.get('global_reasons') or ['selection_thresholds_not_met'])
        if not rejected and not official:
            reasons.append('not_official_selection')
        if rejected:
            reasons.append('daily_evidence_rejected')
        item['reasons'] = list(dict.fromkeys(reasons))
        item['effective_installed_fraction'] = (item.get('installed_fraction')
            if official and not rejected and quality.get('eligible') is True and
               item.get('status') == 'estimated' and not surface_quality.get('held', True) else None)
        measurements.append(item)
    data = {
        'review_state': 'rejected' if rejected else 'auto_valid' if official else 'not_reviewed',
        'review_revision': review['details']['review_revision'] if review else 0,
        'review_reason': review['body'] if review else None,
        'raw_result_sha256': quality.get('raw_result_sha256') or (candidate or {}).get('manifest_sha256'),
        'surface_measurements': measurements,
        'measurement_scope': quality.get('measurement_scope'),
        'mapping_role': quality.get('mapping_role', 'unmatched'),
        'related_task_ids': quality.get('related_task_ids', []),
        'related_task_context': quality.get('related_task_context', []),
        'week_context_task_ids': quality.get('week_context_task_ids', []),
        'active_on_capture_task_ids': quality.get('active_on_capture_task_ids', []),
        'primary_task_id': quality.get('primary_task_id'),
        'effective_installed_fraction': None,
    }
    if rejected:
        data.update(selected_candidate_is_official=False, hold_reason='daily_evidence_rejected',
                    display_phase='rejected')
    return data


def create_router(service):
    router = APIRouter(prefix='/api/v1/sites/{site_code}', tags=['일일 사진 검토'])

    def identity(request: Request, credentials=Depends(HTTPBearer(auto_error=False, scheme_name='ProjectBearer'))):
        return service.authenticate(request)

    def receipt(row):
        return {'review_id': str(row['id']),
                **{k: row['details'][k] for k in ('daily_record_id', 'candidate_id', 'review_revision')},
                'review_state': 'rejected'}

    @router.post('/daily-records/{daily_record_id}/reviews', status_code=201)
    def reject(site_code: str, daily_record_id: UUID, payload: DailyEvidenceReview,
               response: Response, actor=Depends(identity)):
        fingerprint = digest(payload.model_dump(mode='json'))
        with service.engine.begin() as c:
            ctx = service.scope(c, site_code, actor, roles={'hq'}, lock=True)
            daily_table = service.table('daily_records')
            daily = c.execute(select(daily_table).where(daily_table.c.id == daily_record_id,
                daily_table.c.site_id == ctx['site']['id']).with_for_update()).mappings().first()
            if daily is None:
                fail(404, '이 매장의 일일 기록이 없습니다.')
            events = service.table('task_events')
            replay = c.execute(select(events).where(events.c.id == payload.id)).mappings().first()
            if replay:
                if (replay['site_id'] != ctx['site']['id'] or replay['actor_id'] != ctx['user_id'] or
                        replay['details'].get('daily_record_id') != str(daily_record_id) or
                        replay['details'].get('payload_digest') != fingerprint):
                    fail(409, '같은 검토 ID의 내용 또는 제출자가 다릅니다.')
                response.status_code = 200
                return receipt(replay)
            if daily_review_state(service, c, ctx['site']['id'], daily_record_id):
                fail(409, '이미 반려된 일일 기록입니다.')
            if daily['selection_version'] != payload.expected_selection_version:
                fail(409, '일일 선정 버전이 변경되었습니다.')
            candidates = service.table('vision_photo_candidates')
            rows = c.execute(select(candidates).where(candidates.c.site_id == ctx['site']['id'],
                candidates.c.daily_record_id == daily_record_id)).mappings().all()
            selected = daily['selected_candidate_id']
            if selected is None and daily['selection_state'] == 'collecting':
                eligible = [r for r in rows if r['status'] == 'succeeded'
                            and (r['quality_summary'] or {}).get('eligible') is True]
                def order(row):
                    stamp = row['captured_at']
                    stamp = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
                    return (-stamp.timestamp(), str(row['id']))
                selected = min(eligible, key=order)['id'] if eligible else None
            candidate = next((r for r in rows if r['id'] == payload.candidate_id), None)
            if candidate is None or selected != payload.candidate_id or candidate['status'] != 'succeeded':
                fail(409, '현재 추천 또는 최종 대표 사진을 다시 조회하세요.')
            raw_sha = (candidate['quality_summary'] or {}).get('raw_result_sha256') or candidate['manifest_sha256']
            if raw_sha != payload.raw_result_sha256:
                fail(409, '분석 원본이 변경되었습니다.')
            service.verify_bytes(service.file(c, ctx, candidate['result_file_id'], kind='vision_result_json'))
            row = dict(id=payload.id, site_id=ctx['site']['id'], schedule_id=daily['schedule_id'],
                task_id=None, actor_id=ctx['user_id'], event_type='workflow_state',
                occurred_at=service.clock(), body=payload.body,
                details={'kind': 'vision_daily_review', 'daily_record_id': str(daily_record_id),
                    'candidate_id': str(payload.candidate_id), 'raw_result_sha256': raw_sha,
                    'review_revision': 1, 'review_state': 'rejected', 'payload_digest': fingerprint})
            c.execute(insert(events).values(**row))
            return receipt(row)

    return router
