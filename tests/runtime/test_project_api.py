"""HTTP contracts against canonical table names without any AWS connection."""
import hashlib
import io
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import (JSON, Boolean, CheckConstraint, Column, Date, DateTime, Integer, MetaData,
                        Numeric, String, Table, Uuid, UniqueConstraint, create_engine, insert, select, update)
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))
from project_service import SERVICE_SCOPES


def table(metadata, table_name, **columns):
    return Table(table_name, metadata, *(Column(k, v, primary_key=k=='id') for k,v in columns.items()))


@pytest.fixture
def api(tmp_path):
    from project_app import create_app
    m=MetaData()
    table(m,'sites',id=Uuid,code=String,name=String,timezone=String,address=String,description=String,latitude=Numeric,longitude=Numeric,created_at=DateTime(timezone=True))
    table(m,'organizations',id=Uuid,name=String,organization_type=String)
    table(m,'users',id=Uuid,auth_provider=String,auth_subject=String,display_name=String,is_active=Boolean)
    table(m,'site_memberships',site_id=Uuid,user_id=Uuid,organization_id=Uuid,role=String,is_active=Boolean)
    table(m,'schedules',id=Uuid,site_id=Uuid,version=String,document_date=Date,description=String,created_at=DateTime(timezone=True))
    table(m,'locations',id=Uuid,site_id=Uuid,code=String,name=String)
    table(m,'model_versions',id=Uuid,model_type=String,version=String,backbone=String)
    table(m,'schedule_tasks',id=Uuid,schedule_id=Uuid,source_task_id=String,task_name=String,display_order=Integer,start=Date,finish=Date,effective_start=Date,effective_finish=Date,surface_type=String,processing_route=String,category_codes=JSON)
    table(m,'files',id=Uuid,site_id=Uuid,relative_path=String,kind=String,size_bytes=Integer,sha256=String,status=String,visibility=String,uploaded_by=Uuid,created_at=DateTime(timezone=True))
    table(m,'task_observations',id=Uuid,site_id=Uuid,schedule_id=Uuid,task_id=Uuid,daily_record_id=Uuid,target_key=String,view_key=String,revision=Integer,installed_ratio=Numeric,status=String,hold_reason=String,overlay_file_id=Uuid,surface_type=String,roi_box=JSON,created_at=DateTime(timezone=True))
    table(m,'schedule_task_locations',site_id=Uuid,schedule_id=Uuid,task_id=Uuid,location_id=Uuid)
    Table('daily_records',m,
          Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('location_id',Uuid),
          Column('photo_file_id',Uuid),Column('observation_date',Date),Column('captured_at',DateTime(timezone=True)),
           Column('schedule_id',Uuid),Column('result_file_id',Uuid),Column('report_file_id',Uuid),
           Column('status',String),Column('selection_state',String),
          Column('model_version_id',Uuid),Column('selection_version',Integer),Column('selected_candidate_id',Uuid),
          Column('selection_file_id',Uuid),Column('selection_policy_version',String),
          Column('finalize_request_id',Uuid),Column('selection_digest',String),
          Column('finalized_at',DateTime(timezone=True)),
           UniqueConstraint('site_id','location_id','observation_date'),
           CheckConstraint("status != 'completed' OR ((selection_state IN ('finalized','held') AND selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0) OR (model_version_id IS NOT NULL AND result_file_id IS NOT NULL))"),
           CheckConstraint("selection_state NOT IN ('finalized','held') OR (selected_candidate_id IS NULL AND photo_file_id IS NULL AND captured_at IS NULL AND result_file_id IS NULL AND model_version_id IS NULL) OR (selected_candidate_id IS NOT NULL AND photo_file_id IS NOT NULL AND captured_at IS NOT NULL AND ((selection_state='held' AND result_file_id IS NULL AND model_version_id IS NULL) OR (selection_state='finalized' AND result_file_id IS NOT NULL AND model_version_id IS NOT NULL)))"))
    Table('vision_location_mappings',m,
          Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('location_id',Uuid),
          Column('schedule_id',Uuid),Column('view_key',String),Column('mapping_version',String),
          Column('model_key',String),Column('model_version_id',Uuid),Column('model_fingerprint',String),Column('roi_fingerprint',String),
          Column('quality_policy_version',String),Column('target_map',JSON),Column('status',String),
          Column('auto_finalize_enabled',Boolean),Column('auto_finalize_config_digest',String),
          Column('auto_finalize_validation_sha256',String),Column('auto_finalize_approved_by',Uuid),
          Column('auto_finalize_approved_at',DateTime(timezone=True)))
    Table('vision_photo_candidates',m,
          Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('daily_record_id',Uuid),
          Column('photo_file_id',Uuid),Column('captured_at',DateTime(timezone=True)),
          Column('view_key',String),Column('mapping_id',Uuid),Column('model_version_id',Uuid),Column('mapping_version',String),
          Column('model_fingerprint',String),Column('roi_fingerprint',String),Column('quality_policy_version',String),
          Column('source_sha256',String),Column('capture_slot',DateTime(timezone=True)),Column('request_id',Uuid),
          Column('request_digest',String),Column('input_fingerprint',String),
          Column('status',String),Column('attempt_count',Integer),Column('rank',Integer),
          Column('selection_reason',String),Column('quality_summary',JSON),Column('result_file_id',Uuid),
          Column('result_digest',String),Column('claim_id',Uuid),Column('claim_owner',String),
          Column('claim_expires_at',DateTime(timezone=True)),Column('next_attempt_at',DateTime(timezone=True)),
          Column('manifest_sha256',String),Column('error_code',String),Column('artifact_state',String),
          Column('temp_key',String),Column('archive_key',String),Column('archive_expires_at',DateTime(timezone=True)),
          Column('expired_at',DateTime(timezone=True)),
          Column('finished_at',DateTime(timezone=True)),
          Column('created_at',DateTime(timezone=True)),
          UniqueConstraint('site_id','request_id'),UniqueConstraint('site_id','input_fingerprint'),
          CheckConstraint("status != 'succeeded' OR result_file_id IS NOT NULL OR artifact_state = 'expired'"),
          CheckConstraint("(status = 'processing') = (claim_id IS NOT NULL AND claim_owner IS NOT NULL AND claim_expires_at IS NOT NULL)"),
          CheckConstraint("artifact_state != 'expired' OR (archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NOT NULL AND expired_at IS NOT NULL AND result_file_id IS NULL)"))
    table(m,'task_events',id=Uuid,site_id=Uuid,schedule_id=Uuid,task_id=Uuid,actor_id=Uuid,event_type=String,occurred_at=DateTime(timezone=True),request_id=Uuid,target_event_id=Uuid,observation_id=Uuid,body=String,details=JSON)
    table(m,'task_event_files',site_id=Uuid,event_id=Uuid,file_id=Uuid,sort_order=Integer)
    table(m,'change_requests',id=Uuid,site_id=Uuid,schedule_id=Uuid,task_id=Uuid,requester_id=Uuid,from_organization_id=Uuid,to_organization_id=Uuid,request_type=String,proposed_start=Date,proposed_finish=Date,proposed_work=String,reason=String,status=String,created_at=DateTime(timezone=True))
    table(m,'agent_reports',id=Uuid,site_id=Uuid,schedule_id=Uuid,period_start=Date,period_finish=Date,revision=Integer,status=String,report_file_id=Uuid,generated_at=DateTime(timezone=True),approved_by=Uuid,approved_at=DateTime(timezone=True),provenance=JSON)
    engine=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    m.create_all(engine)
    ids={k:uuid4() for k in ['site','other','schedule','task','hq','field','viewer','hqorg','fieldorg','photo','otherphoto','daily','location','mapping','model_version']}
    identities=[]
    for role in ['hq','field','viewer']:
        identities.append({'token_sha256':hashlib.sha256(('test-'+role).encode()).hexdigest(),'user_id':str(ids[role]),'organization_id':str(ids['hqorg' if role=='hq' else 'fieldorg'])})
    for kind in ['vision','agent']:
        identities.append({'token_sha256':hashlib.sha256(('test-'+kind).encode()).hexdigest(),
                           'kind':kind,'site_ids':[str(ids['site'])],
                           'scopes':sorted(SERVICE_SCOPES[kind])})
    now=datetime(2025,2,20,9,tzinfo=timezone.utc)
    with engine.begin() as c:
        for key,code in [('site','brea'),('other','other')]:
            c.execute(insert(m.tables['sites']).values(id=ids[key],code=code,name=code,timezone='America/Los_Angeles',created_at=now))
        for role in ['hq','field','viewer']:
            org=ids['hqorg' if role=='hq' else 'fieldorg']
            c.execute(insert(m.tables['users']).values(id=ids[role],auth_provider='local',auth_subject=role,display_name=role,is_active=True))
            c.execute(insert(m.tables['site_memberships']).values(site_id=ids['site'],user_id=ids[role],organization_id=org,role=role,is_active=True))
        for key in ['hqorg','fieldorg']:
            c.execute(insert(m.tables['organizations']).values(id=ids[key],name=key,organization_type='partner'))
        c.execute(insert(m.tables['schedules']).values(id=ids['schedule'],site_id=ids['site'],version='v001',document_date=date(2025,1,6),created_at=now))
        c.execute(insert(m.tables['locations']).values(id=ids['location'],site_id=ids['site'],code='test-room',name='테스트 매장 벽면'))
        c.execute(insert(m.tables['model_versions']).values(
            id=ids['model_version'],model_type='upernet',version='v001',backbone='DINOv2-ViT-B/14-REG'))
        c.execute(insert(m.tables['schedule_tasks']).values(id=ids['task'],schedule_id=ids['schedule'],source_task_id='45',task_name='벽체 보드 설치',display_order=1,start=date(2025,2,18),finish=date(2025,2,21),surface_type='wall',processing_route='ai',category_codes=['wall']))
        for key,site in [('photo','site'),('otherphoto','other')]:
            stored=tmp_path / f'sites/{"brea" if site=="site" else "other"}/{key}.jpg'
            stored.parent.mkdir(parents=True,exist_ok=True)
            Image.new('RGB',(10,10),'white').save(stored,format='JPEG')
            c.execute(insert(m.tables['files']).values(id=ids[key],site_id=ids[site],relative_path=f'sites/{"brea" if site=="site" else "other"}/{key}.jpg',kind='photo',status='ready',visibility='site',uploaded_by=ids['field'],size_bytes=stored.stat().st_size,sha256=hashlib.sha256(stored.read_bytes()).hexdigest()))
        c.execute(insert(m.tables['schedule_task_locations']).values(site_id=ids['site'],schedule_id=ids['schedule'],task_id=ids['task'],location_id=ids['location']))
        from project_vision_approval import mapping_config_digest
        mapping_row = dict(id=ids['mapping'],site_id=ids['site'],location_id=ids['location'],
            schedule_id=ids['schedule'],view_key='front-wall',mapping_version='mapping-v1',
            model_key='test-model-v1',model_version_id=ids['model_version'],
            model_fingerprint='a'*64,roi_fingerprint='b'*64,quality_policy_version='ranking-v1',
            target_map=[{'target_key':'wall-board-1','task_id':str(ids['task']),'surface_type':'wall',
                'roi_confirmed':True,'roi':{'coordinate_space':'original','source_wh':[10,10],
                    'polygons':[{'exterior':[[0,0],[9,0],[9,9],[0,9]],'holes':[]}], 'exclusions':[]}}],
            status='approved',auto_finalize_enabled=True,auto_finalize_validation_sha256='c'*64,
            auto_finalize_approved_by=ids['hq'],auto_finalize_approved_at=now)
        mapping_row['auto_finalize_config_digest'] = mapping_config_digest(mapping_row)
        c.execute(insert(m.tables['vision_location_mappings']).values(**mapping_row))
        c.execute(insert(m.tables['daily_records']).values(id=ids['daily'],site_id=ids['site'],location_id=ids['location'],photo_file_id=ids['photo'],observation_date=date(2025,2,20)))
    app=create_app(engine=engine,tables=m.tables,identities=identities,storage_root=tmp_path,clock=lambda:now)
    with TestClient(app) as client:
        yield client,ids,engine,m.tables,tmp_path
    engine.dispose()


def headers(role='field'):
    return {'Authorization':'Bearer test-'+role}


def base(ids):
    return '/api/v1/sites/brea/schedules/'+str(ids['schedule'])


def submit(client,ids,**extra):
    body={'id':str(uuid4()),'photo_file_ids':[str(ids['photo'])],'captured_at':'2025-02-20T00:00:00-08:00',**extra}
    return client.post(base(ids)+'/tasks/'+str(ids['task'])+'/submissions',json=body,headers=headers())


def test_schedule_list_includes_original_first_task_date_with_empty_schedule(api):
    client, ids, engine, tables, _ = api
    empty = uuid4()
    with engine.begin() as conn:
        conn.execute(insert(tables['schedules']).values(id=empty, site_id=ids['site'], version='empty'))
        conn.execute(update(tables['schedule_tasks']).where(tables['schedule_tasks'].c.id==ids['task'])
                     .values(effective_start=date(2025, 3, 1)))
    rows = client.get('/api/v1/sites/brea/schedules', headers=headers()).json()
    assert {r['id']: r['first_task_start'] for r in rows} == {str(empty): None, str(ids['schedule']): '2025-02-18'}
    assert client.get('/api/v1/sites/other/schedules', headers=headers()).status_code == 403


def test_auth_membership_and_field_week(api):
    c,ids,_,_,_=api
    assert c.get('/api/v1/sites').status_code==401
    assert c.get('/api/v1/sites',headers=headers()).status_code==200
    assert c.get('/api/v1/sites/other/schedules',headers=headers()).status_code==403
    response=c.get(base(ids)+'/field-home?week_start=2025-02-17',headers=headers())
    assert response.status_code==200,response.text
    assert response.json()['tasks'][0]['source_task_id']=='45'
    assert response.json()['period_finish']=='2025-02-23'


def test_map_site_actions_follow_pending_review_and_incoming_company_requests(api):
    c,ids,engine,t,_=api
    def counts(role='hq'):
        rows=c.get('/api/v1/sites',headers=headers(role)).json()
        assert [row['code'] for row in rows]==['brea']
        result=rows[0]['pending_actions']
        if result is not None:
            breakdown=result.pop('breakdown')
            assert sum(breakdown.values())==result['task_count']
            assert set(breakdown)=={'change_request','completion_requested','review_pending','observation_review_pending'}
        return result
    assert counts()=={'tasks':0,'changes':0,'total':0,'task_count':0}
    assert counts('field') is None
    assert counts('viewer') is None
    submitted=submit(c,ids).json()
    assert counts()=={'tasks':1,'changes':0,'total':1,'task_count':1}
    with engine.begin() as conn:
        for recipient,sender in [(ids['hqorg'],ids['fieldorg']),(ids['fieldorg'],ids['hqorg'])]:
            conn.execute(insert(t['change_requests']).values(id=uuid4(),site_id=ids['site'],schedule_id=ids['schedule'],
                task_id=ids['task'],from_organization_id=sender,to_organization_id=recipient,status='pending',request_type='extension'))
    assert counts()=={'tasks':1,'changes':1,'total':2,'task_count':1},'action counts remain incoming-only, visible pending task IDs are deduplicated'
    result=c.post(base(ids)+'/tasks/'+str(ids['task'])+'/reviews',headers=headers('hq'),json={
        'id':str(uuid4()),'target_event_id':submitted['id'],'outcome':'complete'})
    assert result.status_code==201,result.text
    assert counts()=={'tasks':0,'changes':1,'total':1,'task_count':1},'completed work remains visible while its change request is pending'
    with engine.begin() as conn:
        conn.execute(update(t['change_requests']).where(t['change_requests'].c.to_organization_id==ids['hqorg']).values(status='applied'))
    assert counts()=={'tasks':0,'changes':0,'total':0,'task_count':1},'outgoing visible requests still represent an unresolved task'
    with engine.begin() as conn:
        conn.execute(update(t['change_requests']).values(status='applied'))
        conn.execute(insert(t['change_requests']).values(id=uuid4(),site_id=ids['site'],schedule_id=ids['schedule'],
            task_id=ids['task'],from_organization_id=uuid4(),to_organization_id=uuid4(),status='pending',request_type='extension'))
    assert counts()=={'tasks':0,'changes':0,'total':0,'task_count':0},'requests between other companies must not leak into my task count'
    assert c.get('/api/v1/sites',headers=headers('vision')).status_code==403


def test_map_breakdown_assigns_one_primary_reason_per_task(api):
    c,ids,engine,t,_=api
    def breakdown():
        return c.get('/api/v1/sites',headers=headers('hq')).json()[0]['pending_actions']['breakdown']
    assert submit(c,ids,progress_percent=75,body='잔여 작업 확인').status_code==201
    assert breakdown()==dict(change_request=0,completion_requested=0,review_pending=1,observation_review_pending=0)
    submit(c,ids,progress_percent=100)
    assert breakdown()==dict(change_request=0,completion_requested=1,review_pending=0,observation_review_pending=0)
    with engine.begin() as conn:
        for _ in range(2):
            conn.execute(insert(t['change_requests']).values(id=uuid4(),site_id=ids['site'],schedule_id=ids['schedule'],
                task_id=ids['task'],from_organization_id=ids['hqorg'],to_organization_id=ids['fieldorg'],status='pending',request_type='extension'))
    assert breakdown()==dict(change_request=1,completion_requested=0,review_pending=0,observation_review_pending=0)


def test_progress_default_partial_validation_and_site_files(api):
    c,ids,_,_,_=api
    assert submit(c,ids,progress_percent=75).status_code==201  # Current UI permits partial progress without a narrative.
    assert submit(c,ids,progress_percent=101).status_code==422
    assert submit(c,ids,photo_file_ids=[str(ids['otherphoto'])]).status_code==404
    result=submit(c,ids)
    assert result.status_code==201,result.text
    assert result.json()['details']['progress_percent']==100
    result=submit(c,ids,progress_percent=75,body='남은 보드 설치 예정')
    assert result.status_code==201,result.text
    assert result.json()['event_type']=='resubmission'
    assert result.json()['details']['progress_percent']==75


def test_automatic_handoff_is_atomic_idempotent_and_unobserved_is_not_zero(api):
    c,ids,engine,t,_=api
    oid=str(uuid4())
    body={'id':oid,'daily_record_id':str(ids['daily']),'target_key':'W-01','view_key':'camera-1','status':'unobserved','hold_reason':'자재 가림'}
    url=base(ids)+'/tasks/'+str(ids['task'])+'/observations'
    for _ in range(2):
        r=c.post(url,json=body,headers=headers('vision'))
        assert r.status_code in [200,201],r.text
    assert r.json()['installed_ratio'] is None
    with engine.connect() as conn:
        rows=conn.execute(select(t['task_events'])).mappings().all()
        assert len([r for r in rows if r['details'].get('kind')=='field_handoff'])==1
    home=c.get(base(ids)+'/field-home?week_start=2025-02-17',headers=headers()).json()
    assert home['tasks'][0]['status']=='field_confirmation_required'
    changed=c.post(url,json={**body,'hold_reason':'다른 사유'},headers=headers('vision'))
    assert changed.status_code==409


def test_review_latest_submission_and_completion_are_distinct(api):
    c,ids,_,_,_=api
    first=submit(c,ids).json()
    latest=submit(c,ids,progress_percent=75,body='잔여 작업').json()
    url=base(ids)+'/tasks/'+str(ids['task'])+'/reviews'
    body={'id':str(uuid4()),'target_event_id':first['id'],'outcome':'complete'}
    assert c.post(url,json=body,headers=headers('hq')).status_code==409
    body.update(id=str(uuid4()),target_event_id=latest['id'])
    assert c.post(url,json=body,headers=headers('hq')).status_code==422
    body.update(id=str(uuid4()),outcome='reject',body='')
    assert c.post(url,json=body,headers=headers('hq')).status_code==422
    body.update(id=str(uuid4()),outcome='accept')
    assert c.post(url,json=body,headers=headers()).status_code==403
    r=c.post(url,json=body,headers=headers('hq'))
    assert r.status_code==201,r.text
    assert r.json()['event_type']=='review_accept'


def test_submission_retries_do_not_duplicate_or_overwrite(api):
    c,ids,engine,t,_=api
    key=str(uuid4())
    for _ in range(2):
        result=submit(c,ids,id=key)
        assert result.status_code in [200,201],result.text
    assert submit(c,ids,id=key,progress_percent=75,body='changed').status_code==409
    with engine.connect() as conn:
        assert len(conn.execute(select(t['task_events']).where(t['task_events'].c.event_type=='submission')).all())==1


def test_unknown_fields_cannot_spoof_actor(api):
    c,ids,_,_,_=api
    assert submit(c,ids,actor_id=str(ids['hq'])).status_code==422
    assert submit(c,ids,progress_percent=True).status_code==422


def test_daily_record_intake_creates_pending_and_retries_idempotently(api):
    c,ids,engine,t,tmp=api
    request_id=str(uuid4())
    body={'id':request_id,'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'front-wall','mapping_version':'mapping-v1'}
    url='/api/v1/sites/brea/daily-records'
    first=c.post(url,json=body,headers=headers('vision'))
    assert first.status_code==201,first.text
    data=first.json()
    assert data['status']=='pending'
    assert data['selection_state']=='collecting'
    assert data['candidate_id']
    retry=c.post(url,json=body,headers=headers('vision'))
    assert retry.status_code==200,retry.text
    assert retry.json()['daily_record_id']==data['daily_record_id']
    assert retry.json()['candidate_id']==data['candidate_id']
    same_photo=c.post(url,json={**body,'id':str(uuid4())},headers=headers('vision'))
    assert same_photo.status_code==200,same_photo.text
    assert same_photo.json()['candidate_id']==data['candidate_id']
    changed=c.post(url,json={**body,'mapping_version':'mapping-v2'},headers=headers('vision'))
    assert changed.status_code==409,changed.text
    state=c.get(f"/api/v1/sites/brea/daily-records/{data['daily_record_id']}",headers=headers())
    assert state.status_code==200,state.text
    assert state.json()['candidate_status_counts']['queued']==1
    listed=c.get(f"/api/v1/sites/brea/daily-records/{data['daily_record_id']}/candidates",headers=headers())
    assert listed.status_code==200,listed.text
    assert listed.json()['items'][0]['candidate_id']==data['candidate_id']
    with engine.connect() as conn:
        assert len(conn.execute(select(t['daily_records']).where(
            t['daily_records'].c.observation_date==date(2025,2,19),
            t['daily_records'].c.location_id==ids['location'])).all())==1
        assert len(conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.daily_record_id==UUID(data['daily_record_id']))).all())==1
        stored_candidate=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.request_id==UUID(request_id))).mappings().one()
        assert stored_candidate['source_sha256']==hashlib.sha256((tmp/'sites/brea/photo.jpg').read_bytes()).hexdigest()


def test_daily_record_list_filters_by_schedule_and_local_date(api):
    c,ids,engine,tables,_=api
    older_id,later_id,failed_id=uuid4(),uuid4(),uuid4()
    older_at=datetime(2025,2,20,8,tzinfo=timezone.utc)
    later_at=datetime(2025,2,20,9,tzinfo=timezone.utc)
    def summary(percent,sharpness):
        return {'eligible':True,'minimum_observed_fraction':0.9,
                'maximum_occlusion_fraction':0.05,'minimum_mean_confidence':0.9,
                'minimum_sharpness_score':sharpness,
                'targets':[{'target_key':'wall-board-1','installed_percent':percent,
                            'quality_pass':True,'hold_reason':None}]}
    with engine.begin() as conn:
        conn.execute(tables['daily_records'].update().where(
            tables['daily_records'].c.id==ids['daily']).values(
                schedule_id=ids['schedule'],status='pending',selection_state='collecting'))
        conn.execute(insert(tables['vision_photo_candidates']),[
            {'id':older_id,'site_id':ids['site'],'daily_record_id':ids['daily'],
             'photo_file_id':ids['photo'],'mapping_id':ids['mapping'],'model_version_id':ids['model_version'],
             'captured_at':older_at,'status':'succeeded','attempt_count':1,'request_id':uuid4(),
             'input_fingerprint':'1'*64,'quality_summary':summary(95.0,180.0),
             'result_file_id':ids['photo'],'artifact_state':'temp','created_at':older_at},
            {'id':later_id,'site_id':ids['site'],'daily_record_id':ids['daily'],
             'photo_file_id':ids['photo'],'mapping_id':ids['mapping'],'model_version_id':ids['model_version'],
             'captured_at':later_at,'status':'succeeded','attempt_count':1,'request_id':uuid4(),
             'input_fingerprint':'2'*64,'quality_summary':summary(42.0,110.0),
             'result_file_id':ids['photo'],'artifact_state':'temp','created_at':later_at},
            {'id':failed_id,'site_id':ids['site'],'daily_record_id':ids['daily'],
             'photo_file_id':ids['photo'],'mapping_id':ids['mapping'],'model_version_id':ids['model_version'],
             'captured_at':datetime(2025,2,20,9,30,tzinfo=timezone.utc),'status':'failed',
             'attempt_count':1,'request_id':uuid4(),'input_fingerprint':'3'*64,
             'quality_summary':None,'result_file_id':None,'artifact_state':'none',
             'created_at':datetime(2025,2,20,9,30,tzinfo=timezone.utc)},
        ])
    url='/api/v1/sites/brea/daily-records'
    params={'schedule_id':str(ids['schedule']),'date_from':'2025-02-20',
            'date_to':'2025-02-20','limit':10,'offset':0}
    assert c.get(url,params=params).status_code==401
    response=c.get(url,params=params,headers=headers('field'))
    assert response.status_code==200,response.text
    payload=response.json()
    assert payload['total']==1
    assert payload['items'][0]['daily_record_id']==str(ids['daily'])
    assert payload['items'][0]['display_phase']=='provisional'
    item=payload['items'][0]
    assert item['recommendation_candidate_id']==str(later_id)
    assert item['recommendation_photo_download_url'].endswith('/'+str(ids['photo']))
    assert item['target_results'][0]['installed_percent']==42.0
    assert item['quality_summary']['minimum_sharpness_score']==110.0
    assert item['candidate_count']==3
    assert item['candidate_status_counts']['failed']==1
    detail_response=c.get('/api/v1/sites/brea/daily-records/'+str(ids['daily']),headers=headers('field'))
    assert detail_response.status_code==200,detail_response.text
    detail=detail_response.json()
    assert detail['display_phase']=='provisional'
    assert detail['recommendation_is_provisional'] is True
    assert detail['recommendation_candidate_id']==str(later_id)
    assert detail['recommendation_photo_file_id']==str(ids['photo'])
    assert detail['target_results'][0]['installed_percent']==42.0
    task_response=c.get(url,params={**params,'task_id':str(ids['task'])},headers=headers('field'))
    assert task_response.status_code==200,task_response.text
    assert task_response.json()['total']==1
    assert task_response.json()['items'][0]['targets'][0]['task_id']==str(ids['task'])
    assert c.get(url,params={**params,'date_to':'2025-04-01'},headers=headers('field')).status_code==422


def test_daily_record_intake_requires_approved_mapping_and_vision_identity(api):
    c,ids,engine,t,_=api
    body={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'unapproved-view','mapping_version':'mapping-v1'}
    url='/api/v1/sites/brea/daily-records'
    assert c.post(url,json=body,headers=headers('vision')).status_code==422
    assert c.post(url,json={**body,'view_key':'front-wall'},headers=headers()).status_code==403


def test_daily_record_intake_enforces_one_photo_per_site_hour(api):
    c,ids,engine,t,tmp=api
    body={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'front-wall','mapping_version':'mapping-v1'}
    url='/api/v1/sites/brea/daily-records'
    first=c.post(url,json=body,headers=headers('vision'))
    assert first.status_code==201,first.text
    second_path=tmp/'sites/brea/photo-hour-limit.jpg'
    second_path.parent.mkdir(parents=True,exist_ok=True)
    Image.new('RGB',(10,10),'black').save(second_path,format='JPEG')
    second_id=uuid4()
    with engine.begin() as conn:
        conn.execute(insert(t['files']).values(id=second_id,site_id=ids['site'],
            relative_path='sites/brea/photo-hour-limit.jpg',kind='photo',status='ready',visibility='site',
            uploaded_by=ids['field'],size_bytes=second_path.stat().st_size,
            sha256=hashlib.sha256(second_path.read_bytes()).hexdigest(),created_at=datetime(2025,2,20,9,tzinfo=timezone.utc)))
    limited=c.post(url,json={**body,'id':str(uuid4()),'photo_file_id':str(second_id),
                            'captured_at':'2025-02-19T20:55:00-08:00'},headers=headers('vision'))
    assert limited.status_code==409,limited.text


def test_daily_record_intake_rejects_photo_after_local_day_window(api):
    c,ids,_,_,_=api
    body={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-18T22:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'front-wall','mapping_version':'mapping-v1'}
    result=c.post('/api/v1/sites/brea/daily-records',json=body,headers=headers('vision'))
    assert result.status_code==409,result.text


def test_vision_job_claim_and_result_are_leased_idempotent_and_file_backed(api):
    c,ids,engine,t,tmp=api
    request_id=str(uuid4())
    intake={'id':request_id,'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
            'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
            'view_key':'front-wall','mapping_version':'mapping-v1'}
    accepted=c.post('/api/v1/sites/brea/daily-records',json=intake,headers=headers('vision'))
    assert accepted.status_code==201,accepted.text
    candidate_id=accepted.json()['candidate_id']
    with engine.connect() as conn:
        queued=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
    claim_id=str(uuid4())
    claim_url=f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim'
    claim=c.post(claim_url,json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision'))
    assert claim.status_code==200,claim.text
    assert claim.json()['candidate_id']==candidate_id
    assert claim.json()['source_sha256']==queued['source_sha256']
    assert c.post(claim_url,json={'id':str(uuid4()),'worker_id':'vision-cpu-2'},headers=headers('vision')).status_code==409
    assert c.post(claim_url,json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision')).status_code==200
    with engine.begin() as conn:
        conn.execute(update(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id)).values(
                claim_expires_at=datetime(2025,2,20,8,59,tzinfo=timezone.utc)))
    recovered_jobs=c.get('/api/v1/sites/brea/vision-jobs',headers=headers('vision')).json()['items']
    assert any(item['candidate_id']==candidate_id and item['status']=='queued' for item in recovered_jobs)
    claim_id=str(uuid4())
    recovered=c.post(claim_url,json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision'))
    assert recovered.status_code==200,recovered.text
    assert recovered.json()['attempt_count']==2
    result_body={'claim_id':claim_id,'status':'succeeded','input_fingerprint':queued['input_fingerprint'],
        'result':{'schema_version':'vision-result-v1','candidate_id':candidate_id,
          'source_sha256':queued['source_sha256'],'model_fingerprint':queued['model_fingerprint'],
          'roi_fingerprint':queued['roi_fingerprint'],'quality_policy_version':queued['quality_policy_version'],
          'targets':[{'target_key':'wall-board-1','roi_px':1000,'installed_px':600,
                      'not_installed_px':300,'occluded_px':50,'not_target_px':50,'mean_confidence':0.9,
                      # Adapter-derived hints are accepted for compatibility but
                      # the API must derive and persist the canonical ratios.
                      'installed_ratio':0.01,'observed_fraction':0.02}]}}
    result_url=f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result'
    saved=c.post(result_url,json=result_body,headers=headers('vision'))
    assert saved.status_code==200,saved.text
    assert saved.json()['status']=='succeeded'
    assert saved.json()['result_file_id']
    replay=c.post(result_url,json=result_body,headers=headers('vision'))
    assert replay.status_code==200,replay.text
    downloaded=c.get(saved.json()['download_url'],headers=headers('vision'))
    assert downloaded.status_code==200,downloaded.text
    assert downloaded.json()['candidate_id']==candidate_id
    assert downloaded.json()['targets'][0]['installed_ratio']==pytest.approx(600/900)
    assert downloaded.json()['targets'][0]['observed_fraction']==pytest.approx(0.9)
    assert c.get(saved.json()['download_url'],headers=headers('agent')).status_code==403
    second_intake={**intake,'id':str(uuid4()),'captured_at':'2025-02-19T21:15:00-08:00'}
    accepted2=c.post('/api/v1/sites/brea/daily-records',json=second_intake,headers=headers('vision'))
    assert accepted2.status_code==201,accepted2.text
    candidate_id2=accepted2.json()['candidate_id']
    with engine.connect() as conn:
        queued2=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id2))).mappings().one()
    claim_id2=str(uuid4())
    claim_url2=f'/api/v1/sites/brea/vision-jobs/{candidate_id2}/claim'
    claim2=c.post(claim_url2,json={'id':claim_id2,'worker_id':'vision-cpu-1'},headers=headers('vision'))
    assert claim2.status_code==200,claim2.text
    result_body2={'claim_id':claim_id2,'status':'succeeded','input_fingerprint':queued2['input_fingerprint'],
        'result':{'schema_version':'vision-result-v1','candidate_id':candidate_id2,
          'source_sha256':queued2['source_sha256'],'model_fingerprint':queued2['model_fingerprint'],
          'roi_fingerprint':queued2['roi_fingerprint'],'quality_policy_version':queued2['quality_policy_version'],
          'targets':[{'target_key':'wall-board-1','roi_px':1000,'installed_px':150,
                      'not_installed_px':800,'occluded_px':20,'not_target_px':30,'mean_confidence':0.7}]}}
    result_url2=f'/api/v1/sites/brea/vision-jobs/{candidate_id2}/result'
    saved2=c.post(result_url2,json=result_body2,headers=headers('vision'))
    assert saved2.status_code==200,saved2.text
    daily_id=accepted.json()['daily_record_id']
    state=c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',headers=headers('vision')).json()
    assert state['candidates_digest']
    finalize_body={'id':str(uuid4()),'expected_selection_version':0,
                   'candidates_digest':state['candidates_digest']}
    finalize_url=f'/api/v1/sites/brea/daily-records/{daily_id}/finalize'
    finalized=c.post(finalize_url,json=finalize_body,headers=headers('vision'))
    assert finalized.status_code==200,finalized.text
    assert finalized.json()['selection_state']=='finalized'
    assert finalized.json()['selected_candidate_id']==candidate_id2
    assert finalized.json()['observations_created']==1
    assert c.post(finalize_url,json=finalize_body,headers=headers('vision')).status_code==200
    final_file=c.get(saved2.json()['download_url'],headers=headers('agent'))
    assert final_file.status_code==200
    assert c.get(saved.json()['download_url'],headers=headers('agent')).status_code==403
    with engine.connect() as conn:
        daily_row=conn.execute(select(t['daily_records']).where(
            t['daily_records'].c.id==UUID(daily_id))).mappings().one()
        assert daily_row['status']=='completed'
        assert daily_row['selection_state']=='finalized'
        observation=conn.execute(select(t['task_observations']).where(
            t['task_observations'].c.daily_record_id==UUID(daily_id))).mappings().one()
        assert observation['status']=='observed'
        assert float(observation['installed_ratio'])==pytest.approx(150/950)
        stored_file=conn.execute(select(t['files']).where(
            t['files'].c.id==UUID(saved2.json()['result_file_id']))).mappings().one()
        assert '/vision/daily/' in stored_file['relative_path']
        archived_file=conn.execute(select(t['files']).where(
            t['files'].c.id==UUID(saved.json()['result_file_id']))).mappings().one()
        archived_candidate=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
        assert '/vision/archive/' in archived_file['relative_path']
        assert archived_candidate['artifact_state']=='archived'
        assert archived_candidate['archive_expires_at'].date()==date(2025,3,6)


def test_daily_finalize_holds_low_quality_without_persisting_official_ratio(api):
    c,ids,engine,t,storage_root=api
    intake={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
        'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
        'view_key':'front-wall','mapping_version':'mapping-v1'}
    accepted=c.post('/api/v1/sites/brea/daily-records',json=intake,headers=headers('vision'))
    assert accepted.status_code==201,accepted.text
    candidate_id=accepted.json()['candidate_id']
    with engine.connect() as conn:
        candidate_row=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
    claim_id=str(uuid4())
    claim=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim',
        json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision'))
    assert claim.status_code==200,claim.text
    result={'claim_id':claim_id,'status':'succeeded','input_fingerprint':candidate_row['input_fingerprint'],
        'result':{'schema_version':'vision-result-v1','candidate_id':candidate_id,
            'source_sha256':candidate_row['source_sha256'],
            'model_fingerprint':candidate_row['model_fingerprint'],
            'roi_fingerprint':candidate_row['roi_fingerprint'],
            'quality_policy_version':candidate_row['quality_policy_version'],
            'targets':[{'target_key':'wall-board-1','roi_px':1000,'installed_px':100,
                'not_installed_px':100,'occluded_px':700,'not_target_px':100,'mean_confidence':0.4}]}}
    saved=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',json=result,headers=headers('vision'))
    assert saved.status_code==200,saved.text
    daily_id=accepted.json()['daily_record_id']
    daily=c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',headers=headers('vision')).json()
    finalized=c.post(f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        json={'id':str(uuid4()),'expected_selection_version':0,'candidates_digest':daily['candidates_digest']},
        headers=headers('vision'))
    assert finalized.status_code==200,finalized.text
    assert finalized.json()['selection_state']=='held'
    assert finalized.json()['selected_candidate_is_official'] is False
    assert finalized.json()['selected_candidate_is_quality_eligible'] is False
    assert finalized.json()['selected_candidate_id'] is None
    assert finalized.json()['result_file_id'] is None
    assert finalized.json()['observations_created']==0
    with engine.connect() as conn:
        daily_row=conn.execute(select(t['daily_records']).where(
            t['daily_records'].c.id==UUID(daily_id))).mappings().one()
        candidate=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
        assert daily_row['result_file_id'] is None
        assert daily_row['selected_candidate_id'] is None
        assert daily_row['photo_file_id'] is None
        assert daily_row['captured_at'] is None
        assert candidate['artifact_state']=='archived'
        assert conn.execute(select(t['task_observations']).where(
            t['task_observations'].c.daily_record_id==UUID(daily_id))).first() is None
    archived_path=storage_root / candidate['archive_key']
    with engine.begin() as conn:
        conn.execute(t['vision_photo_candidates'].update().where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id)).values(
                archive_expires_at=datetime(2025,2,19,9,tzinfo=timezone.utc)))
    from project_vision_retention import purge_expired_archives
    service=c.app.state.project_service
    preview=purge_expired_archives(service,'brea',[candidate_id],dry_run=True)
    assert len(preview['purged'])==1
    assert archived_path.is_file()
    deleted=purge_expired_archives(service,'brea',[candidate_id],dry_run=False,allow_delete=True)
    assert len(deleted['purged'])==1
    assert not archived_path.exists()
    with engine.connect() as conn:
        expired=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
        assert expired['artifact_state']=='expired'
        assert expired['result_file_id'] is None


def test_vision_intake_preflight_returns_only_approved_profile_metadata(api):
    c,ids,engine,t,_=api
    route='/api/v1/sites/brea/vision-intake-profile'
    params={'location_id':str(ids['location']),'schedule_id':str(ids['schedule']),
            'view_key':'front-wall','mapping_version':'mapping-v1'}
    ready=c.get(route,params=params,headers=headers('vision'))
    assert ready.status_code==200,ready.text
    assert ready.json()['mapping_status']=='approved'
    assert ready.json()['site_code']=='brea'
    assert ready.json()['model_type']=='upernet'
    assert 'target_map' not in ready.json()
    assert c.get(route,params=params).status_code==401
    with engine.begin() as conn:
        conn.execute(t['vision_location_mappings'].update().where(
            t['vision_location_mappings'].c.id==ids['mapping']).values(status='draft'))
    blocked=c.get(route,params=params,headers=headers('vision'))
    assert blocked.status_code==409


def test_unapproved_quality_candidate_is_retained_as_daily_recommendation(api):
    c,ids,engine,t,storage_root=api
    with engine.begin() as conn:
        conn.execute(t['vision_location_mappings'].update().where(
            t['vision_location_mappings'].c.id==ids['mapping']).values(
                auto_finalize_enabled=False,auto_finalize_config_digest=None,
                auto_finalize_validation_sha256=None,auto_finalize_approved_by=None,
                auto_finalize_approved_at=None))

    second_photo_id=uuid4()
    second_photo_path=storage_root/'sites/brea/photo-later.jpg'
    second_photo_path.parent.mkdir(parents=True,exist_ok=True)
    Image.new('RGB',(12,12),'navy').save(second_photo_path,format='JPEG')
    second_photo_bytes=second_photo_path.read_bytes()
    with engine.begin() as conn:
        conn.execute(insert(t['files']).values(id=second_photo_id,site_id=ids['site'],
            relative_path='sites/brea/photo-later.jpg',kind='photo',status='ready',
            visibility='site',uploaded_by=ids['field'],size_bytes=len(second_photo_bytes),
            sha256=hashlib.sha256(second_photo_bytes).hexdigest()))

    accepted_ids=[]
    for captured_at,photo_id in (
        ('2025-02-19T20:15:00-08:00',ids['photo']),
        ('2025-02-19T21:15:00-08:00',second_photo_id),
    ):
        accepted=c.post('/api/v1/sites/brea/daily-records',json={
            'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(photo_id),
            'captured_at':captured_at,'schedule_id':str(ids['schedule']),
            'view_key':'front-wall','mapping_version':'mapping-v1'},headers=headers('vision'))
        assert accepted.status_code==201,accepted.text
        candidate_id=accepted.json()['candidate_id']
        accepted_ids.append(candidate_id)
        with engine.connect() as conn:
            candidate=conn.execute(select(t['vision_photo_candidates']).where(
                t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
        claim_id=str(uuid4())
        claim=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim',
            json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision'))
        assert claim.status_code==200,claim.text
        result={'claim_id':claim_id,'status':'succeeded',
            'input_fingerprint':candidate['input_fingerprint'],
            'result':{'schema_version':'vision-result-v1','candidate_id':candidate_id,
                'source_sha256':candidate['source_sha256'],
                'model_fingerprint':candidate['model_fingerprint'],
                'roi_fingerprint':candidate['roi_fingerprint'],
                'quality_policy_version':candidate['quality_policy_version'],
                'targets':[{'target_key':'wall-board-1','roi_px':1000,'installed_px':600,
                    'not_installed_px':300,'occluded_px':50,'not_target_px':50,
                    'mean_confidence':0.9}]}}
        saved=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',
            json=result,headers=headers('vision'))
        assert saved.status_code==200,saved.text

    daily_id=accepted.json()['daily_record_id']
    current=c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',headers=headers('vision'))
    assert current.status_code==200,current.text
    finalize_payload={'id':str(uuid4()),'expected_selection_version':0,
                      'candidates_digest':current.json()['candidates_digest']}
    finalized=c.post(f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        json=finalize_payload,headers=headers('vision'))
    assert finalized.status_code==200,finalized.text
    expected_candidate=accepted_ids[1]
    assert finalized.json()['selection_state']=='held'
    assert finalized.json()['selected_candidate_id']==expected_candidate
    assert finalized.json()['selected_candidate_is_quality_eligible'] is True
    assert finalized.json()['selected_candidate_is_official'] is False
    assert finalized.json()['result_file_id'] is None
    assert finalized.json()['recommendation_result_file_id']
    assert finalized.json()['recommendation_photo_file_id']==str(second_photo_id)
    assert finalized.json()['recommendation_photo_download_url']
    replay=c.post(f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        json=finalize_payload,headers=headers('vision'))
    assert replay.status_code==200,replay.text
    assert replay.json()['recommendation_result_file_id']==finalized.json()['recommendation_result_file_id']

    daily=c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',headers=headers('vision'))
    assert daily.json()['selected_candidate_id']==expected_candidate
    assert daily.json()['selected_candidate_is_quality_eligible'] is True
    assert daily.json()['selected_candidate_is_official'] is False
    assert daily.json()['hold_reason']=='site_accuracy_not_approved'
    assert daily.json()['recommendation_result_file_id']==finalized.json()['recommendation_result_file_id']
    assert daily.json()['recommendation_photo_file_id']==str(second_photo_id)
    listed=c.get(f'/api/v1/sites/brea/daily-records/{daily_id}/candidates',headers=headers('vision'))
    recommended=next(item for item in listed.json()['items']
                     if item['candidate_id']==expected_candidate)
    assert recommended['is_daily_recommendation'] is True
    assert recommended['is_official'] is False
    assert recommended['photo_file_id']==str(second_photo_id)
    assert recommended['photo_download_url']
    assert recommended['result_download_url']

    with engine.connect() as conn:
        daily_row=conn.execute(select(t['daily_records']).where(
            t['daily_records'].c.id==UUID(daily_id))).mappings().one()
        chosen=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(expected_candidate))).mappings().one()
        chosen_file=conn.execute(select(t['files']).where(
            t['files'].c.id==chosen['result_file_id'])).mappings().one()
        assert daily_row['photo_file_id']==second_photo_id
        assert daily_row['captured_at'].isoformat().startswith('2025-02-19T21:15:00')
        assert daily_row['result_file_id'] is None
        assert daily_row['model_version_id'] is None
        assert chosen['artifact_state']=='selected'
        assert chosen['archive_expires_at'] is None
        assert '/vision/recommendations/' in chosen_file['relative_path']
        assert conn.execute(select(t['task_observations']).where(
            t['task_observations'].c.daily_record_id==UUID(daily_id))).first() is None


def test_failed_daily_closes_as_held_with_selection_audit_and_no_official_values(api):
    c,ids,engine,t,storage_root=api
    intake={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
        'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
        'view_key':'front-wall','mapping_version':'mapping-v1'}
    accepted=c.post('/api/v1/sites/brea/daily-records',json=intake,headers=headers('vision'))
    assert accepted.status_code==201,accepted.text
    candidate_id=accepted.json()['candidate_id']
    with engine.connect() as conn:
        candidate_row=conn.execute(select(t['vision_photo_candidates']).where(
            t['vision_photo_candidates'].c.id==UUID(candidate_id))).mappings().one()
    claim_id=str(uuid4())
    claimed=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim',
        json={'id':claim_id,'worker_id':'vision-cpu-1'},headers=headers('vision'))
    assert claimed.status_code==200,claimed.text
    failed=c.post(f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',
        json={'claim_id':claim_id,'status':'failed','input_fingerprint':candidate_row['input_fingerprint'],
              'error_code':'invalid_test_image'},headers=headers('vision'))
    assert failed.status_code==200,failed.text
    c.app.state.project_service.clock=lambda:datetime(2025,2,20,10,1,tzinfo=timezone.utc)
    due=c.get('/api/v1/sites/brea/vision-daily-closures',headers=headers('vision'))
    assert due.status_code==200,due.text
    closure=next(item for item in due.json()['items'] if item['daily_record_id']==accepted.json()['daily_record_id'])
    finalized=c.post(f"/api/v1/sites/brea/daily-records/{closure['daily_record_id']}/finalize",
        json={'id':str(uuid4()),'expected_selection_version':closure['expected_selection_version'],
              'candidates_digest':closure['candidates_digest']},headers=headers('vision'))
    assert finalized.status_code==200,finalized.text
    assert finalized.json()['selection_state']=='held'
    assert finalized.json()['selected_candidate_id'] is None
    assert finalized.json()['result_file_id'] is None
    assert finalized.json()['hold_reason']=='no_successful_inference'
    assert finalized.json()['observations_created']==0
    with engine.connect() as conn:
        daily_row=conn.execute(select(t['daily_records']).where(
            t['daily_records'].c.id==UUID(closure['daily_record_id']))).mappings().one()
        assert daily_row['status']=='completed'
        assert daily_row['selection_state']=='held'
        assert daily_row['selected_candidate_id'] is None
        assert daily_row['result_file_id'] is None
        assert daily_row['selection_file_id'] is not None
        assert daily_row['photo_file_id'] is None
        assert daily_row['captured_at'] is None
        assert conn.execute(select(t['task_observations']).where(
            t['task_observations'].c.daily_record_id==UUID(closure['daily_record_id']))).first() is None


def change(client, ids, **extra):
    body={'id':str(uuid4()),'recipient_org_id':str(ids['hqorg']),'request_type':'extension',
          'expected_start':'2025-02-18','expected_finish':'2025-02-21',
          'proposed_finish':'2025-02-24','reason':'검사 기관 재방문과 보완 작업에 3일 필요',**extra}
    return client.post(base(ids)+'/tasks/'+str(ids['task'])+'/change-requests',json=body,headers=headers())


def test_request_participants_and_atomic_decision_apply(api):
    c,ids,engine,t,_=api
    request=change(c,ids)
    assert request.status_code==201,request.text
    request_id=request.json()['id']
    url=base(ids)+'/change-requests/'+request_id
    decision={'id':str(uuid4()),'outcome':'accept'}
    assert c.post(url+'/decision',json=decision,headers=headers()).status_code==403
    result=c.post(url+'/decision',json=decision,headers=headers('hq'))
    assert result.status_code==200,result.text
    assert result.json()['status']=='applied'
    assert c.post(url+'/decision',json=decision,headers=headers('hq')).status_code==200
    with engine.connect() as conn:
        row=conn.execute(select(t['schedule_tasks'])).mappings().one()
        assert row['finish']==date(2025,2,21)
        assert row['effective_finish']==date(2025,2,24)
        events=conn.execute(select(t['task_events'])).mappings().all()
        assert len([e for e in events if e['event_type']=='schedule_apply'])==1
    assert c.post(url+'/messages',json={'id':str(uuid4()),'body':'2월 24일 검사 후 보고하겠습니다.'},headers=headers()).status_code==201
    assert c.get(url,headers=headers('viewer')).status_code==403
    assert c.get(url,headers=headers('vision')).status_code==403
    assert c.get(url,headers=headers('agent')).status_code==403


def test_stale_request_does_not_leave_accept_event_or_changed_status(api):
    c,ids,_,_,_=api
    first, second=change(c,ids).json(),change(c,ids).json()
    url=base(ids)+'/change-requests/'
    assert c.post(url+first['id']+'/decision',json={'id':str(uuid4()),'outcome':'accept'},headers=headers('hq')).status_code==200
    result=c.post(url+second['id']+'/decision',json={'id':str(uuid4()),'outcome':'accept'},headers=headers('hq'))
    assert result.status_code==409,result.text
    assert c.get(url+second['id'],headers=headers()).json()['status']=='pending'


def test_report_job_freezes_inputs_and_only_agent_can_finish(api):
    c,ids,_,_,_=api
    submission=submit(c,ids).json()
    review={'id':str(uuid4()),'target_event_id':submission['id'],'outcome':'complete'}
    assert c.post(base(ids)+'/tasks/'+str(ids['task'])+'/reviews',json=review,headers=headers('hq')).status_code==201
    job=c.post(base(ids)+'/reports',json={'id':str(uuid4()),'week_start':'2025-02-17'},headers=headers('hq'))
    assert job.status_code==201,job.text
    data=job.json()
    assert data['status']=='pending'
    contract=c.get('/api/v1/sites/brea/report-jobs/'+data['id']+'/input',headers=headers('agent'))
    assert contract.status_code==200,contract.text
    assert contract.json()['tasks'][0]['latest_submission']['details']['progress_percent']==100
    assert contract.json()['next_week_tasks']==[]
    lease=str(uuid4())
    claimed=c.post('/api/v1/sites/brea/report-jobs/'+data['id']+'/claim',json={'id':lease},headers=headers('agent'))
    assert claimed.status_code==200,claimed.text
    assert c.post('/api/v1/sites/brea/report-jobs/'+data['id']+'/claim',json={'id':str(uuid4())},headers=headers('agent')).status_code==409
    completion={'claim_id':lease,'status':'failed','input_digest':data['input_digest'],'error':'모델 서버 연결 실패'}
    url='/api/v1/sites/brea/report-jobs/'+data['id']+'/result'
    assert c.post(url,json=completion,headers=headers('field')).status_code==403
    assert c.post(url,json=completion,headers=headers('agent')).status_code==200
    assert c.post(url,json=completion,headers=headers('agent')).status_code==200


def test_file_upload_integrity_private_download_and_traversal(api):
    c,ids,_,_,tmp=api
    image=io.BytesIO();Image.new('RGB',(10,10),'white').save(image,format='JPEG');content=image.getvalue()
    fid=str(uuid4());url='/api/v1/sites/brea/files?file_id='+fid+'&filename=wall.jpg&purpose=photo'
    request_headers={**headers(),'Content-Type':'image/jpeg','X-Content-SHA256':hashlib.sha256(content).hexdigest()}
    result=c.post(url,content=content,headers=request_headers)
    assert result.status_code==201,result.text
    assert 'relative_path' not in result.json()
    download=result.json()['download_url']
    assert c.get(download).status_code==401
    assert c.get(download,headers=headers()).content==content
    assert c.post(url,content=content,headers=request_headers).status_code==200
    assert c.post(url.replace('wall.jpg','..%2Fwall.jpg'),content=content,headers=request_headers).status_code==422
    bad_headers={**request_headers,'X-Content-SHA256':'0'*64}
    assert c.post(url.replace(fid,str(uuid4())),content=content,headers=bad_headers).status_code==422
    broken=b'not a photo';bad_headers['X-Content-SHA256']=hashlib.sha256(broken).hexdigest()
    assert c.post(url.replace(fid,str(uuid4())),content=broken,headers=bad_headers).status_code==422


def test_observed_revision_supersedes_handoff_and_cannot_confirm_completion(api):
    c,ids,_,_,_=api
    url=base(ids)+'/tasks/'+str(ids['task'])+'/observations'
    common={'daily_record_id':str(ids['daily']),'target_key':'W-01','view_key':'camera-1'}
    first=c.post(url,json={**common,'id':str(uuid4()),'status':'unobserved','hold_reason':'가림'},headers=headers('vision'))
    assert first.status_code==201,first.text
    current={'id':str(uuid4()),**common,'revision':2,'status':'observed','installed_ratio':0.75}
    result=c.post(url,json=current,headers=headers('vision'))
    assert result.status_code==201,result.text
    state=c.get(base(ids)+'/tasks/'+str(ids['task']),headers=headers('hq')).json()
    assert state['handoffs']==[]
    assert state['status']=='observation_review_pending'
    review_url=base(ids)+'/tasks/'+str(ids['task'])+'/reviews'
    body={'id':str(uuid4()),'observation_id':current['id'],'outcome':'complete'}
    assert c.post(review_url,json=body,headers=headers('hq')).status_code==422
    body.update(id=str(uuid4()),outcome='accept')
    assert c.post(review_url,json=body,headers=headers('hq')).status_code==201
    state=c.get(base(ids)+'/tasks/'+str(ids['task']),headers=headers('hq')).json()
    assert state['status']=='ai_observation_accepted'


def test_disabled_members_and_upload_request_permissions(api):
    c,ids,engine,t,_=api
    from sqlalchemy import update
    with engine.begin() as conn:
        conn.execute(update(t['users']).where(t['users'].c.id==ids['field']).values(is_active=False))
    assert c.get(base(ids)+'/tasks/'+str(ids['task']),headers=headers()).status_code==403
    assert submit(c,ids).status_code==403


def test_report_comparison_excludes_current_week_from_previous_explanation(api):
    c,ids,engine,t,_=api
    from sqlalchemy import update
    with engine.begin() as conn:
        conn.execute(update(t['schedule_tasks']).values(start=date(2025,2,10)))
    assert submit(c,ids,body='이번 주에 새로 제출한 내용').status_code==201
    result=c.get(base(ids)+'/report-input?week_start=2025-02-17',headers=headers('hq'))
    assert result.status_code==200,result.text
    old=result.json()['previous_week'][str(ids['task'])]
    assert old['latest_submission'] is None


def test_request_upload_can_only_be_read_by_participants(api):
    c,ids,_,_,_=api
    data=b'company attachment';fid=str(uuid4())
    result=c.post('/api/v1/sites/brea/files?file_id='+fid+'&filename=notice.txt&purpose=attachment',content=data,
                  headers={**headers(),'X-Content-SHA256':hashlib.sha256(data).hexdigest()})
    assert result.status_code==201,result.text
    url=result.json()['download_url']
    assert c.get(url,headers=headers('hq')).status_code==403
    request=change(c,ids,file_ids=[fid])
    assert request.status_code==201,request.text
    assert c.get(url,headers=headers('hq')).content==data
    assert c.get(url,headers=headers('viewer')).status_code==403
    assert c.get(url,headers=headers('vision')).status_code==403
    assert c.get(url,headers=headers('agent')).status_code==403


def test_vision_contract_uses_task_camera_links_and_no_credentials(api):
    c,ids,_,_,_=api
    result=c.get(base(ids)+'/vision-input?week_start=2025-02-17',headers=headers('vision'))
    assert result.status_code==200,result.text
    assert result.json()['tasks'][0]['photos'][0]['id']==str(ids['daily'])
    assert 'credential_ref' not in result.text


def test_file_type_and_role_failures_leave_no_orphan_files(api):
    c,ids,_,_,tmp=api
    bad=b'executable content';fid=str(uuid4())
    url='/api/v1/sites/brea/files?file_id='+fid+'&filename=bad.exe&purpose=attachment'
    response=c.post(url,content=bad,headers={**headers(),'X-Content-SHA256':hashlib.sha256(bad).hexdigest()})
    assert response.status_code==422
    assert not any('uploads' in f.parts and f.is_file() for f in tmp.rglob('*'))


def test_ai_handoff_must_reference_linked_camera_location(api):
    c,ids,engine,t,_=api
    from sqlalchemy import delete
    with engine.begin() as conn:
        conn.execute(delete(t['schedule_task_locations']))
    body={'id':str(uuid4()),'daily_record_id':str(ids['daily']),'target_key':'W-01','view_key':'camera-1','status':'unobserved','hold_reason':'가림'}
    result=c.post(base(ids)+'/tasks/'+str(ids['task'])+'/observations',json=body,headers=headers('vision'))
    assert result.status_code==422


def test_later_schedule_change_does_not_enter_old_report_next_week_plan(api):
    c,ids,_,_,_=api
    service=c.app.state.project_service
    service.clock=lambda:datetime(2025,3,1,9,tzinfo=timezone.utc)
    request=change(c,ids,proposed_finish='2025-03-03')
    assert request.status_code==201,request.text
    result=c.post(base(ids)+'/change-requests/'+request.json()['id']+'/decision',
                  json={'id':str(uuid4()),'outcome':'accept'},headers=headers('hq'))
    assert result.status_code==200,result.text
    report=c.get(base(ids)+'/report-input?week_start=2025-02-17',headers=headers('hq'))
    assert report.status_code==200,report.text
    assert report.json()['next_week_tasks']==[]


def test_classification_uses_the_canonical_lowercase_codes(api):
    c,ids,_,_,_=api
    url=base(ids)+'/tasks/'+str(ids['task'])+'/classification'
    r=c.patch(url,json={'processing_route':'ai','category_codes':['wall']},headers=headers('hq'))
    assert r.status_code==200,r.text
    assert c.patch(url,json={'processing_route':'ai','category_codes':['fixture']},headers=headers('hq')).status_code==422
    assert c.patch(url,json={'processing_route':'field','category_codes':['wall']},headers=headers()).status_code==403


def test_completion_cannot_confirm_a_missing_proof_photo(api):
    c,ids,_,_,tmp=api
    submitted=submit(c,ids)
    assert submitted.status_code==201,submitted.text
    (tmp/'sites/brea/photo.jpg').unlink()
    url=base(ids)+'/tasks/'+str(ids['task'])+'/reviews'
    result=c.post(url,json={'id':str(uuid4()),'target_event_id':submitted.json()['id'],'outcome':'complete'},headers=headers('hq'))
    assert result.status_code==409,result.text


def test_work_change_from_hq_is_accepted_by_field_and_preserves_original_name(api):
    c,ids,_,_,_=api
    body={'id':str(uuid4()),'recipient_org_id':str(ids['fieldorg']),'request_type':'work',
          'expected_start':'2025-02-18','expected_finish':'2025-02-21','proposed_work':'벽체 보드 이중 시공으로 변경','reason':'설계 변경'}
    request=c.post(base(ids)+'/tasks/'+str(ids['task'])+'/change-requests',json=body,headers=headers('hq'))
    assert request.status_code==201,request.text
    result=c.post(base(ids)+'/change-requests/'+request.json()['id']+'/decision',
                  json={'id':str(uuid4()),'outcome':'accept'},headers=headers())
    assert result.status_code==200,result.text
    task=c.get(base(ids)+'/tasks/'+str(ids['task']),headers=headers()).json()
    assert task['task_name']=='벽체 보드 설치'
    assert task['effective_work']=='벽체 보드 이중 시공으로 변경'


def test_report_artifact_and_headquarters_approval(api):
    c,ids,_,_,_=api
    submission=submit(c,ids).json()
    assert c.post(base(ids)+'/tasks/'+str(ids['task'])+'/reviews',json={
        'id':str(uuid4()),'target_event_id':submission['id'],'outcome':'complete'},headers=headers('hq')).status_code==201
    job=c.post(base(ids)+'/reports',json={'id':str(uuid4()),'week_start':'2025-02-17'},headers=headers('hq')).json()
    claim=str(uuid4());jroot='/api/v1/sites/brea/report-jobs/'+job['id']
    assert c.post(jroot+'/claim',json={'id':claim},headers=headers('agent')).status_code==200
    data=b'%PDF-1.4\nreport artifact fixture';fid=str(uuid4())
    uploaded=c.post('/api/v1/sites/brea/files?file_id='+fid+'&filename=weekly.pdf&purpose=report',content=data,
                    headers={**headers('agent'),'X-Content-SHA256':hashlib.sha256(data).hexdigest()})
    assert uploaded.status_code==201,uploaded.text
    result=c.post(jroot+'/result',json={'claim_id':claim,'status':'validated','input_digest':job['input_digest'],'report_file_id':fid},headers=headers('agent'))
    assert result.status_code==200,result.text
    approved=c.post('/api/v1/sites/brea/reports/'+job['id']+'/decision',json={'id':str(uuid4()),'outcome':'accept'},headers=headers('hq'))
    assert approved.status_code==200,approved.text
    assert approved.json()['status']=='approved'


def test_openapi_exposes_bearer_and_binary_upload_contract(api):
    c,_,_,_,_=api
    spec=c.app.openapi()
    for path, methods in spec['paths'].items():
        if path.startswith('/api/v1/'):
            for operation in methods.values():
                assert {'ProjectBearer':[]} in operation['security'],path
    upload=spec['paths']['/api/v1/sites/{site_code}/files']['post']
    assert 'application/octet-stream' in upload['requestBody']['content']


def test_stale_observation_review_is_rejected(api):
    c,ids,_,_,_=api
    url=base(ids)+'/tasks/'+str(ids['task'])
    common={'daily_record_id':str(ids['daily']),'target_key':'W-01','view_key':'camera-1','status':'observed','installed_ratio':0.5}
    old_id=str(uuid4())
    assert c.post(url+'/observations',json={**common,'id':old_id},headers=headers('vision')).status_code==201
    assert c.post(url+'/observations',json={**common,'id':str(uuid4()),'revision':2},headers=headers('vision')).status_code==201
    assert c.post(url+'/reviews',json={'id':str(uuid4()),'observation_id':old_id,'outcome':'accept'},headers=headers('hq')).status_code==409


def test_mutated_file_bytes_cannot_be_confirmed(api):
    c,ids,_,_,tmp=api
    submitted=submit(c,ids).json()
    path=tmp/'sites/brea/photo.jpg';content=bytearray(path.read_bytes());content[-5]^=1;path.write_bytes(content)
    r=c.post(base(ids)+'/tasks/'+str(ids['task'])+'/reviews',json={
        'id':str(uuid4()),'target_event_id':submitted['id'],'outcome':'complete'},headers=headers('hq'))
    assert r.status_code==409,r.text


def test_expired_report_lease_rejects_result_and_can_be_reclaimed(api):
    c,ids,_,_,_=api
    service=c.app.state.project_service
    job=c.post(base(ids)+'/reports',json={'id':str(uuid4()),'week_start':'2025-02-17'},headers=headers('hq')).json()
    url='/api/v1/sites/brea/report-jobs/'+job['id'];claim=str(uuid4())
    assert c.post(url+'/claim',json={'id':claim},headers=headers('agent')).status_code==200
    service.clock=lambda:datetime(2025,2,20,9,16,tzinfo=timezone.utc)
    result=c.post(url+'/result',json={'claim_id':claim,'status':'failed','input_digest':job['input_digest'],'error':'실행 실패'},headers=headers('agent'))
    assert result.status_code==409,result.text
    assert c.post(url+'/claim',json={'id':str(uuid4())},headers=headers('agent')).status_code==200


def test_classification_derives_primary_surface_for_vision_and_rejects_duplicates(api):
    c,ids,engine,t,_=api
    from sqlalchemy import update
    with engine.begin() as conn:
        conn.execute(update(t['schedule_tasks']).values(surface_type=None))
    url=base(ids)+'/tasks/'+str(ids['task'])+'/classification'
    result=c.patch(url,json={'processing_route':'ai','category_codes':['wall']},headers=headers('hq'))
    assert result.status_code==200,result.text
    assert result.json()['surface_type']=='wall'
    assert c.patch(url,json={'processing_route':'ai','category_codes':['wall','wall']},headers=headers('hq')).status_code==422


def test_overview_and_request_recipients_are_site_scoped(api):
    c,ids,_,_,_=api
    r=c.get('/api/v1/sites/brea/overview',headers=headers())
    assert r.status_code==200,r.text
    assert r.json()['total_tasks']==1
    recipients=c.get('/api/v1/sites/brea/participants',headers=headers())
    assert recipients.status_code==200,recipients.text
    assert recipients.json()==[{'id':str(ids['hqorg']),'name':'hqorg'}]
    assert c.get('/api/v1/sites/brea/participants',headers=headers('viewer')).status_code==403


def test_old_photo_does_not_satisfy_this_week_ai_evidence(api):
    c,ids,engine,t,_=api
    from sqlalchemy import update
    with engine.begin() as conn:
        conn.execute(update(t['schedule_tasks']).values(start=date(2025,2,10)))
        conn.execute(update(t['daily_records']).values(observation_date=date(2025,2,14)))
    oid=str(uuid4());root=base(ids)+'/tasks/'+str(ids['task'])
    r=c.post(root+'/observations',json={'id':oid,'daily_record_id':str(ids['daily']),'target_key':'W-01','view_key':'camera-1','status':'observed','installed_ratio':0.75},headers=headers('vision'))
    assert r.status_code==201,r.text
    assert c.post(root+'/reviews',json={'id':str(uuid4()),'observation_id':oid,'outcome':'accept'},headers=headers('hq')).status_code==201
    report=c.get(base(ids)+'/report-input?week_start=2025-02-17',headers=headers('hq'))
    assert report.status_code==200,report.text
    assert report.json()['ready_for_approval'] is False
    assert report.json()['tasks'][0]['status']=='ai_observing'
