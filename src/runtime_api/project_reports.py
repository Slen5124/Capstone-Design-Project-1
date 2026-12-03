"""Frozen weekly report inputs and a persisted Agent job/result contract."""
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.security import HTTPBearer
from sqlalchemy import insert, select, update

from project_models import Decision, ReportClaim, ReportRequest, ReportResult
from project_service import digest, fail
from project_report_material import build_material


def create_router(s):
    router = APIRouter(prefix='/api/v1', tags=['주간 보고서·Agent 작업'])
    root = '/sites/{site_code}/schedules/{schedule_id}'

    def identity(request: Request, credentials=Depends(HTTPBearer(auto_error=False, scheme_name="ProjectBearer"))):
        return s.authenticate(request)

    def material(c, ctx, start, schedule_basis='period_end'):
        return build_material(s, c, ctx, start, schedule_basis=schedule_basis)

    def find(c, site_code, report_id, actor, roles):
        ctx = s.scope(c, site_code, actor, roles=roles, lock=True)
        t = s.table('agent_reports')
        row = c.execute(select(t).where(t.c.id == report_id, t.c.site_id == ctx['site']['id'])).mappings().first()
        if not row:
            fail(404, '보고서 작업을 찾을 수 없습니다.')
        ctx = s.scope(c, site_code, actor, row['schedule_id'], roles=roles)
        return ctx, dict(row)

    def public(row):
        provenance = row['provenance']
        lease = provenance.get('claim') or {}
        processing = row['status'] == 'pending' and lease.get('expires_at') and datetime.fromisoformat(lease['expires_at']) > s.clock()
        return {k: row[k] for k in ('id', 'schedule_id', 'period_start', 'period_finish', 'revision',
                                    'status', 'report_file_id', 'generated_at', 'approved_at')} | {
            'input_digest': provenance['input_digest'], 'mode': provenance.get('mode', 'final' if provenance.get('input', {}).get('ready_for_final') else 'draft'),
            'generation_state': 'ready' if row['report_file_id'] else 'failed' if row['status'] == 'failed' else 'processing' if processing else 'queued',
            **({'schedule_basis': provenance['input']['schedule_basis']}
               if 'schedule_basis' in provenance.get('input', {}) else {})}

    @router.get(root + '/report-input', summary='이번 주 비교·다음 주 작업과 보고서 준비 상태')
    def inputs(site_code: str, schedule_id: UUID, week_start: str, schedule_basis: str = 'period_end', actor=Depends(identity)):
        from datetime import date
        try:
            day = date.fromisoformat(week_start)
        except ValueError:
            fail(422, '날짜는 YYYY-MM-DD 형식으로 입력하세요.')
        with s.engine.connect() as c:
            ctx = s.scope(c, site_code, actor, schedule_id, roles={'field', 'hq', 'viewer'})
            data = material(c, ctx, day, schedule_basis)
            return {**data, 'input_digest': digest(data)}

    @router.post(root + '/reports', status_code=201, summary='주간 보고서 생성 작업 접수·입력 고정')
    def create(site_code: str, schedule_id: UUID, payload: ReportRequest, response: Response, actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx = s.scope(c, site_code, actor, schedule_id, roles={'hq'}, lock=True)
            t = s.table('agent_reports')
            existing = c.execute(select(t).where(t.c.id == payload.id)).mappings().first()
            if existing:
                if (existing['site_id'] != ctx['site']['id'] or existing['schedule_id'] != schedule_id or
                        existing['period_start'] != payload.week_start or
                        existing['provenance'].get('mode', 'draft') != payload.mode or
                        existing['provenance'].get('input', {}).get('schedule_basis', 'period_end') != payload.schedule_basis or
                        existing['provenance'].get('requested_by') != str(ctx['user_id'])):
                    fail(409, '같은 보고서 ID의 요청이 다릅니다.')
                response.status_code = 200
                return public(existing)
            previous = c.execute(select(t.c.revision).where(t.c.schedule_id == schedule_id,
                t.c.period_start == payload.week_start).order_by(t.c.revision.desc())).scalar()
            frozen = material(c, ctx, payload.week_start, payload.schedule_basis)
            if payload.mode == 'final' and not frozen['ready_for_final']:
                fail(409, '필수 사진·작업 자료가 부족해 최종 보고서를 생성할 수 없습니다.')
            explicit_mode = 'mode' in payload.model_fields_set
            if explicit_mode:
                frozen['generation_mode'] = payload.mode
            row = dict(id=payload.id, site_id=ctx['site']['id'], schedule_id=schedule_id,
                period_start=payload.week_start, period_finish=payload.week_start + timedelta(days=6),
                revision=(previous or 0) + 1, status='pending', generated_at=s.clock(),
                report_file_id=None, approved_by=None, approved_at=None,
                provenance={'kind': 'project_api_report', 'input': frozen, 'input_digest': digest(frozen),
                            **({'mode': payload.mode} if explicit_mode else {}),
                            'requested_by': str(ctx['user_id'])})
            c.execute(insert(t).values(**row))
            return public(row)

    @router.get(root + '/reports', summary='주차별 생성 보고서와 최신 자료 변경 여부')
    def list_reports(site_code: str, schedule_id: UUID, limit: int = Query(100, ge=1, le=500),
                     offset: int = Query(0, ge=0), actor=Depends(identity)):
        with s.engine.connect() as c:
            ctx = s.scope(c, site_code, actor, schedule_id, roles={'field', 'hq', 'viewer'})
            t = s.table('agent_reports')
            rows = c.execute(select(t).where(t.c.site_id == ctx['site']['id'], t.c.schedule_id == schedule_id)
                .order_by(t.c.period_start.desc(), t.c.revision.desc()).limit(limit).offset(offset)).mappings()
            current_digests, items = {}, []
            for row in rows:
                if row['provenance'].get('kind') != 'project_api_report':
                    continue
                mode = row['provenance'].get('mode')
                basis = row['provenance'].get('input', {}).get('schedule_basis', 'period_end')
                period = (row['period_start'], mode, basis)
                if period not in current_digests:
                    current = material(c, ctx, row['period_start'], basis)
                    if mode is not None:
                        current['generation_mode'] = mode
                    current_digests[period] = digest(current)
                items.append(public(row) | {'stale': current_digests[period] != row['provenance']['input_digest']})
            return {'items': items}

    @router.get('/sites/{site_code}/report-jobs', summary='Agent가 가져갈 생성 대기 작업')
    def jobs(site_code: str, limit: int = Query(20, ge=1, le=100), actor=Depends(identity)):
        with s.engine.connect() as c:
            ctx = s.scope(c, site_code, actor, roles={'agent'})
            t = s.table('agent_reports')
            rows = c.execute(select(t).where(t.c.site_id == ctx['site']['id'], t.c.status == 'pending')
                .order_by(t.c.generated_at).limit(limit)).mappings()
            return {'items': [public(r) for r in rows if r['provenance'].get('kind') == 'project_api_report']}

    @router.get('/sites/{site_code}/report-jobs/{report_id}/input', summary='Agent 전용 고정 입력과 근거 자료')
    def job_input(site_code: str, report_id: UUID, actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx, row = find(c, site_code, report_id, actor, {'agent'})
            if row['provenance'].get('kind') != 'project_api_report':
                fail(409, '이 API에서 생성한 보고서 작업이 아닙니다.')
            return {**row['provenance']['input'], 'input_digest': row['provenance']['input_digest']}

    @router.post('/sites/{site_code}/report-jobs/{report_id}/claim', summary='Agent 작업 15분 점유·중복 실행 방지')
    def claim(site_code: str, report_id: UUID, payload: ReportClaim, actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx, row = find(c, site_code, report_id, actor, {'agent'})
            if row['status'] != 'pending' or row['provenance'].get('kind') != 'project_api_report':
                fail(409, '실행 가능한 보고서 작업이 아닙니다.')
            provenance = dict(row['provenance'])
            lease = provenance.get('claim')
            owner = digest(actor['token_sha256'])
            if lease and datetime.fromisoformat(lease['expires_at']) > s.clock():
                if lease['id'] == str(payload.id) and lease['owner'] == owner:
                    return {'claim_id': payload.id, 'expires_at': lease['expires_at']}
                fail(409, '다른 실행이 이 작업을 처리하고 있습니다.')
            expires = s.clock() + timedelta(minutes=15)
            provenance['claim'] = {'id': str(payload.id), 'owner': owner, 'expires_at': expires.isoformat()}
            c.execute(update(s.table('agent_reports')).where(s.table('agent_reports').c.id == report_id)
                      .values(provenance=provenance))
            return {'claim_id': payload.id, 'expires_at': expires}

    @router.post('/sites/{site_code}/report-jobs/{report_id}/result', summary='Agent 생성 결과·실패 사유 등록')
    def result(site_code: str, report_id: UUID, payload: ReportResult, actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx, row = find(c, site_code, report_id, actor, {'agent'})
            provenance = dict(row['provenance'])
            if provenance.get('kind') != 'project_api_report' or provenance['input_digest'] != payload.input_digest:
                fail(409, '보고서 생성 입력이 일치하지 않습니다.')
            fingerprint = digest(payload.model_dump(mode='json'))
            if provenance.get('result_digest') == fingerprint:
                return public(row)
            if row['status'] != 'pending':
                fail(409, '이미 결과가 등록되었습니다. 새 생성 작업을 요청하세요.')
            lease = provenance.get('claim') or {}
            if (lease.get('id') != str(payload.claim_id) or lease.get('owner') != digest(actor['token_sha256']) or
                    datetime.fromisoformat(lease.get('expires_at', '1970-01-01T00:00:00+00:00')) <= s.clock()):
                fail(409, '유효한 작업 점유가 필요합니다. 점유 만료 시 다시 요청하세요.')
            if payload.report_file_id:
                file = s.file(c, ctx, payload.report_file_id)
                if file['kind'] not in {'report_pdf', 'report_docx'}:
                    fail(422, 'Agent가 업로드한 보고서 파일이 필요합니다.')
            provenance.update(result_digest=fingerprint, error=payload.error)
            row.update(status=payload.status, report_file_id=payload.report_file_id, provenance=provenance)
            c.execute(update(s.table('agent_reports')).where(s.table('agent_reports').c.id == report_id)
                .values(status=row['status'], report_file_id=row['report_file_id'], provenance=provenance))
            return public(row)

    @router.post('/sites/{site_code}/reports/{report_id}/decision', summary='본사 최종 보고서 승인·반려')
    def approve(site_code: str, report_id: UUID, payload: Decision, actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx, row = find(c, site_code, report_id, actor, {'hq'})
            provenance = dict(row['provenance'])
            if provenance.get('kind') != 'project_api_report':
                fail(409, '이 API에서 생성한 보고서 작업이 아닙니다.')
            fingerprint = digest(payload.model_dump(mode='json'))
            if provenance.get('decision_digest') == fingerprint and provenance.get('decided_by') == str(ctx['user_id']):
                return public(row)
            if row['status'] != 'validated':
                fail(409, 'Agent 결과 등록을 마친 보고서만 검토할 수 있습니다.')
            if payload.outcome == 'accept':
                current = material(c, ctx, row['period_start'], provenance.get('input', {}).get('schedule_basis', 'period_end'))
                if 'mode' in provenance:
                    current['generation_mode'] = provenance['mode']
                if not current['ready_for_approval'] or digest(current) != provenance['input_digest']:
                    fail(409, '미검토 작업 또는 변경된 자료가 있습니다. 검토 후 새 보고서를 생성하세요.')
                s.verify_bytes(s.file(c, ctx, row['report_file_id']))
                row.update(status='approved', approved_by=ctx['user_id'], approved_at=s.clock())
            else:
                row.update(status='failed')
            provenance.update(decision_digest=fingerprint, decided_by=str(ctx['user_id']), decision_reason=payload.body)
            c.execute(update(s.table('agent_reports')).where(s.table('agent_reports').c.id == report_id).values(
                status=row['status'], approved_by=row['approved_by'], approved_at=row['approved_at'], provenance=provenance))
            return public(row)

    return router
