import hashlib
from uuid import UUID, uuid4

from sqlalchemy import insert, select, update
from test_operating_project_api import api, headers, base


def seed(api):
    client, ids, engine, tables, root = api
    candidate_id, file_id = uuid4(), uuid4()
    data = b'{"schema_version":"aloha-vision-service/1.0"}'
    key = 'sites/brea/review-test.json'
    (root / key).write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    with engine.begin() as c:
        c.execute(insert(tables['files']).values(id=file_id,site_id=ids['site'],
            relative_path=key,kind='vision_result_json',size_bytes=len(data),sha256=sha,
            status='ready',visibility='internal'))
        c.execute(update(tables['daily_records']).where(tables['daily_records'].c.id==ids['daily']).values(
            schedule_id=ids['schedule'],selection_state='collecting',selection_version=0))
        c.execute(insert(tables['vision_photo_candidates']).values(id=candidate_id,site_id=ids['site'],
            daily_record_id=ids['daily'],photo_file_id=ids['photo'],mapping_id=ids['mapping'],
            model_version_id=ids['model_version'],captured_at=client.app.state.project_service.clock(),
            result_file_id=file_id,manifest_sha256=sha,status='succeeded',
            quality_summary={'eligible':True,'raw_result_sha256':sha}))
    body={'id':str(uuid4()),'candidate_id':str(candidate_id),'expected_selection_version':0,
          'raw_result_sha256':sha,'outcome':'reject','body':'가려진 영역을 과대 평가함'}
    return '/api/v1/sites/brea/daily-records/'+str(ids['daily'])+'/reviews',body


def test_hq_rejects_taskless_daily_evidence_and_replays_without_destroying_source(api):
    url,body=seed(api)
    c,ids,engine,tables,root=api
    first=c.post(url,json=body,headers=headers('hq'))
    assert first.status_code==201,first.text
    assert first.json()['review_state']=='rejected'
    again=c.post(url,json=body,headers=headers('hq'))
    assert again.status_code==200,again.text
    assert again.json()==first.json()
    detail=c.get(url.removesuffix('/reviews'),headers=headers('hq'))
    assert detail.status_code==200,detail.text
    assert detail.json()['review_state']=='rejected'
    assert detail.json()['selected_candidate_is_official'] is False
    assert detail.json()['effective_installed_fraction'] is None
    with engine.connect() as conn:
        events=conn.execute(select(tables['task_events'])).mappings().all()
        assert len(events)==1
        assert events[0]['task_id'] is None
        assert events[0]['details']['kind']=='vision_daily_review'
        candidate=conn.execute(select(tables['vision_photo_candidates'])).mappings().one()
        assert candidate['status']=='succeeded'
        assert (root/'sites/brea/review-test.json').exists()


def test_daily_review_scope_reason_and_stale_result_are_checked(api):
    url,body=seed(api)
    c,*_=api
    assert c.post(url,json=body,headers=headers('field')).status_code==403
    assert c.post(url,json={**body,'body':' '},headers=headers('hq')).status_code==422
    assert c.post(url,json={**body,'expected_selection_version':1},headers=headers('hq')).status_code==409
    assert c.post(url,json={**body,'raw_result_sha256':'f'*64},headers=headers('hq')).status_code==409


def test_task_observation_rejection_removes_effective_ratio_but_preserves_raw(api):
    c,ids,engine,tables,_=api
    observation_id=uuid4()
    with engine.begin() as conn:
        conn.execute(insert(tables['task_observations']).values(id=observation_id,site_id=ids['site'],
            schedule_id=ids['schedule'],task_id=ids['task'],daily_record_id=ids['daily'],
            target_key='surface.wall',view_key='camera',revision=1,installed_ratio=0.5,
            status='observed',created_at=c.app.state.project_service.clock()))
    task_url=base(ids)+'/tasks/'+str(ids['task'])
    response=c.post(task_url+'/reviews',headers=headers('hq'),json={
        'id':str(uuid4()),'observation_id':str(observation_id),'outcome':'reject','body':'가림 오류'})
    assert response.status_code==201,response.text
    response=c.get(task_url,headers=headers('hq'))
    assert response.status_code==200,response.text
    assert response.json()['status']=='rejected'
    observation=response.json()['observations'][0]
    assert observation['installed_ratio']==0.5
    assert observation['effective_installed_ratio'] is None
    assert observation['review_state']=='rejected'


def test_daily_projection_exposes_policy_hold_without_changing_raw_measurement(api):
    from project_daily_review import daily_review_projection
    c,ids,engine,_,_=api
    candidate={'quality_summary':{'eligible':True,'surface_measurements':[
        {'surface':'ceiling','status':'estimated','held':False,'installed_fraction':.5,'reasons':[]}],
        'surfaces':{'ceiling':{'held':True,'reasons':['state_confidence_below_selection_threshold']}}}}
    with engine.connect() as conn:
        result=daily_review_projection(c.app.state.project_service,conn,ids['site'],ids['daily'],candidate)
    surface=result['surface_measurements'][0]
    assert surface['held'] is True
    assert 'state_confidence_below_selection_threshold' in surface['reasons']
    assert surface['installed_fraction']==.5
    assert surface['effective_installed_fraction'] is None


def _eligible_surface_quality(sha):
    return {
        'eligible': True, 'raw_result_sha256': sha,
        'measurement_scope': 'semantic_detected_surface_union',
        'mapping_role': 'surface_context',
        'surface_measurements': [
            {'surface': 'wall', 'status': 'estimated', 'held': False,
             'installed_fraction': .5, 'reasons': []}],
        'surfaces': {'wall': {'held': False, 'reasons': []}},
    }


def test_nonofficial_projection_preserves_raw_but_holds_effective_fraction(api):
    url, body = seed(api)
    c, ids, engine, tables, _ = api
    with engine.begin() as conn:
        conn.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == UUID(body['candidate_id'])).values(
                quality_summary=_eligible_surface_quality(body['raw_result_sha256'])))
    from project_daily_review import daily_review_projection
    with engine.connect() as conn:
        candidate = conn.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == UUID(body['candidate_id']))).mappings().one()
        provisional = daily_review_projection(c.app.state.project_service, conn, ids['site'], ids['daily'],
                                              candidate, official=False)
        official = daily_review_projection(c.app.state.project_service, conn, ids['site'], ids['daily'],
                                           candidate, official=True)
    held_surface = provisional['surface_measurements'][0]
    assert provisional['review_state'] == 'not_reviewed'
    assert provisional.get('hold_reason') is None
    assert held_surface['installed_fraction'] == .5
    assert held_surface['effective_installed_fraction'] is None
    assert held_surface['held'] is True
    assert 'not_official_selection' in held_surface['reasons']
    assert official['surface_measurements'][0]['effective_installed_fraction'] == .5
    assert official['surface_measurements'][0]['held'] is False


def test_collecting_surface_candidate_list_and_detail_share_nonofficial_hold_projection(api):
    url, body = seed(api)
    c, ids, engine, tables, _ = api
    with engine.begin() as conn:
        conn.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == UUID(body['candidate_id'])).values(
                quality_summary=_eligible_surface_quality(body['raw_result_sha256'])))
    params = {'schedule_id': str(ids['schedule']), 'date_from': '2025-02-20', 'date_to': '2025-02-20'}
    listing = c.get('/api/v1/sites/brea/daily-records', params=params, headers=headers('hq'))
    detail = c.get(url.removesuffix('/reviews'), headers=headers('hq'))
    assert listing.status_code == 200, listing.text
    assert detail.status_code == 200, detail.text
    listed = listing.json()['items'][0]
    listed_surface = listed['surface_measurements'][0]
    detail_surface = detail.json()['surface_measurements'][0]
    assert listed['selected_candidate_is_official'] is False
    assert detail.json()['selected_candidate_is_official'] is False
    assert listed['review_state'] == detail.json()['review_state'] == 'not_reviewed'
    assert listed['hold_reason'] == detail.json()['hold_reason'] == 'site_accuracy_not_approved'
    assert listed_surface['installed_fraction'] == detail_surface['installed_fraction'] == .5
    assert listed_surface['effective_installed_fraction'] is None
    assert detail_surface['effective_installed_fraction'] is None
    assert listed_surface['held'] is detail_surface['held'] is True
    assert 'not_official_selection' in listed_surface['reasons']
    assert 'not_official_selection' in detail_surface['reasons']
