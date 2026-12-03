"""HQ-created stores use existing membership and storage rules."""
import json
from uuid import UUID
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request, Response, Query
from fastapi.security import HTTPBearer
from pydantic import Field, model_validator
from sqlalchemy import insert, select
from project_models import Input
from project_service import fail, digest


class NewSite(Input):
    id: UUID
    code: str = Field(default='',max_length=64,pattern=r'^([a-z0-9][a-z0-9_-]{1,63})?$')
    name: str = Field(min_length=1,max_length=120)
    country: str = Field(min_length=1,max_length=100)
    city: str = Field(min_length=1,max_length=100)
    timezone: str = Field(min_length=1,max_length=100)
    latitude: float = Field(ge=-90,le=90)
    longitude: float = Field(ge=-180,le=180)
    camera_url: str = Field(default='',max_length=1000)

    @model_validator(mode='after')
    def valid(self):
        try:ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError,ValueError):raise ValueError('유효한 현지 시간대를 입력하세요.') from None
        if self.camera_url:
            try:
                url=urlsplit(self.camera_url)
                if url.scheme not in {'http','https'} or not url.hostname or url.username or url.password:
                    raise ValueError()
                if url.query or url.fragment:raise ValueError()
            except ValueError:raise ValueError('로그인 정보·쿼리·토큰이 없는 카메라 웹 주소를 입력하세요.') from None
        return self


def create_router(s):
    router=APIRouter(prefix='/api/v1',tags=['매장 등록'])
    def identity(request:Request,credentials=Depends(HTTPBearer(auto_error=False,scheme_name='ProjectBearer'))):
        return s.authenticate(request)

    def require_hq(c,actor):
        if actor.get('kind','user')!='user':fail(403,'본사 담당자 권한이 필요합니다.')
        m,u=s.table('site_memberships'),s.table('users')
        if not c.execute(select(m.c.site_id).join(u,u.c.id==m.c.user_id).where(m.c.user_id==UUID(actor['user_id']),
            m.c.organization_id==UUID(actor['organization_id']),m.c.role=='hq',m.c.is_active.is_(True),u.c.is_active.is_(True)).limit(1)).first():
            fail(403,'본사 담당자 권한이 필요합니다.')

    @router.get('/site-timezone',summary='매장 좌표의 현지 시간대 자동 조회')
    def timezone(latitude:float=Query(ge=-90,le=90,allow_inf_nan=False),longitude:float=Query(ge=-180,le=180,allow_inf_nan=False),actor=Depends(identity)):
        with s.engine.connect() as c:require_hq(c,actor)
        from tzfpy import get_tz
        zone=get_tz(longitude,latitude)
        if not zone:fail(422,'시간대를 찾을 수 없습니다. 위치를 확인하거나 직접 지정하세요.')
        try:ZoneInfo(zone)
        except ZoneInfoNotFoundError:fail(422,'지원하는 시간대를 직접 지정해 주세요.')
        return {'timezone':zone,'source':'coordinates'}

    @router.post('/sites',status_code=201,summary='본사 계정의 신규 매장 등록')
    def create(payload:NewSite,response:Response,actor=Depends(identity)):
        if actor.get('kind','user')!='user':fail(403,'본사 담당자만 매장을 등록할 수 있습니다.')
        sites,m,u=(s.table(n) for n in ('sites','site_memberships','users'))
        user_id,org_id=UUID(actor['user_id']),UUID(actor['organization_id'])
        code=payload.code or 'site-'+payload.id.hex[:16]
        fingerprint=digest(payload.model_dump(mode='json'))
        with s.engine.begin() as c:
            require_hq(c,actor)
            old=c.execute(select(sites).where(sites.c.id==payload.id)).mappings().first()
            if old:
                try:metadata=json.loads(old['description'] or '{}')
                except (ValueError,TypeError):metadata={}
                if metadata.get('created_by')!=str(user_id) or metadata.get('create_digest')!=fingerprint:
                    fail(409,'이미 처리되었거나 다른 내용의 등록 요청입니다.')
                response.status_code=200
                return {**dict(old),'role':'hq'}
            if c.execute(select(sites.c.id).where(sites.c.code==code)).first():fail(409,'이미 등록된 매장 코드입니다.')
            metadata={'country':payload.country,'city':payload.city,'camera_url':payload.camera_url,
                'created_by':str(user_id),'create_digest':fingerprint}
            c.execute(insert(sites).values(id=payload.id,code=code,name=payload.name,timezone=payload.timezone,
                address=payload.city+', '+payload.country,description=json.dumps(metadata,ensure_ascii=False),
                latitude=payload.latitude,longitude=payload.longitude,created_at=s.clock()))
            c.execute(insert(m).values(site_id=payload.id,user_id=user_id,organization_id=org_id,role='hq',is_active=True))
            return {**dict(c.execute(select(sites).where(sites.c.id==payload.id)).mappings().one()),'role':'hq'}
    return router
