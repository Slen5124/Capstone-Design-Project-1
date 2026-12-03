"""Site closing is explicit, scoped and reversible through a recorded request."""
from uuid import uuid4
from datetime import date
import pytest
from sqlalchemy import Boolean,Column,DateTime,Integer,JSON,MetaData,String,Table,Uuid,delete,insert,select,text,update
from test_operating_project_api import api,headers,submit,base

@pytest.fixture
def life(api):
    client,ids,engine,tables,root=api
    with engine.begin() as c:
        c.execute(text("ALTER TABLE sites ADD COLUMN lifecycle_status VARCHAR DEFAULT 'active' NOT NULL"))
        c.execute(text('ALTER TABLE sites ADD COLUMN lifecycle_revision INTEGER DEFAULT 0 NOT NULL'))
    tables['sites'].append_column(Column('lifecycle_status',String))
    tables['sites'].append_column(Column('lifecycle_revision',Integer))
    m=MetaData()
    requests=Table('site_lifecycle_requests',m,
        Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('kind',String),Column('status',String),
        Column('requester_id',Uuid),Column('organization_id',Uuid),Column('reason',String),Column('snapshot',JSON),
        Column('request_digest',String),Column('lifecycle_revision',Integer),Column('created_at',DateTime(timezone=True)),
        Column('decided_by',Uuid),Column('decided_at',DateTime(timezone=True)),Column('decision_body',String),Column('decision_digest',String))
    accounts=Table('portal_accounts',m,Column('id',Uuid,primary_key=True),Column('user_id',Uuid),
        Column('organization_id',Uuid),Column('status',String),Column('can_approve',Boolean))
    m.create_all(engine)
    with engine.begin() as c:
        c.execute(insert(accounts).values(id=uuid4(),user_id=ids['hq'],organization_id=ids['hqorg'],status='approved',can_approve=True))
    return client,ids,engine,tables,requests,accounts

def path(code='brea'):return '/api/v1/sites/'+code+'/lifecycle'
def summary(c):
    r=c.get(path(),headers=headers('hq'));assert r.status_code==200,r.text;return r.json()
def closing(c,**overrides):
    info=summary(c)
    return {'id':str(uuid4()),'summary_digest':info['summary_digest'],'confirmed':True,
            'override_confirmed':False,'reason':'종료 매장 정리',**overrides}

def test_lifecycle_does_not_infer_closed_from_dates(life):
    c,ids,e,t,*_=life
    with e.begin() as db:db.execute(update(t['schedule_tasks']).values(finish=date(2025,2,18)))
    info=summary(c)
    assert info['status']=='active' and info['eligible'] and info['period_ended']
    assert info['unfinished_tasks']==1 and info['all_tasks_confirmed'] is False
    assert next(x for x in c.get('/api/v1/sites',headers=headers('hq')).json() if x['code']=='brea')['lifecycle_status']=='active'

def test_override_requires_second_confirmation_and_reason(life):
    c,*_=life
    body=closing(c)
    assert summary(c)['eligible'] is False
    assert c.post(path()+'/close',headers=headers('hq'),json=body).status_code==409
    assert c.post(path()+'/close',headers=headers('hq'),json=body|{'override_confirmed':True,'reason':''}).status_code==422
    assert c.post(path()+'/close',headers=headers('hq'),json=body|{'confirmed':False}).status_code==422
    r=c.post(path()+'/close',headers=headers('hq'),json=body|{'override_confirmed':True})
    assert r.status_code==201,r.text
    assert summary(c)['status']=='closed'

def test_retry_conflict_and_data_preservation(life):
    c,ids,e,t,reqs,*_=life
    with e.begin() as db:db.execute(update(t['schedule_tasks']).values(finish=date(2025,2,18)))
    body=closing(c)
    before=c.get(base(ids)+'/tasks',headers=headers('hq')).json()
    assert c.post(path()+'/close',headers=headers('hq'),json=body).status_code==201
    assert c.post(path()+'/close',headers=headers('hq'),json=body).status_code==200
    assert c.post(path()+'/close',headers=headers('hq'),json=body|{'reason':'다른 사유'}).status_code==409
    assert c.get(base(ids)+'/tasks',headers=headers('hq')).json()==before
    with e.connect() as db:assert len(db.execute(select(reqs)).all())==1

def test_stale_summary_cannot_close_and_extension_is_used(life):
    c,ids,e,t,*_=life
    with e.begin() as db:db.execute(update(t['schedule_tasks']).values(finish=date(2025,2,18)))
    body=closing(c)
    with e.begin() as db:db.execute(update(t['schedule_tasks']).values(effective_finish=date(2025,3,18)))
    assert summary(c)['period_ended'] is False
    assert c.post(path()+'/close',headers=headers('hq'),json=body).status_code==409

@pytest.mark.parametrize('role',['field','viewer','vision','agent'])
def test_closing_requires_hq(life,role):
    c,*_=life
    assert c.post(path()+'/close',headers=headers(role),json=closing(c,override_confirmed=True)).status_code==403
    assert c.get(path('other'),headers=headers(role)).status_code==403

def test_restore_request_does_not_restore_until_approved(life):
    c,ids,e,t,requests,accounts=life
    assert c.post(path()+'/close',headers=headers('hq'),json=closing(c,override_confirmed=True)).status_code==201
    body={'id':str(uuid4()),'reason':'후속 작업 재개'}
    r=c.post(path()+'/restore-requests',headers=headers('field'),json=body)
    assert r.status_code==201,r.text
    assert summary(c)['status']=='closed'
    url=path()+'/restore-requests/'+body['id']+'/decision'
    decision={'outcome':'approve','body':'재개 확인'}
    assert c.post(url,headers=headers('field'),json=decision).status_code==403
    with e.begin() as db:db.execute(update(accounts).values(can_approve=False))
    assert c.post(url,headers=headers('hq'),json=decision).status_code==403
    with e.begin() as db:db.execute(update(accounts).values(can_approve=True))
    assert c.post(url,headers=headers('hq'),json=decision).status_code==200
    assert summary(c)['status']=='active'
    assert c.post(url,headers=headers('hq'),json=decision).status_code==200
    assert c.post(url,headers=headers('hq'),json={'outcome':'reject','body':'변경'}).status_code==409

def test_all_confirmed_rules(life):
    c,ids,e,t,*_=life
    data=submit(c,ids);assert data.status_code==201
    event=data.json()['id']
    r=c.post(base(ids)+'/tasks/'+str(ids['task'])+'/reviews',headers=headers('hq'),json={'id':str(uuid4()),'target_event_id':event,'outcome':'complete'})
    assert r.status_code==201,r.text
    assert summary(c)['all_tasks_confirmed'] and summary(c)['eligible']

@pytest.mark.parametrize('mode',['empty','missing_date','ends_today'])
def test_unknown_empty_or_today_is_not_expired(life,mode):
    c,ids,e,t,*_=life
    with e.begin() as db:
        if mode=='empty':db.execute(delete(t['schedule_tasks']))
        else:db.execute(update(t['schedule_tasks']).values(finish=None if mode=='missing_date' else date(2025,2,20)))
    info=summary(c)
    assert not info['eligible'] and not info['period_ended'] and not info['all_tasks_confirmed']

def test_restore_rejection_allows_new_request_and_pending_is_unique(life):
    c,*_=life
    assert c.post(path()+'/close',headers=headers('hq'),json=closing(c,override_confirmed=True)).status_code==201
    body={'id':str(uuid4()),'reason':'재개 신청'}
    assert c.post(path()+'/restore-requests',headers=headers('field'),json=body).status_code==201
    assert c.post(path()+'/restore-requests',headers=headers('field'),json=body).status_code==200
    assert c.post(path()+'/restore-requests',headers=headers('field'),json=body|{'id':str(uuid4())}).status_code==409
    url=path()+'/restore-requests/'+body['id']+'/decision'
    assert c.post(url,headers=headers('hq'),json={'outcome':'reject','body':''}).status_code==422
    assert c.post(url,headers=headers('hq'),json={'outcome':'reject','body':'사유 보완 필요'}).status_code==200
    assert summary(c)['status']=='closed' and not summary(c)['restore_pending']
    assert c.post(path()+'/restore-requests',headers=headers('field'),json=body|{'id':str(uuid4())}).status_code==201

def test_old_cycle_cannot_restore_and_active_cannot_request(life):
    c,ids,e,t,*_=life
    body={'id':str(uuid4()),'reason':'재개'}
    assert c.post(path()+'/restore-requests',headers=headers('hq'),json=body).status_code==409
    assert c.post(path()+'/close',headers=headers('hq'),json=closing(c,override_confirmed=True)).status_code==201
    assert c.post(path()+'/restore-requests',headers=headers('hq'),json=body).status_code==201
    with e.begin() as db:db.execute(update(t['sites']).where(t['sites'].c.id==ids['site']).values(lifecycle_revision=3))
    assert c.post(path()+'/restore-requests/'+body['id']+'/decision',headers=headers('hq'),json={'outcome':'approve'}).status_code==409
    assert summary(c)['status']=='closed'

def test_missing_schedule_and_authentication(life):
    c,ids,e,t,*_=life
    with e.begin() as db:db.execute(delete(t['schedules']))
    assert not summary(c)['eligible'] and summary(c)['schedule_id'] is None
    assert c.get(path()).status_code==401
    assert c.get(path('other'),headers=headers('hq')).status_code==403
    assert c.get(path(),headers=headers('vision')).status_code==403
