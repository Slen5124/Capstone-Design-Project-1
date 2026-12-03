"""The normal upload/intake API publishes verified camera originals automatically."""
import hashlib
import io
from datetime import date
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import Column, String, delete, event, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from test_operating_project_api import api, headers
from project_report_material import build_material
from project_service import digest


@pytest.fixture
def camera_api(api):
    client, ids, engine, tables, root = api
    tables['locations'].append_column(Column('camera_provider',String))
    with engine.begin() as c:
        c.exec_driver_sql('ALTER TABLE locations ADD COLUMN camera_provider VARCHAR')
        c.execute(update(tables['locations']).where(tables['locations'].c.id==ids['location']).values(
            code='oxblue-main',camera_provider='oxblue'))
    return api


def upload(camera_api, *, role='vision', format='JPEG', filename=None):
    client,ids,engine,tables,root=camera_api
    image=io.BytesIO();Image.new('RGB',(10,10),'navy').save(image,format=format)
    data=image.getvalue();sha=hashlib.sha256(data).hexdigest();file_id=uuid4()
    suffix={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[format]
    filename=filename or sha+suffix
    params={'file_id':str(file_id),'filename':filename,'purpose':'photo'}
    response=client.post('/api/v1/sites/brea/files',params=params,content=data,
        headers={**headers(role),'X-Content-SHA256':sha,'Content-Type':'application/octet-stream'})
    assert response.status_code==201,response.text
    body={'id':str(uuid4()),'location_id':str(ids['location']),'photo_file_id':str(file_id),
        'captured_at':'2025-02-20T04:15:00Z','schedule_id':str(ids['schedule']),
        'view_key':'front-wall','mapping_version':'mapping-v1'}
    return body,data,params


def post(camera_api,body,role='vision'):
    return camera_api[0].post('/api/v1/sites/brea/daily-records',json=body,headers=headers(role))


def camera_files(camera_api):
    _,_,engine,tables,_=camera_api
    with engine.connect() as c:
        return [dict(row) for row in c.execute(select(tables['files']).where(
            tables['files'].c.relative_path.like('sites/brea/camera/%'))).mappings()]


@pytest.mark.parametrize('format',['JPEG','PNG','WEBP'])
def test_normal_ingress_publishes_byte_identical_original_and_replays(camera_api,format):
    client,ids,engine,tables,root=camera_api
    body,data,params=upload(camera_api,format=format)
    first=post(camera_api,body)
    assert first.status_code==201,first.text
    aliases=camera_files(camera_api)
    assert len(aliases)==1
    alias,=aliases
    extension={'JPEG':'jpg','PNG':'png','WEBP':'webp'}[format]
    assert alias['relative_path']==f'sites/brea/camera/oxblue-main/20250219-201500.{extension}'
    assert alias['id']!=UUID(body['photo_file_id'])
    assert (root/alias['relative_path']).read_bytes()==data
    preview=client.get(f"/api/v1/sites/brea/files/{alias['id']}",headers=headers('field'))
    assert preview.status_code==200,preview.text
    assert preview.content==data
    with engine.connect() as c:
        source=c.execute(select(tables['files']).where(tables['files'].c.id==UUID(body['photo_file_id']))).mappings().one()
        assert source['relative_path']==f"sites/brea/uploads/{body['photo_file_id']}_{params['filename']}"
        assert (root/source['relative_path']).read_bytes()==data
        candidate=c.execute(select(tables['vision_photo_candidates'])).mappings().one()
        daily=c.execute(select(tables['daily_records']).where(tables['daily_records'].c.id==UUID(first.json()['daily_record_id']))).mappings().one()
        assert candidate['photo_file_id']==daily['photo_file_id']==alias['id']
        assert candidate['request_digest']==digest(body)
        assert candidate['source_sha256']==hashlib.sha256(data).hexdigest()
        assert candidate['status']=='queued' and candidate['attempt_count']==0 and candidate['result_file_id'] is None
        assert c.execute(select(func.count()).select_from(tables['task_observations'])).scalar_one()==0
        assert c.execute(select(func.count()).select_from(tables['task_events'])).scalar_one()==0
        ctx={'site':dict(c.execute(select(tables['sites']).where(tables['sites'].c.id==ids['site'])).mappings().one()),
             'schedule':dict(c.execute(select(tables['schedules'])).mappings().one())}
        material=build_material(client.app.state.project_service,c,ctx,date(2025,2,17))
        assert [(row['date'],row['file_id']) for row in material['daily_site_photos']]==[('2025-02-19',str(alias['id']))]
    exact=post(camera_api,body);same=post(camera_api,{**body,'id':str(uuid4())})
    assert exact.status_code==same.status_code==200
    assert exact.json()['candidate_id']==same.json()['candidate_id']==first.json()['candidate_id']
    assert len(camera_files(camera_api))==1
    replay=client.post('/api/v1/sites/brea/files',params=params,content=data,
        headers={**headers('vision'),'X-Content-SHA256':hashlib.sha256(data).hexdigest(),
                 'Content-Type':'application/octet-stream'})
    assert replay.status_code==200,replay.text


@pytest.mark.parametrize('case',['other_provider','demo','field_owned','task_name','nonmachine'])
def test_intake_does_not_promote_task_demo_or_untrusted_uploads(camera_api,case):
    _,ids,engine,tables,_=camera_api
    body,_,_=upload(camera_api,role='field' if case=='field_owned' else 'vision',
        filename='task-reference.jpg' if case=='task_name' else None)
    with engine.begin() as c:
        if case=='other_provider':c.execute(update(tables['locations']).values(camera_provider='other'))
        if case=='demo':c.execute(update(tables['locations']).values(code='demo-overview'))
    response=post(camera_api,body,role='field' if case=='nonmachine' else 'vision')
    assert response.status_code==(403 if case=='nonmachine' else 201),response.text
    assert camera_files(camera_api)==[]


@pytest.mark.parametrize('case',['bad_sha','future_date','no_timezone','wrong_mapping','missing_link','wrong_site'])
def test_existing_intake_boundaries_reject_before_camera_publication(camera_api,case):
    _,ids,engine,tables,root=camera_api
    body,_,params=upload(camera_api)
    with engine.begin() as c:
        if case=='bad_sha':(root/f"sites/brea/uploads/{body['photo_file_id']}_{params['filename']}").write_bytes(b'changed')
        if case=='future_date':body['captured_at']='2025-02-21T10:00:00-08:00'
        if case=='no_timezone':body['captured_at']='2025-02-19T20:15:00'
        if case=='wrong_mapping':body['view_key']='other-camera'
        if case=='missing_link':c.execute(delete(tables['schedule_task_locations']))
        if case=='wrong_site':c.execute(update(tables['locations']).values(site_id=ids['other']))
    response=post(camera_api,body)
    assert response.status_code in {404,409,422},response.text
    assert camera_files(camera_api)==[]
    with engine.connect() as c:
        assert c.execute(select(func.count()).select_from(tables['vision_photo_candidates'])).scalar_one()==0


@pytest.mark.parametrize('stage',['alias_insert','candidate_insert','commit'])
def test_camera_publication_rolls_back_new_storage_and_metadata(camera_api,stage):
    _,_,engine,tables,root=camera_api
    body,_,_=upload(camera_api)
    def fail_statement(conn,cursor,statement,parameters,context,executemany):
        if ((stage=='alias_insert' and statement.startswith('INSERT INTO files')) or
                (stage=='candidate_insert' and statement.startswith('INSERT INTO vision_photo_candidates'))):
            raise SQLAlchemyError('injected rollback boundary')
    def fail_commit(conn):
        raise SQLAlchemyError('injected commit failure')
    name='commit' if stage=='commit' else 'before_cursor_execute'
    callback=fail_commit if stage=='commit' else fail_statement
    event.listen(engine,name,callback)
    try:
        response=post(camera_api,body)
    finally:
        event.remove(engine,name,callback)
    assert response.status_code==503,response.text
    assert camera_files(camera_api)==[]
    assert not list((root/'sites/brea/camera').rglob('*.jpg')) if (root/'sites/brea/camera').exists() else True
    with engine.connect() as c:
        assert c.execute(select(func.count()).select_from(tables['vision_photo_candidates'])).scalar_one()==0


def test_camera_timestamp_collision_never_overwrites_different_bytes(camera_api):
    _,_,_,_,root=camera_api
    body,_,_=upload(camera_api)
    target=root/'sites/brea/camera/oxblue-main/20250219-201500.jpg'
    target.parent.mkdir(parents=True);target.write_bytes(b'existing-different-original')
    response=post(camera_api,body)
    assert response.status_code==409,response.text
    assert target.read_bytes()==b'existing-different-original'
    assert camera_files(camera_api)==[]
