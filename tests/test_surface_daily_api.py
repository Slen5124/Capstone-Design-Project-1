from uuid import uuid4
import base64
import hashlib
import json
import io
import pytest
from sqlalchemy import update, select
from test_operating_project_api import api, headers


def surface_mapping(api):
    c,ids,engine,tables,root=api
    targets=[{'target_key':'surface.'+surface,'surface_type':surface,
              'measurement_scope':'semantic_detected_surface_union','task_id':None}
             for surface in ['wall','ceiling','floor']]
    with engine.begin() as conn:
        conn.execute(update(tables['vision_location_mappings']).where(
            tables['vision_location_mappings'].c.id==ids['mapping']).values(
                target_map=targets,quality_policy_version='surface-selection-v1'))
        from project_vision_approval import mapping_config_digest
        mapping=dict(conn.execute(select(tables['vision_location_mappings']).where(
            tables['vision_location_mappings'].c.id==ids['mapping'])).mappings().one())
        conn.execute(update(tables['vision_location_mappings']).where(
            tables['vision_location_mappings'].c.id==ids['mapping']).values(
                auto_finalize_config_digest=mapping_config_digest(mapping)))
        from PIL import Image
        image=Image.new('RGB',(32,32))
        image.putdata([(64,64,64) if (x+y)%2 else (192,192,192)
                       for y in range(32) for x in range(32)])
        path=root/'sites/brea/photo.jpg';image.save(path,format='JPEG')
        conn.execute(update(tables['files']).where(tables['files'].c.id==ids['photo']).values(
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),size_bytes=path.stat().st_size))
    return targets


def test_surface_only_intake_needs_no_external_roi_or_fake_task(api):
    surface_mapping(api)
    c,ids,*_=api
    body={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'front-wall','mapping_version':'mapping-v1'}
    response=c.post('/api/v1/sites/brea/daily-records',json=body,headers=headers('vision'))
    assert response.status_code==201,response.text
    assert response.json()['candidate_status']=='queued'
    assert c.get('/api/v1/sites/brea/vision-jobs?analysis_mode=invalid',headers=headers('vision')).status_code==422
    surface_queue=c.get('/api/v1/sites/brea/vision-jobs?analysis_mode=surface',headers=headers('vision'))
    assert [x['candidate_id'] for x in surface_queue.json()['items']]==[response.json()['candidate_id']]
    assert c.get('/api/v1/sites/brea/vision-jobs?analysis_mode=fixed_roi',headers=headers('vision')).json()['items']==[]
    assert c.get('/api/v1/sites/brea/vision-jobs',headers=headers('vision')).json()['items']==[]
    claimed=c.post('/api/v1/sites/brea/vision-jobs/'+response.json()['candidate_id']+'/claim',
        json={'id':str(uuid4()),'worker_id':'surface-worker'},headers=headers('vision'))
    assert claimed.status_code==200,claimed.text
    assert claimed.json()['measurement_scope']=='semantic_detected_surface_union'
    assert all(x['task_id'] is None and 'roi' not in x for x in claimed.json()['target_map'])


@pytest.mark.parametrize('change_policy,late',[(False,False),(True,False),(False,True),(False,'submit')])
def test_surface_result_stores_original_bytes_and_separate_link_projection(api,change_policy,late):
    surface_mapping(api)
    c,ids,engine,tables,root=api
    intake={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(ids['photo']),
          'captured_at':'2025-02-19T20:15:00-08:00','schedule_id':str(ids['schedule']),
          'view_key':'front-wall','mapping_version':'mapping-v1'}
    first=c.post('/api/v1/sites/brea/daily-records',json=intake,headers=headers('vision'))
    assert first.status_code==201,first.text
    candidate_id=first.json()['candidate_id']; claim_id=str(uuid4())
    url='/api/v1/sites/brea/vision-jobs/'+candidate_id
    claim=c.post(url+'/claim',json={'id':claim_id,'worker_id':'surface-worker'},headers=headers('vision')).json()
    raw={'schema_version':'aloha-vision-service/1.0','status':'completed','roi_required':False,'inference_id':'fixture-inference',
         'source':{'sha256':claim['source_sha256'],'reference_id':candidate_id},
         'model':{'checkpoint_sha256':'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f'},
         'quality':{'review_required':False,'flags':[]},'artifacts':{},'surfaces':{}}
    for surface in ['wall','ceiling','floor']:
        raw['surfaces'][surface]={'surface':surface,'detected_surface_pixels':1000,'installed_pixels':475,
            'not_installed_pixels':475,'occluded_pixels':50,'invalid_prediction_pixels':0,
            'other_surface_or_non_target_pixels':0,'state_classified_fraction_of_detected_surface':.95,
            'mean_state_confidence':.8,'installed_fraction':.5,'status':'estimated','reasons':[]}
    from PIL import Image
    stream=io.BytesIO();Image.new('L',(16,16),255).save(stream,format='PNG')
    mask=stream.getvalue();mask_sha=hashlib.sha256(mask).hexdigest()
    raw['artifacts']['wall_surface_mask']={'filename':'wall_surface_mask.png',
        'url':'/v1/results/fixture-inference/files/wall_surface_mask.png'}
    data=json.dumps(raw,indent=2).encode();sha=hashlib.sha256(data).hexdigest()
    body={'claim_id':claim_id,'status':'succeeded','input_fingerprint':claim['input_fingerprint'],
          'surface_result':{'raw_result':raw,'raw_result_sha256':sha,
             'raw_result_bytes_base64':base64.b64encode(data).decode(),'selection_quality':{},
             'artifacts':[{'artifact_key':'wall_surface_mask','filename':'wall_surface_mask.png',
                'size_bytes':len(mask),'sha256':mask_sha,'bytes_base64':base64.b64encode(mask).decode()}]}}
    if late == 'submit':
        from datetime import datetime, timezone
        c.app.state.project_service.clock=lambda:datetime(2025,2,20,10,1,tzinfo=timezone.utc)
        with engine.begin() as conn:
            conn.execute(update(tables['vision_photo_candidates']).where(
                tables['vision_photo_candidates'].c.id==__import__('uuid').UUID(candidate_id)).values(
                    claim_expires_at=datetime(2025,2,20,10,15,tzinfo=timezone.utc)))
    result=c.post(url+'/result',json=body,headers=headers('vision'))
    assert result.status_code==200,result.text
    assert result.json()['status']==('late' if late=='submit' else 'succeeded')
    again=c.post(url+'/result',json=body,headers=headers('vision'))
    assert again.status_code==200,again.text
    with engine.connect() as conn:
        raw_files=conn.execute(select(tables['files']).where(tables['files'].c.sha256==sha)).mappings().all()
        assert len(raw_files)==1
        assert (root/raw_files[0]['relative_path']).read_bytes()==data
        file=conn.execute(select(tables['files']).where(
            tables['files'].c.id==__import__('uuid').UUID(result.json()['result_file_id']))).mappings().one()
        projection=json.loads((root/file['relative_path']).read_bytes())
        assert projection['schema_version']=='vision-surface-projection/1'
        assert projection['raw_result_sha256']==sha
        artifact_file=conn.execute(select(tables['files']).where(tables['files'].c.sha256==mask_sha)).mappings().one()
        assert artifact_file['kind']=='vision_artifact'
        assert (root/artifact_file['relative_path']).read_bytes()==mask
        if late == 'submit':
            assert '/archive/' in artifact_file['relative_path']
    daily_url='/api/v1/sites/brea/daily-records/'+first.json()['daily_record_id']
    if late:
        with engine.begin() as conn:
            conn.execute(update(tables['vision_photo_candidates']).where(
                tables['vision_photo_candidates'].c.id==__import__('uuid').UUID(candidate_id)).values(status='late'))
    if change_policy:
        with engine.begin() as conn:
            conn.execute(update(tables['vision_location_mappings']).where(
                tables['vision_location_mappings'].c.id==ids['mapping']).values(quality_policy_version='surface-selection-v2'))
            from project_vision_approval import mapping_config_digest
            mapping=dict(conn.execute(select(tables['vision_location_mappings']).where(
                tables['vision_location_mappings'].c.id==ids['mapping'])).mappings().one())
            conn.execute(update(tables['vision_location_mappings']).where(
                tables['vision_location_mappings'].c.id==ids['mapping']).values(
                    auto_finalize_config_digest=mapping_config_digest(mapping)))
    daily=c.get(daily_url,headers=headers('hq')).json()
    finalized=c.post(daily_url+'/finalize',headers=headers('vision'),json={
        'id':str(uuid4()),'expected_selection_version':0,'candidates_digest':daily['candidates_digest']})
    assert finalized.status_code==200,finalized.text
    assert finalized.json()['measurement_scope']=='semantic_detected_surface_union'
    assert finalized.json()['selection_state']==('held' if change_policy or late else 'finalized')
    assert finalized.json()['selected_candidate_is_official'] is (not change_policy and not late)
    if change_policy:
        assert finalized.json()['hold_reason']=='mapping_changed'
    assert finalized.json()['observations_created']==0
    with engine.connect() as conn:
        artifact_file=conn.execute(select(tables['files']).where(tables['files'].c.sha256==mask_sha)).mappings().one()
        assert '/temp/' not in artifact_file['relative_path']
        assert (root/artifact_file['relative_path']).read_bytes()==mask
    assert not list((root/'sites/brea/vision/temp').rglob('*.png'))
    assert not list((root/'sites/brea/vision/temp').rglob('*.json'))


def test_surface_result_receipt_survives_timeout_then_archives_without_selection_change(api):
    """An unexpired processing lease remains verifiable after the daily hold."""
    surface_mapping(api)
    c, ids, engine, tables, root = api
    intake = {'id': str(uuid4()), 'location_id': str(ids['location']),
              'photo_file_id': str(ids['photo']),
              'captured_at': '2025-02-19T20:15:00-08:00',
              'schedule_id': str(ids['schedule']), 'view_key': 'front-wall',
              'mapping_version': 'mapping-v1'}
    accepted = c.post('/api/v1/sites/brea/daily-records', json=intake,
                      headers=headers('vision'))
    assert accepted.status_code == 201, accepted.text
    candidate_id = accepted.json()['candidate_id']
    daily_id = accepted.json()['daily_record_id']
    claim_id = str(uuid4())
    job_url = f'/api/v1/sites/brea/vision-jobs/{candidate_id}'
    claimed = c.post(job_url + '/claim',
                     json={'id': claim_id, 'worker_id': 'surface-worker'},
                     headers=headers('vision'))
    assert claimed.status_code == 200, claimed.text
    claim = claimed.json()

    # The closer runs at 02:01 local (after the 02:00 deadline), but the
    # worker's original 15-minute lease is still alive until 02:15 local.
    from datetime import datetime, timezone
    now = datetime(2025, 2, 20, 10, 1, tzinfo=timezone.utc)
    lease_expiry = datetime(2025, 2, 20, 10, 15, tzinfo=timezone.utc)
    c.app.state.project_service.clock = lambda: now
    with engine.begin() as conn:
        conn.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == __import__('uuid').UUID(candidate_id)
        ).values(claim_expires_at=lease_expiry))

    raw = {
        'schema_version': 'aloha-vision-service/1.0', 'status': 'completed',
        'roi_required': False, 'inference_id': 'timeout-receipt-inference',
        'source': {'sha256': claim['source_sha256'], 'reference_id': candidate_id},
        'model': {'checkpoint_sha256':
                  'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f'},
        'quality': {'review_required': False, 'flags': []},
        'artifacts': {}, 'surfaces': {},
    }
    for surface in ['wall', 'ceiling', 'floor']:
        raw['surfaces'][surface] = {
            'surface': surface, 'detected_surface_pixels': 1000,
            'installed_pixels': 475, 'not_installed_pixels': 475,
            'occluded_pixels': 50, 'invalid_prediction_pixels': 0,
            'other_surface_or_non_target_pixels': 0,
            'state_classified_fraction_of_detected_surface': .95,
            'mean_state_confidence': .8, 'installed_fraction': .5,
            'status': 'estimated', 'reasons': [],
        }
    from PIL import Image
    stream = io.BytesIO()
    Image.new('L', (16, 16), 255).save(stream, format='PNG')
    mask = stream.getvalue()
    mask_sha = hashlib.sha256(mask).hexdigest()
    raw['artifacts']['wall_surface_mask'] = {
        'filename': 'wall_surface_mask.png',
        'url': '/v1/results/timeout-receipt-inference/files/wall_surface_mask.png',
    }
    raw_bytes = json.dumps(raw, indent=2).encode()
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()
    body = {
        'claim_id': claim_id, 'status': 'succeeded',
        'input_fingerprint': claim['input_fingerprint'],
        'surface_result': {
            'raw_result': raw, 'raw_result_sha256': raw_sha,
            'raw_result_bytes_base64': base64.b64encode(raw_bytes).decode(),
            'selection_quality': {},
            'artifacts': [{
                'artifact_key': 'wall_surface_mask',
                'filename': 'wall_surface_mask.png', 'size_bytes': len(mask),
                'sha256': mask_sha, 'bytes_base64': base64.b64encode(mask).decode(),
            }],
        },
    }
    result_url = job_url + '/result'

    first_daily = c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',
                        headers=headers('hq'))
    assert first_daily.status_code == 200, first_daily.text
    first_close = c.post(
        f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        headers=headers('vision'),
        json={'id': str(uuid4()), 'expected_selection_version': 0,
              'candidates_digest': first_daily.json()['candidates_digest']},
    )
    assert first_close.status_code == 409, first_close.text
    with engine.connect() as conn:
        timed_out = conn.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == __import__('uuid').UUID(candidate_id)
        )).mappings().one()
    assert timed_out['status'] == 'failed'
    assert timed_out['error_code'] == 'inference_timeout'
    assert timed_out['claim_id'] is None
    assert timed_out['claim_owner'] is None
    assert timed_out['claim_expires_at'] is None
    receipt = timed_out['quality_summary']['timeout_claim_receipt']
    assert receipt['claim_id'] == claim_id
    assert receipt['claim_owner'] == 'surface-worker'
    assert receipt['claim_expires_at'] == lease_expiry.isoformat()
    assert receipt['input_fingerprint'] == claim['input_fingerprint']
    assert receipt['source_sha256'] == claim['source_sha256']

    held_daily = c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',
                       headers=headers('hq'))
    assert held_daily.status_code == 200, held_daily.text
    held_close = c.post(
        f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        headers=headers('vision'),
        json={'id': str(uuid4()), 'expected_selection_version': 0,
              'candidates_digest': held_daily.json()['candidates_digest']},
    )
    assert held_close.status_code == 200, held_close.text
    assert held_close.json()['selection_state'] == 'held'
    assert held_close.json()['selected_candidate_id'] is None
    assert held_close.json()['hold_reason'] == 'no_successful_inference'

    late = c.post(result_url, json=body, headers=headers('vision'))
    assert late.status_code == 200, late.text
    assert late.json()['status'] == 'late'
    replay = c.post(result_url, json=body, headers=headers('vision'))
    assert replay.status_code == 200, replay.text
    assert replay.json()['status'] == 'late'
    wrong_claim = c.post(result_url,
                         json={**body, 'claim_id': str(uuid4())},
                         headers=headers('vision'))
    assert wrong_claim.status_code == 409, wrong_claim.text

    final_daily = c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',
                        headers=headers('hq'))
    assert final_daily.status_code == 200, final_daily.text
    assert final_daily.json()['selection_state'] == 'held'
    assert final_daily.json()['selected_candidate_id'] is None
    assert final_daily.json()['selection_version'] == held_close.json()['selection_version']
    with engine.connect() as conn:
        candidate = conn.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == __import__('uuid').UUID(candidate_id)
        )).mappings().one()
        archived_files = conn.execute(select(tables['files']).where(
            tables['files'].c.sha256.in_([raw_sha, mask_sha])
        )).mappings().all()
    assert candidate['status'] == 'late'
    assert candidate['claim_id'] is None
    assert candidate['claim_expires_at'] is None
    assert candidate['artifact_state'] == 'archived'
    archive_expires_at = candidate['archive_expires_at'].replace(tzinfo=timezone.utc)
    assert archive_expires_at > now + __import__('datetime').timedelta(days=13)
    assert len(archived_files) == 2
    assert all('/vision/archive/' in row['relative_path'] for row in archived_files)


def test_surface_timeout_queued_candidate_has_no_late_result_authority(api):
    surface_mapping(api)
    c, ids, engine, tables, _ = api
    accepted = c.post('/api/v1/sites/brea/daily-records', json={
        'id': str(uuid4()), 'location_id': str(ids['location']),
        'photo_file_id': str(ids['photo']),
        'captured_at': '2025-02-19T20:15:00-08:00',
        'schedule_id': str(ids['schedule']), 'view_key': 'front-wall',
        'mapping_version': 'mapping-v1'}, headers=headers('vision'))
    assert accepted.status_code == 201, accepted.text
    candidate_id = accepted.json()['candidate_id']
    daily_id = accepted.json()['daily_record_id']
    from datetime import datetime, timezone
    now = datetime(2025, 2, 20, 10, 1, tzinfo=timezone.utc)
    c.app.state.project_service.clock = lambda: now
    daily = c.get(f'/api/v1/sites/brea/daily-records/{daily_id}',
                  headers=headers('hq')).json()
    closed = c.post(f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
                    json={'id': str(uuid4()), 'expected_selection_version': 0,
                          'candidates_digest': daily['candidates_digest']},
                    headers=headers('vision'))
    assert closed.status_code == 409, closed.text
    with engine.connect() as conn:
        candidate = conn.execute(select(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == __import__('uuid').UUID(candidate_id)
        )).mappings().one()
    assert candidate['status'] == 'failed'
    assert candidate['error_code'] == 'inference_timeout'
    assert candidate['claim_id'] is None
    assert candidate['claim_owner'] is None
    assert candidate['claim_expires_at'] is None
    rejected = c.post(
        f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',
        json={'claim_id': str(uuid4()), 'status': 'failed',
              'input_fingerprint': candidate['input_fingerprint'],
              'error_code': 'worker_error'},
        headers=headers('vision'))
    assert rejected.status_code == 409, rejected.text


def test_surface_result_rejects_expired_processing_claim(api):
    surface_mapping(api)
    c, ids, engine, tables, _ = api
    accepted = c.post('/api/v1/sites/brea/daily-records', json={
        'id': str(uuid4()), 'location_id': str(ids['location']),
        'photo_file_id': str(ids['photo']),
        'captured_at': '2025-02-19T20:15:00-08:00',
        'schedule_id': str(ids['schedule']), 'view_key': 'front-wall',
        'mapping_version': 'mapping-v1'}, headers=headers('vision'))
    assert accepted.status_code == 201, accepted.text
    candidate_id = accepted.json()['candidate_id']
    claim_id = str(uuid4())
    claim = c.post(
        f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim',
        json={'id': claim_id, 'worker_id': 'surface-worker'},
        headers=headers('vision'))
    assert claim.status_code == 200, claim.text
    from datetime import datetime, timezone
    now = datetime(2025, 2, 20, 10, 1, tzinfo=timezone.utc)
    c.app.state.project_service.clock = lambda: now
    with engine.begin() as conn:
        conn.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == __import__('uuid').UUID(candidate_id)
        ).values(claim_expires_at=datetime(2025, 2, 20, 9, 59, tzinfo=timezone.utc)))
    rejected = c.post(
        f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',
        json={'claim_id': claim_id, 'status': 'failed',
              'input_fingerprint': claim.json()['input_fingerprint'],
              'error_code': 'worker_error'},
        headers=headers('vision'))
    assert rejected.status_code == 409, rejected.text
