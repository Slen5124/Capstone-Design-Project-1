"""Owner replay preserves capture truth without creating task observations."""
import base64
from datetime import datetime, timezone
import hashlib
import json
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import Column, DateTime, func, insert, select, update

from test_operating_project_api import api
from test_surface_daily_api import surface_mapping


def prepared(api):
    client, ids, engine, tables, root = api
    surface_mapping(api)
    from project_surface_import import EXPECTED_CHECKPOINT_SHA256
    from project_vision_approval import mapping_config_digest
    with engine.begin() as c:
        for name in ('created_at', 'updated_at'):
            c.exec_driver_sql('ALTER TABLE daily_records ADD COLUMN ' + name + ' DATETIME')
            tables['daily_records'].append_column(Column(name, DateTime(timezone=True)))
        c.execute(update(tables['vision_location_mappings']).values(
            model_fingerprint=EXPECTED_CHECKPOINT_SHA256))
        mapping=dict(c.execute(select(tables['vision_location_mappings'])).mappings().one())
        c.execute(update(tables['vision_location_mappings']).values(
            auto_finalize_config_digest=mapping_config_digest(mapping)))
    service=client.app.state.project_service
    now=datetime(2026,12,2,11,30,tzinfo=timezone.utc)
    service.clock=lambda:now
    photo=root/'sites/brea/photo.jpg'
    candidate=uuid4()
    source_sha=hashlib.sha256(photo.read_bytes()).hexdigest()
    raw={'schema_version':'aloha-vision-service/1.0','status':'completed','roi_required':False,
         'inference_id':'fresh-replay','generated_utc':now.isoformat(),
         'source':{'sha256':source_sha,'reference_id':str(candidate),'filename':photo.name},
         'model':{'checkpoint_sha256':EXPECTED_CHECKPOINT_SHA256},
         'quality':{'review_required':False,'flags':[]},'artifacts':{},'surfaces':{}}
    for name in ('wall','ceiling','floor'):
        raw['surfaces'][name]={'surface':name,'detected_surface_pixels':1000,
            'installed_pixels':475,'not_installed_pixels':475,'occluded_pixels':50,
            'invalid_prediction_pixels':0,'other_surface_or_non_target_pixels':0,
            'state_classified_fraction_of_detected_surface':.95,'mean_state_confidence':.8,
            'installed_fraction':.5,'status':'estimated','reasons':[]}
    args=dict(site_code='brea',schedule_id=ids['schedule'],mapping_id=ids['mapping'],
              candidate_id=candidate,captured_at=datetime.fromisoformat('2025-02-19T20:15:00-08:00'),
              source_sha256=source_sha,model_sha256=EXPECTED_CHECKPOINT_SHA256,
              reason='Owner explicitly reviews actual historical camera evidence',photo_path=photo,
              surface_result=payload(raw),historical_replay=True)
    return service,args,raw


def payload(raw):
    data=(json.dumps(raw,indent=2)+'\n').encode()
    return {'raw_result':raw,'raw_result_sha256':hashlib.sha256(data).hexdigest(),
            'raw_result_bytes_base64':base64.b64encode(data).decode(),
            'selection_quality':{},'artifacts':[]}


def totals(service):
    with service.engine.connect() as c:
        return {name:c.execute(select(func.count()).select_from(service.table(name))).scalar_one()
                for name in ('daily_records','vision_photo_candidates','files','task_events','task_observations')}


def test_replay_dry_run_is_readonly_then_execute_finalizes_only_surface_photo(api):
    from project_surface_historical_replay import replay_surface
    service,args,raw=prepared(api)
    before=totals(service)
    original=args['photo_path'].read_bytes()
    paths={str(p) for p in service.root.rglob('*')}
    plan=replay_surface(service,**args)
    assert plan['execute'] is False and plan['would_create']['daily_records']==1
    assert totals(service)==before and paths=={str(p) for p in service.root.rglob('*')}
    result=replay_surface(service,**args,execute=True)
    assert result['selection_state']=='finalized' and result['observations_created']==0
    assert result['selected_candidate_id']==str(args['candidate_id'])
    after=totals(service)
    assert {k:after[k]-before[k] for k in before}==plan['would_create']
    assert args['photo_path'].read_bytes()==original
    with service.engine.connect() as c:
        daily=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==UUID(result['daily_record_id']))).mappings().one())
        assert daily['observation_date'].isoformat()=='2025-02-19'
        assert daily['captured_at'].replace(tzinfo=timezone.utc)==args['captured_at'].astimezone(timezone.utc)
        assert daily['created_at'].replace(tzinfo=timezone.utc)==service.clock()
        assert daily['finalized_at'].replace(tzinfo=timezone.utc)==service.clock()
        event=c.execute(select(service.table('task_events'))).mappings().one()
        assert event['task_id'] is None and event['event_type']=='workflow_state'
        assert event['details']['historical_replay'] is True
        assert event['details']['generated_utc']==raw['generated_utc']
        assert event['details']['reason']==args['reason']
        f=service.table('files')
        saved=c.execute(select(f).where(f.c.sha256==args['surface_result']['raw_result_sha256'])).mappings().one()
        assert (service.root/saved['relative_path']).read_bytes()==base64.b64decode(args['surface_result']['raw_result_bytes_base64'])
    again=replay_surface(service,**args,execute=True)
    assert again['replayed'] is True and totals(service)==after
    with pytest.raises(HTTPException):
        replay_surface(service,**{**args,'reason':'Changed reason'},execute=True)


@pytest.mark.parametrize('change',['missing_optin','model','source','reference','held','policy','target','future_generated'])
def test_replay_invalid_evidence_and_policy_write_nothing(api,change):
    from project_surface_historical_replay import replay_surface
    service,args,raw=prepared(api)
    if change=='missing_optin':args['historical_replay']=False
    elif change=='model':args['model_sha256']='0'*64
    elif change=='source':args['source_sha256']='0'*64
    elif change=='reference':raw['source']['reference_id']=None;args['surface_result']=payload(raw)
    elif change=='held':raw['surfaces']['ceiling']['mean_state_confidence']=.01;args['surface_result']=payload(raw)
    elif change=='future_generated':raw['generated_utc']='2030-01-01T00:00:00+00:00';args['surface_result']=payload(raw)
    else:
        with service.engine.begin() as c:
            m=service.table('vision_location_mappings')
            values={'auto_finalize_config_digest':'0'*64} if change=='policy' else {
                'target_map':[{'target_key':'surface.wall','surface_type':'wall',
                               'measurement_scope':'semantic_detected_surface_union','task_id':str(uuid4())}]}
            c.execute(update(m).values(**values))
    before=totals(service);paths={str(p) for p in service.root.rglob('*')}
    with pytest.raises((HTTPException,ValueError)):
        replay_surface(service,**args,execute=True)
    assert totals(service)==before and paths=={str(p) for p in service.root.rglob('*')}


def test_replay_refuses_existing_legacy_day_even_on_other_schedule(api):
    from project_surface_historical_replay import replay_surface
    service,args,_=prepared(api)
    with service.engine.begin() as c:
        c.execute(insert(service.table('daily_records')).values(id=uuid4(),site_id=api[1]['site'],
            location_id=api[1]['location'],observation_date=args['captured_at'].date(),
            selection_state='legacy',schedule_id=uuid4()))
    before=totals(service)
    with pytest.raises(HTTPException) as err:replay_surface(service,**args,execute=True)
    assert err.value.status_code==409 and totals(service)==before


def test_cli_rejects_non_owner_before_loading_database(monkeypatch):
    import project_surface_historical_replay as module
    monkeypatch.setattr(module.os,'geteuid',lambda:1000,raising=False)
    with pytest.raises(SystemExit):module.main([])


def test_runtime_image_artifacts_are_registered_and_survive_api_projection(api):
    from project_surface_historical_replay import replay_surface
    from test_operating_project_api import headers
    import io
    from PIL import Image
    service,args,raw=prepared(api)
    output=io.BytesIO();Image.new('L',(16,16),255).save(output,format='PNG')
    image=output.getvalue()
    raw['artifacts']['wall_surface_mask']={'filename':'wall_surface_mask.png',
        'url':'/v1/results/fresh-replay/files/wall_surface_mask.png'}
    args['surface_result']=payload(raw)
    args['surface_result']['artifacts']=[dict(artifact_key='wall_surface_mask',
        filename='wall_surface_mask.png',size_bytes=len(image),sha256=hashlib.sha256(image).hexdigest(),
        bytes_base64=base64.b64encode(image).decode())]
    result=replay_surface(service,**args,execute=True)
    response=api[0].get('/api/v1/sites/brea/daily-records/'+result['daily_record_id'],headers=headers('hq'))
    assert response.status_code==200,response.text
    value=response.json()
    assert value['selection_state']=='finalized'
    assert len(value['surface_measurements'])==3
    assert all(x['effective_installed_fraction']==.5 and x['held'] is False for x in value['surface_measurements'])
    with service.engine.connect() as c:
        stored=c.execute(select(service.table('files')).where(service.table('files').c.kind=='vision_artifact')).mappings().one()
        assert (service.root/stored['relative_path']).read_bytes()==image


def test_owner_cli_drops_to_storage_service_user_before_payload_io(monkeypatch):
    import project_surface_historical_replay as module
    from types import SimpleNamespace
    calls=[]
    monkeypatch.setattr(module,'pwd',SimpleNamespace(getpwnam=lambda name:SimpleNamespace(pw_uid=991,pw_gid=992)))
    monkeypatch.setattr(module.os,'initgroups',lambda name,gid:calls.append(('groups',name,gid)),raising=False)
    monkeypatch.setattr(module.os,'setgid',lambda gid:calls.append(('gid',gid)),raising=False)
    monkeypatch.setattr(module.os,'setuid',lambda uid:calls.append(('uid',uid)),raising=False)
    monkeypatch.setattr(module.os,'umask',lambda value:calls.append(('umask',value)))
    module._become_storage_user()
    assert calls==[('groups','alo-api',992),('gid',992),('uid',991),('umask',0o027)]


@pytest.mark.parametrize('change',['photo_pointer','manifest','status','artifact_state'])
def test_replay_rejects_modified_selected_pointer_or_manifest(api,change):
    from project_surface_historical_replay import replay_surface
    service,args,_=prepared(api)
    result=replay_surface(service,**args,execute=True)
    with service.engine.begin() as c:
        if change=='photo_pointer':
            c.execute(update(service.table('daily_records')).where(
                service.table('daily_records').c.id==UUID(result['daily_record_id'])).values(photo_file_id=uuid4()))
        else:
            values={'manifest_sha256':'0'*64} if change=='manifest' else {
                'status':'late'} if change=='status' else {'artifact_state':'archived'}
            c.execute(update(service.table('vision_photo_candidates')).values(**values))
    with pytest.raises(HTTPException):replay_surface(service,**args,execute=True)


def test_audit_failure_rolls_back_rows_and_only_new_generated_copies(api):
    from project_surface_historical_replay import replay_surface
    from sqlalchemy import event
    service,args,_=prepared(api)
    before=totals(service)
    files_before={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}
    def reject_audit(conn,cursor,statement,parameters,context,executemany):
        if statement.startswith('INSERT INTO task_events'):
            raise RuntimeError('Injected final audit failure')
    event.listen(service.engine,'before_cursor_execute',reject_audit)
    try:
        with pytest.raises(RuntimeError,match='final audit'):
            replay_surface(service,**args,execute=True)
    finally:
        event.remove(service.engine,'before_cursor_execute',reject_audit)
    assert totals(service)==before
    assert {str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}==files_before


def test_preview_rejects_orphaned_storage_before_any_registration(api):
    from project_surface_historical_replay import replay_surface
    service,args,_=prepared(api)
    orphan=service.root/'sites/brea/vision/historical'/str(args['candidate_id'])/'orphan.json'
    orphan.parent.mkdir(parents=True);orphan.write_bytes(b'Unregistered evidence must be inspected')
    before=totals(service)
    for execute in (False,True):
        with pytest.raises(HTTPException) as err:replay_surface(service,**args,execute=execute)
        assert err.value.status_code==409
    assert orphan.read_bytes()==b'Unregistered evidence must be inspected'
    assert totals(service)==before


def prepared_legacy(api):
    service,args,raw=prepared(api)
    legacy=uuid4();old=datetime(2025,2,1,10,tzinfo=timezone.utc)
    row=dict(id=legacy,site_id=api[1]['site'],location_id=api[1]['location'],
        schedule_id=args['schedule_id'],observation_date=args['captured_at'].date(),
        captured_at=args['captured_at'].astimezone(timezone.utc),photo_file_id=api[1]['photo'],
        status='pending',selection_state='legacy',selection_version=0,created_at=old,updated_at=old)
    with service.engine.begin() as c:c.execute(insert(service.table('daily_records')).values(**row))
    args.update(attach_legacy_day=legacy,required_surface='wall')
    for name in ('ceiling','floor'):raw['surfaces'][name]['mean_state_confidence']=.01
    args['surface_result']=payload(raw)
    return service,args,raw,row


def test_explicit_legacy_attach_keeps_original_and_hides_other_held_surfaces(api):
    from project_surface_historical_replay import replay_surface
    from test_operating_project_api import headers
    service,args,raw,row=prepared_legacy(api)
    before=totals(service);original=args['photo_path'].read_bytes()
    with service.engine.connect() as c:
        day_before=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())
    plan=replay_surface(service,**args)
    assert plan['would_create']['daily_records']==0 and plan['would_create']['files']==3
    assert totals(service)==before
    result=replay_surface(service,**args,execute=True)
    after=totals(service)
    assert {k:after[k]-before[k] for k in before}==plan['would_create']
    assert result['daily_record_id']==str(row['id']) and result['selection_state']=='finalized'
    assert result['observations_created']==0 and args['photo_path'].read_bytes()==original
    with service.engine.connect() as c:
        day=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())
        for key in ('created_at','captured_at','photo_file_id','observation_date','location_id','schedule_id'):
            assert day[key]==day_before[key]
        assert day['updated_at'].replace(tzinfo=timezone.utc)==service.clock()
        audit=c.execute(select(service.table('task_events'))).mappings().one()
        from fastapi.encoders import jsonable_encoder
        assert audit['details']['legacy_daily_before']==jsonable_encoder(day_before)
        assert audit['details']['attach_legacy_day']==str(row['id'])
        assert audit['details']['required_surface']=='wall'
    daily=api[0].get('/api/v1/sites/brea/daily-records/'+str(row['id']),headers=headers('hq')).json()
    surfaces={r['surface']:r for r in daily['surface_measurements']}
    assert surfaces['wall']['effective_installed_fraction']==.5
    assert all(surfaces[k]['held'] is True and surfaces[k]['effective_installed_fraction'] is None
               for k in ('ceiling','floor'))
    again=replay_surface(service,**args,execute=True)
    assert again['replayed'] is True and totals(service)==after


@pytest.mark.parametrize('change',['no_attach','wrong_id','changed_capture','wrong_photo','already_analyzed','candidate','observation','review','wall_held','wall_missing_fraction','all_required'])
def test_legacy_attach_rejects_mismatches_and_prior_analysis_without_writes(api,change):
    from project_surface_historical_replay import replay_surface
    service,args,raw,row=prepared_legacy(api)
    with service.engine.begin() as c:
        if change=='changed_capture':
            c.execute(update(service.table('daily_records')).where(
                service.table('daily_records').c.id==row['id']).values(captured_at=service.clock()))
        elif change=='wrong_photo':
            c.execute(update(service.table('daily_records')).where(
                service.table('daily_records').c.id==row['id']).values(photo_file_id=api[1]['otherphoto']))
        elif change=='already_analyzed':
            c.execute(update(service.table('daily_records')).where(
                service.table('daily_records').c.id==row['id']).values(model_version_id=api[1]['model_version']))
        elif change=='candidate':
            c.execute(insert(service.table('vision_photo_candidates')).values(id=uuid4(),site_id=api[1]['site'],daily_record_id=row['id'],status='queued'))
        elif change=='observation':
            c.execute(insert(service.table('task_observations')).values(id=uuid4(),site_id=api[1]['site'],daily_record_id=row['id']))
        elif change=='review':
            c.execute(insert(service.table('task_events')).values(id=uuid4(),site_id=api[1]['site'],event_type='workflow_state',
                occurred_at=service.clock(),details={'kind':'vision_daily_review','daily_record_id':str(row['id']),'review_revision':1,'candidate_id':str(uuid4())}))
    if change=='no_attach':args['attach_legacy_day']=None
    elif change=='wrong_id':args['attach_legacy_day']=uuid4()
    elif change=='wall_held':
        raw['surfaces']['wall']['mean_state_confidence']=.01
        raw['surfaces']['ceiling']['mean_state_confidence']=.8
        args['surface_result']=payload(raw)
    elif change=='wall_missing_fraction':
        raw['surfaces']['wall']['installed_fraction']=None
        args['surface_result']=payload(raw)
    elif change=='all_required':args['required_surface']='all'
    before=totals(service);paths={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}
    with pytest.raises((HTTPException,ValueError)):replay_surface(service,**args,execute=True)
    assert totals(service)==before
    assert paths=={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}


def test_legacy_attach_audit_failure_restores_entire_old_row(api):
    from project_surface_historical_replay import replay_surface
    from sqlalchemy import event
    service,args,_,row=prepared_legacy(api)
    with service.engine.connect() as c:
        before=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())
    counts=totals(service)
    files={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}
    def reject_audit(conn,cursor,statement,parameters,context,executemany):
        if statement.startswith('INSERT INTO task_events'):raise RuntimeError('Injected attach audit failure')
    event.listen(service.engine,'before_cursor_execute',reject_audit)
    try:
        with pytest.raises(RuntimeError,match='attach audit'):
            replay_surface(service,**args,execute=True)
    finally:event.remove(service.engine,'before_cursor_execute',reject_audit)
    with service.engine.connect() as c:
        after=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())
    assert after==before and totals(service)==counts
    assert files=={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}


def test_config_select_only_role_can_execute_with_site_and_day_locks(api):
    from project_surface_historical_replay import replay_surface
    from sqlalchemy import event
    service,args,_,_=prepared_legacy(api)
    locked_tables=[]
    def config_readonly(conn,clauseelement,multiparams,params,execution_options):
        if getattr(clauseelement,'_for_update_arg',None) is not None:
            names={table.name for table in clauseelement.get_final_froms()}
            if names & {'vision_location_mappings','model_versions'}:
                raise PermissionError('Config role has SELECT only')
            locked_tables.extend(names)
    event.listen(service.engine,'before_execute',config_readonly)
    try:result=replay_surface(service,**args,execute=True)
    finally:event.remove(service.engine,'before_execute',config_readonly)
    assert result['selection_state']=='finalized'
    assert {'sites','daily_records'}<=set(locked_tables)


@pytest.mark.parametrize('point,change',[('persist','mapping'),('persist','approval'),
                                       ('persist','model'),('finalize','approval')])
def test_owner_configuration_change_rolls_back_before_commit(api,monkeypatch,point,change):
    import project_surface_historical_replay as module
    service,args,_,row=prepared_legacy(api)
    before=totals(service)
    with service.engine.connect() as c:
        old_day=dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())
    files={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}
    function='persist_surface_result' if point=='persist' else 'finalize_surface'
    original=getattr(module,function)
    def owner_change(*arguments,**keywords):
        result=original(*arguments,**keywords)
        connection=arguments[1]
        if change=='model':
            connection.execute(update(service.table('model_versions')).values(backbone='changed-by-config-owner'))
        else:
            values={'mapping_version':'owner-revised-version'} if change=='mapping' else {'auto_finalize_config_digest':'0'*64}
            connection.execute(update(service.table('vision_location_mappings')).values(**values))
        return result
    monkeypatch.setattr(module,function,owner_change)
    with pytest.raises(HTTPException) as err:module.replay_surface(service,**args,execute=True)
    assert err.value.status_code==409
    assert totals(service)==before
    assert files=={str(p):p.read_bytes() for p in service.root.rglob('*') if p.is_file()}
    with service.engine.connect() as c:
        assert dict(c.execute(select(service.table('daily_records')).where(
            service.table('daily_records').c.id==row['id'])).mappings().one())==old_day
