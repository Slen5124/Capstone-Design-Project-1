"""Explicit site list transitions; business records and memberships are preserved."""
from datetime import date
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import APIRouter,Depends,Request,Response
from fastapi.security import HTTPBearer
from fastapi.encoders import jsonable_encoder
from pydantic import Field,StrictBool,model_validator
from sqlalchemy import Boolean,Column,DateTime,Integer,JSON,MetaData,String,Table,Uuid,insert,select,update
from project_models import Input
from project_service import digest,fail


class CloseSite(Input):
    id:UUID
    summary_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    confirmed:Literal[True]
    override_confirmed:StrictBool=False
    reason:str=Field(default='',max_length=2000)

    @model_validator(mode='after')
    def check(self):
        if self.override_confirmed and not self.reason:raise ValueError('조건 밖 종료에는 사유가 필요합니다.')
        return self


class RestoreSite(Input):
    id:UUID
    reason:str=Field(min_length=1,max_length=2000)


class RestoreDecision(Input):
    outcome:Literal['approve','reject']
    body:str=Field(default='',max_length=2000)

    @model_validator(mode='after')
    def check(self):
        if self.outcome=='reject' and not self.body:raise ValueError('반려 사유가 필요합니다.')
        return self


def request_table(metadata):
    return Table('site_lifecycle_requests',metadata,
        Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('kind',String),Column('status',String),
        Column('requester_id',Uuid),Column('organization_id',Uuid),Column('reason',String),Column('snapshot',JSON),
        Column('request_digest',String),Column('lifecycle_revision',Integer),Column('created_at',DateTime(timezone=True)),
        Column('decided_by',Uuid),Column('decided_at',DateTime(timezone=True)),Column('decision_body',String),Column('decision_digest',String))


def create_router(s):
    router=APIRouter(prefix='/api/v1/sites/{site_code}/lifecycle',tags=['매장 종료·복구'])
    requests=request_table(MetaData())
    accounts=Table('portal_accounts',MetaData(),Column('user_id',Uuid),Column('organization_id',Uuid),
        Column('status',String),Column('can_approve',Boolean))

    def identity(request:Request,credentials=Depends(HTTPBearer(auto_error=False,scheme_name='ProjectBearer'))):
        actor=s.authenticate(request)
        if actor.get('kind','user')!='user':fail(403,'사용자용 매장 관리 기능입니다.')
        return actor

    def approver(c,ctx):
        return ctx['role']=='hq' and bool(c.execute(select(accounts.c.user_id).where(
            accounts.c.user_id==ctx['user_id'],accounts.c.organization_id==ctx['organization_id'],
            accounts.c.status=='approved',accounts.c.can_approve.is_(True))).first())

    def public(row):
        return {key:row[key] for key in ('id','kind','status','requester_id','reason','created_at','decided_by','decided_at','decision_body')}

    def info(c,ctx,lock=False):
        schedules,tasks,changes=(s.table(n) for n in ('schedules','schedule_tasks','change_requests'))
        query=select(schedules).where(schedules.c.site_id==ctx['site']['id']).order_by(schedules.c.created_at.desc(),schedules.c.id).limit(1)
        schedule=c.execute(query.with_for_update() if lock else query).mappings().first()
        items=[];pending=[]
        if schedule:
            query=select(tasks).where(tasks.c.schedule_id==schedule['id']).order_by(tasks.c.id)
            rows=[dict(x) for x in c.execute(query.with_for_update() if lock else query).mappings()]
            task_ctx=s.task_read_context(c,{**ctx,'schedule':dict(schedule)},rows)
            items=[s.task_data(c,{**task_ctx,'task':t}) for t in rows]
            pending=[str(x) for x in c.execute(select(changes.c.id).where(changes.c.site_id==ctx['site']['id'],
                changes.c.schedule_id==schedule['id'],changes.c.status=='pending')).scalars()]
        today=s.clock().astimezone(ZoneInfo(ctx['site']['timezone'])).date()
        ends=[str(t['planned_finish'])[:10] for t in items if t.get('planned_finish')]
        last=max(ends) if items and len(ends)==len(items) else None
        complete=sum(t['status']=='confirmed' for t in items)
        result={'site_code':ctx['site']['code'],'site_name':ctx['site']['name'],
            'status':ctx['site'].get('lifecycle_status','active'),'revision':ctx['site'].get('lifecycle_revision',0),
            'schedule_id':None if not schedule else schedule['id'],'schedule_version':None if not schedule else schedule['version'],
            'local_today':today,'planned_finish':last,'total_tasks':len(items),'confirmed_tasks':complete,
            'unfinished_tasks':len(items)-complete,'all_tasks_confirmed':bool(items) and complete==len(items),
            'period_ended':bool(last) and date.fromisoformat(last)<today,'pending_change_requests':len(pending)}
        result['eligible']=result['period_ended'] or result['all_tasks_confirmed']
        result['summary_digest']=digest({'summary':result,'pending':sorted(pending),'tasks':[
            {'id':t['id'],'status':t['status'],'start':t['planned_start'],'finish':t['planned_finish'],
             'submission':(t.get('latest_submission') or {}).get('id'),'review':(t.get('latest_review') or {}).get('id')} for t in items]})
        return result

    def retry(c,ctx,payload,kind,response):
        fingerprint=digest({'payload':payload.model_dump(mode='json'),'site_id':str(ctx['site']['id']),
            'requester_id':str(ctx['user_id']),'kind':kind})
        row=c.execute(select(requests).where(requests.c.id==payload.id)).mappings().first()
        if row:
            if row['site_id']!=ctx['site']['id'] or row['request_digest']!=fingerprint:fail(409,'이미 처리되었거나 다른 내용의 요청입니다.')
            response.status_code=200
            return public(row),fingerprint
        return None,fingerprint

    @router.get('',summary='매장 종료 조건과 종료·복구 신청 이력')
    def summary(site_code:str,actor=Depends(identity)):
        with s.engine.connect() as c:
            ctx=s.scope(c,site_code,actor,roles={'hq','field','viewer'})
            result=info(c,ctx)
            query=select(requests).where(requests.c.site_id==ctx['site']['id'])
            if ctx['role']!='hq':query=query.where(requests.c.requester_id==ctx['user_id'])
            result['requests']=[public(x) for x in c.execute(query.order_by(requests.c.created_at.desc(),requests.c.id).limit(30)).mappings()]
            result['restore_pending']=bool(c.execute(select(requests.c.id).where(requests.c.site_id==ctx['site']['id'],requests.c.kind=='restore',requests.c.status=='pending')).first())
            result['can_close']=ctx['role']=='hq'
            result['can_approve_restoration']=approver(c,ctx)
            return result

    @router.post('/close',status_code=201,summary='확인한 매장을 종료 목록으로 이동')
    def close(site_code:str,payload:CloseSite,response:Response,actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx=s.scope(c,site_code,actor,roles={'hq'},lock=True)
            old,fingerprint=retry(c,ctx,payload,'close',response)
            if old:return old
            if ctx['site']['lifecycle_status']!='active':fail(409,'이미 종료된 매장입니다. 목록을 새로고침하세요.')
            snapshot=info(c,ctx,lock=True)
            if snapshot['summary_digest']!=payload.summary_digest:fail(409,'일정 또는 작업 상태가 바뀌었습니다. 최신 종료 조건을 다시 확인하세요.')
            if not snapshot['eligible'] and not payload.override_confirmed:fail(409,'종료 조건을 충족하지 않습니다. 미완료 내역을 확인하고 한 번 더 확인해 주세요.')
            revision=ctx['site']['lifecycle_revision']+1
            c.execute(update(s.table('sites')).where(s.table('sites').c.id==ctx['site']['id']).values(lifecycle_status='closed',lifecycle_revision=revision))
            c.execute(insert(requests).values(id=payload.id,site_id=ctx['site']['id'],kind='close',status='applied',
                requester_id=ctx['user_id'],organization_id=ctx['organization_id'],reason=payload.reason,
                snapshot=jsonable_encoder(snapshot),request_digest=fingerprint,lifecycle_revision=revision,
                created_at=s.clock(),decided_by=ctx['user_id'],decided_at=s.clock(),decision_body='',decision_digest=fingerprint))
            return public(c.execute(select(requests).where(requests.c.id==payload.id)).mappings().one())

    @router.post('/restore-requests',status_code=201,summary='종료 매장의 진행 목록 복구 신청')
    def restore(site_code:str,payload:RestoreSite,response:Response,actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx=s.scope(c,site_code,actor,roles={'hq','field'},lock=True)
            old,fingerprint=retry(c,ctx,payload,'restore',response)
            if old:return old
            if ctx['site']['lifecycle_status']!='closed':fail(409,'종료된 매장만 복구 신청할 수 있습니다.')
            if c.execute(select(requests.c.id).where(requests.c.site_id==ctx['site']['id'],requests.c.kind=='restore',requests.c.status=='pending')).first():fail(409,'처리 대기 중인 복구 신청이 있습니다.')
            c.execute(insert(requests).values(id=payload.id,site_id=ctx['site']['id'],kind='restore',status='pending',
                requester_id=ctx['user_id'],organization_id=ctx['organization_id'],reason=payload.reason,snapshot={},
                request_digest=fingerprint,lifecycle_revision=ctx['site']['lifecycle_revision'],created_at=s.clock(),decision_body=''))
            return public(c.execute(select(requests).where(requests.c.id==payload.id)).mappings().one())

    @router.post('/restore-requests/{request_id}/decision',summary='중앙관리자의 매장 복구 승인·반려')
    def decide(site_code:str,request_id:UUID,payload:RestoreDecision,actor=Depends(identity)):
        with s.engine.begin() as c:
            ctx=s.scope(c,site_code,actor,roles={'hq'},lock=True)
            if not approver(c,ctx):fail(403,'해당 현장의 중앙관리자 승인 권한이 필요합니다.')
            row=c.execute(select(requests).where(requests.c.site_id==ctx['site']['id'],requests.c.id==request_id,requests.c.kind=='restore').with_for_update()).mappings().first()
            if not row:fail(404,'복구 신청을 찾을 수 없습니다.')
            fingerprint=digest({'payload':payload.model_dump(mode='json'),'decided_by':str(ctx['user_id'])})
            if row['status']!='pending':
                if row['decision_digest']==fingerprint:return public(row)
                fail(409,'이미 처리된 복구 신청입니다.')
            if payload.outcome=='approve':
                if ctx['site']['lifecycle_status']!='closed' or ctx['site']['lifecycle_revision']!=row['lifecycle_revision']:fail(409,'종료 회차가 달라 복구할 수 없습니다. 최신 상태를 확인하세요.')
                c.execute(update(s.table('sites')).where(s.table('sites').c.id==ctx['site']['id']).values(lifecycle_status='active',lifecycle_revision=ctx['site']['lifecycle_revision']+1))
            c.execute(update(requests).where(requests.c.id==request_id).values(status='approved' if payload.outcome=='approve' else 'rejected',
                decided_by=ctx['user_id'],decided_at=s.clock(),decision_body=payload.body,decision_digest=fingerprint))
            return public(c.execute(select(requests).where(requests.c.id==request_id)).mappings().one())
    return router
