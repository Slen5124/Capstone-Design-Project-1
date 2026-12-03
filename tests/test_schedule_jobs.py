import hashlib,json
from uuid import uuid4,UUID
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import MetaData,Table,Column,Uuid,String,Boolean,DateTime,insert,text,select,func
from test_schedule_api import app_data
from test_schedule_ingestion import pages,sample
from project_service import ProjectService
from project_schedule import create_router
from schedule_jobs import run_one,read_job,directory,write_json

@pytest.fixture
def intake(app_data,monkeypatch):
    _,engine,old,_,=app_data
    from sqlalchemy import inspect
    with engine.begin() as c:
        for name,kind in [('site_id','CHAR(32)'),('uploaded_by','CHAR(32)'),('visibility','TEXT'),('created_at','DATETIME')]:c.execute(text('ALTER TABLE files ADD COLUMN '+name+' '+kind))
    m=old['sites'].metadata
    for name,kind in [('site_id',Uuid),('uploaded_by',Uuid),('visibility',String),('created_at',DateTime(timezone=True))]:
        old['files'].append_column(Column(name,kind))
    users=Table('users',m,Column('id',Uuid,primary_key=True),Column('is_active',Boolean))
    member=Table('site_memberships',m,Column('site_id',Uuid),Column('user_id',Uuid),Column('organization_id',Uuid),Column('role',String),Column('is_active',Boolean))
    users.create(engine);member.create(engine)
    ids={k:uuid4() for k in ['hq','field','org']}
    with engine.begin() as c:
        site=c.execute(select(m.tables['sites'])).mappings().one()
        for role in ['hq','field']:
            c.execute(insert(users).values(id=ids[role],is_active=True));c.execute(insert(member).values(site_id=site['id'],user_id=ids[role],organization_id=ids['org'],role=role,is_active=True))
    import storage,schedule_jobs,schedule_api
    root=storage.ROOT
    s=ProjectService(engine,m.tables,[{'token_sha256':hashlib.sha256(role.encode()).hexdigest(),'user_id':str(ids[role]),'organization_id':str(ids['org'])} for role in ['hq','field']],root)
    def prepare(path,output):
        output.mkdir();return {'pages':pages(),'page_count':1,'pdf_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'prompt_version':'schedule-v001'}
    monkeypatch.setattr(schedule_jobs,'prepare_pdf',prepare)
    # Use the same controlled source for the worker's independent revalidation.
    monkeypatch.setattr(schedule_api,'read_pdf',lambda path:(pages(),hashlib.sha256(path.read_bytes()).hexdigest()))
    app=FastAPI();app.include_router(create_router(s))
    with TestClient(app) as client:yield client,s,m.tables

def auth(role='hq'):return {'Authorization':'Bearer '+role}
def upload(client,data=b'%PDF-1.4\nsynthetic schedule fixture\n'):
    return client.post('/api/v1/sites/example/schedule-imports?filename=plan.pdf',content=data,headers=auth()|{'X-Content-SHA256':hashlib.sha256(data).hexdigest()})

def test_upload_retry_worker_draft_review_import_and_source_retention(intake):
    c,s,t=intake;r=upload(c);assert r.status_code==202,r.text
    value=r.json();id=value['id'];path=directory(s.root,'example',id)
    assert upload(c).json()['id']==id
    run_one(s,t,path);state=read_job(path)
    assert state['status']=='needs_review' and state['row_count']==4 and state['task_count']==2
    assert {'visual_verification_missing','relationship_unresolved'}<=set(state['issues'])
    with s.engine.connect() as db:assert db.execute(select(func.count()).select_from(t['schedules'])).scalar_one()==0
    assert c.get('/api/v1/sites/example/schedule-imports/'+id+'/artifacts/draft.json',headers=auth()).status_code==200
    draft=sample();draft['pdf_sha256']=value['sha256'];body={'source_file_id':value['source_file_id'],'document_date':'2025-02-01','draft':draft}
    url='/api/v1/sites/example/schedule-imports/'+id+'/review'
    assert c.post(url,headers=auth(),json={'reviewed':False,'input':body}).status_code==422
    assert c.post(url,headers=auth('field'),json={'reviewed':True,'input':body}).status_code==403
    assert c.post(url,headers=auth(),json={'reviewed':True,'input':body}).status_code==202
    run_one(s,t,path);state=read_job(path)
    assert state['status']=='completed' and state['task_count']==2,state
    history=state['history']
    assert history[0]['action']=='uploaded'
    assert history[-1]['status']=='completed'
    assert any(e['action']=='review_submitted' for e in history)
    assert [e['sequence'] for e in history]==list(range(1,len(history)+1))
    assert all(e['at'] for e in history)
    visible=c.get('/api/v1/sites/example/schedule-imports',headers=auth()).json()['items'][0]
    assert visible['history']==history and 'actor' not in visible
    run_one(s,t,path)
    with s.engine.connect() as db:assert db.execute(select(func.count()).select_from(t['schedule_tasks'])).scalar_one()==2
    assert c.get('/api/v1/sites/example/schedule-imports/'+id+'/artifacts/original.pdf',headers=auth()).content.startswith(b'%PDF')

def test_role_checksum_review_injection_and_existing_schedule_conflict(intake):
    c,s,t=intake
    assert c.get('/api/v1/sites/example/schedule-imports',headers=auth('field')).status_code==403
    assert c.post('/api/v1/sites/example/schedule-imports?filename=plan.pdf',content=b'%PDF-x',headers=auth()|{'X-Content-SHA256':'a'*64}).status_code==422
    value=upload(c).json();path=directory(s.root,'example',value['id'])
    with s.engine.begin() as db:
        site=db.execute(select(t['sites'])).mappings().one()
        db.execute(insert(t['schedules']).values(id=uuid4(),site_id=site['id'],version='v001'))
    run_one(s,t,path);assert read_job(path)['status']=='conflict'
    assert c.get('/api/v1/sites/example/schedule-imports/'+value['id']+'/artifacts/secret.json',headers=auth()).status_code==404

def test_interrupted_job_retries_are_bounded_and_bad_review_does_not_import(intake):
    c,s,t=intake;value=upload(c).json();path=directory(s.root,'example',value['id'])
    job=read_job(path);job.update(status='processing',attempts=3);write_json(path/'job.json',job)
    run_one(s,t,path);assert read_job(path)['issues']==['retry_limit']
    draft=sample();draft['pdf_sha256']='b'*64
    assert c.post('/api/v1/sites/example/schedule-imports/'+value['id']+'/review',headers=auth(),json={'reviewed':True,'input':{'source_file_id':value['source_file_id'],'draft':draft}}).status_code==422

def test_schedule_appearing_between_check_and_import_is_not_appended(intake,monkeypatch):
    c,s,t=intake;value=upload(c).json();path=directory(s.root,'example',value['id']);run_one(s,t,path)
    draft=sample();draft['pdf_sha256']=value['sha256']
    c.post('/api/v1/sites/example/schedule-imports/'+value['id']+'/review',headers=auth(),json={'reviewed':True,'input':{'source_file_id':value['source_file_id'],'draft':draft}})
    import schedule_api
    original=schedule_api.import_verified
    def competing(request,code,version,body):
        with s.engine.begin() as db:
            site=db.execute(select(t['sites'])).mappings().one();db.execute(insert(t['schedules']).values(id=uuid4(),site_id=site['id'],version='v001'))
        return original(request,code,version,body)
    monkeypatch.setattr(schedule_api,'import_verified',competing)
    run_one(s,t,path);assert read_job(path)['status']=='conflict'
    with s.engine.connect() as db:assert db.execute(select(func.count()).select_from(t['schedule_tasks'])).scalar_one()==0
