"""Daily cards accept only registered OxBlue originals, never task evidence."""
import hashlib
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, insert, select, update

from test_surface_report_material import material_fixture, build_material

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer


@pytest.fixture
def camera_fixture(material_fixture):
    engine, service, ctx = material_fixture
    locations = service.table('locations')
    with engine.begin() as c:
        for table in ('task_observations', 'vision_photo_candidates', 'daily_records'):
            c.execute(delete(service.table(table)))
        c.execute(update(locations).values(camera_provider='oxblue'))
    return engine, service, ctx


def add_photo(c, service, ctx, stamp, *, location_code='oxblue-main', provider='oxblue',
              relative=None, file_site=None, location_site=None, record_day=None, schedule_id=None):
    location_id, file_id, daily_id = uuid4(), uuid4(), uuid4()
    local = stamp.astimezone(ZoneInfo(ctx['site']['timezone']))
    relative = relative or f"sites/{ctx['site']['code']}/camera/{location_code}/{local:%Y%m%d-%H%M%S}.jpg"
    content = f'{file_id}:original-full-frame'.encode()
    path = service.root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    c.execute(insert(service.table('locations')).values(id=location_id,
        site_id=location_site or ctx['site']['id'], code=location_code,
        name=location_code, camera_provider=provider))
    c.execute(insert(service.table('files')).values(id=file_id,
        site_id=file_site or ctx['site']['id'], relative_path=relative, kind='photo',
        size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(),
        status='ready', visibility='internal', created_at=service.clock()))
    c.execute(insert(service.table('daily_records')).values(id=daily_id,
        site_id=ctx['site']['id'], location_id=location_id, photo_file_id=file_id,
        observation_date=record_day or local.date(), captured_at=stamp.astimezone(timezone.utc),
        schedule_id=schedule_id or ctx['schedule']['id'], selection_state='legacy'))
    return str(file_id), daily_id


def test_actual_las_vegas_demo_task_closeups_never_fill_daily(camera_fixture):
    engine, service, ctx = camera_fixture
    ctx['site']['code'] = 'las-vegas'
    service._now = datetime(2026,12,2,18,tzinfo=timezone.utc)
    with engine.begin() as c:
        c.execute(update(service.table('schedule_tasks')).values(start=date(2025,9,16),finish=date(2025,9,19)))
        for day in (17, 19):
            add_photo(c, service, ctx, datetime(2025, 9, day, 20, tzinfo=timezone.utc),
                location_code='demo-midpoint-overview-20261202', provider=None,
                relative=f'sites/las-vegas/uploads/LV-v002-W06-task-{day}-reference.jpg')
        task_id = c.execute(select(service.table('schedule_tasks').c.id)).scalar_one()
        task_file, _ = add_photo(c, service, ctx, datetime(2025, 9, 17, 21, tzinfo=timezone.utc),
            location_code='demo-photoreal-overview-20261202', provider=None,
            relative='sites/las-vegas/uploads/DEMO-task-photo.png')
        c.execute(insert(service.table('task_events')).values(id=uuid4(), site_id=ctx['site']['id'],
            schedule_id=ctx['schedule']['id'], task_id=task_id, event_type='submission',
            occurred_at=service.clock(), body='Task evidence remains available', details={
                'captured_at':'2025-09-17T21:00:00+00:00', 'photo_file_ids':[task_file],
                'progress_percent':50}))
    with engine.connect() as c:
        payload = build_material(service, c, ctx, date(2025, 9, 15))
    assert payload['daily_site_photos'] == []
    assert len([x for x in payload['asset_issues'] if x['reason']=='daily_photo_unavailable']) == 5
    assert payload['tasks'][0]['photos'][0]['file_id'] == task_file


def test_las_vegas_original_keeps_actual_local_day_and_does_not_fill_other_days(camera_fixture):
    engine, service, ctx = camera_fixture
    ctx['site']['code'] = 'las-vegas'
    service._now = datetime(2026,12,2,18,tzinfo=timezone.utc)
    with engine.begin() as c:
        file_id,_ = add_photo(c,service,ctx,datetime.fromisoformat('2025-09-17T23:23:40-07:00'),
            location_code='oxblue-las-vegas')
    with engine.connect() as c:
        payload=build_material(service,c,ctx,date(2025,9,15))
    assert [(row['date'],row['file_id']) for row in payload['daily_site_photos']] == [('2025-09-17',file_id)]
    assert [row['date'] for row in payload['asset_issues'] if row['reason']=='daily_photo_unavailable'] == [
        '2025-09-15','2025-09-16','2025-09-18','2025-09-19']


def test_all_five_brea_weekdays_keep_only_camera_originals(camera_fixture):
    engine, service, ctx = camera_fixture
    expected = []
    with engine.begin() as c:
        for day in range(17, 22):
            file_id, _ = add_photo(c, service, ctx, datetime(2025, 2, day, 18, tzinfo=timezone.utc))
            expected.append(file_id)
            add_photo(c, service, ctx, datetime(2025, 2, day, 23, tzinfo=timezone.utc),
                location_code='demo-later', provider=None,
                relative=f'sites/brea/uploads/demo-task-{day}.jpg')
    with engine.connect() as c:
        photos = build_material(service, c, ctx, date(2025, 2, 17))['daily_site_photos']
    assert [row['file_id'] for row in photos] == expected
    assert [row['date'] for row in photos] == [f'2025-02-{day}' for day in range(17, 22)]
    assert all(row['photo_provenance']['provider']=='oxblue' for row in photos)


@pytest.mark.parametrize('bad', [
    {'provider':None}, {'location_code':'demo-camera'},
    {'relative':'sites/brea/uploads/task-closeup.jpg'},
    {'relative':'sites/brea/camera/other-camera/20250219-090000.jpg'},
    {'relative':'sites/brea/camera/oxblue-main/20250218-090000.jpg'},
    {'relative':'sites/brea/camera/oxblue-main/20250219-090000-crop.jpg'},
    {'relative':'sites/las-vegas/camera/oxblue-main/20250219-090000.jpg'},
    {'file_site':uuid4()}, {'location_site':uuid4()},
    {'record_day':date(2025,2,18)}, {'schedule_id':uuid4()},
])
def test_daily_original_gate_rejects_unbound_source_date_site_camera(camera_fixture, bad):
    engine, service, ctx = camera_fixture
    with engine.begin() as c:
        add_photo(c, service, ctx, datetime(2025,2,19,17,tzinfo=timezone.utc), **bad)
    with engine.connect() as c:
        assert build_material(service,c,ctx,date(2025,2,17))['daily_site_photos'] == []


def valid_card(day='2025-09-17', file_id='original'):
    captured = day+'T23:23:40-07:00'
    return {'date':day, 'file_id':file_id, 'captured_at':captured,
        'location_code':'oxblue-las-vegas', 'source':'daily_record', 'is_demo':False,
        'photo_provenance':{'provider':'oxblue', 'kind':'camera_original',
            'site_code':'las-vegas', 'location_id':'registered-camera',
            'location_code':'oxblue-las-vegas', 'file_id':file_id,
            'source_sha256':'a'*64, 'captured_at':captured}}


def render_daily(tmp_path, cards=None, **extra):
    payload = {'site_code':'las-vegas','timezone':'America/Los_Angeles','week':6,
        'period_start':'2025-09-15','period_end':'2025-09-21','tasks':[],
        'asset_manifest':{row['file_id']:{'kind':'photo','sha256':'a'*64} for row in cards or []}, **extra}
    if cards is not None:
        payload['daily_site_photos'] = cards
    renderer = Renderer(payload,tmp_path/'out.pdf',lambda file_id:file_id)
    images, messages = [], []
    renderer.image = lambda file_id,*args,**kwargs:images.append((file_id,kwargs.get('crop')))
    renderer.text = lambda x,y,value,*args,**kwargs:messages.append(str(value))
    renderer.page = lambda *args,**kwargs:None
    renderer.daily(5)
    return images,messages


def test_renderer_never_borrows_task_photos_when_frozen_daily_is_absent(tmp_path):
    task={'task_id':'demo-task','task_name':'Task closeup','source':'vision','analyses':[
        {'region':'wall','observations':[{'date':'2025-09-17','photo_file_id':'demo-closeup',
                                        'values':{'wall':50}}]}]}
    images,messages=render_daily(tmp_path,tasks=[task])
    assert images == []
    assert messages.count('No daily photo available') == 5


@pytest.mark.parametrize('mutation', ['unknown','demo','wrong_site','wrong_file','wrong_camera','wrong_date','hash'])
def test_renderer_rejects_unknown_or_unbound_explicit_cards(tmp_path,mutation):
    card=valid_card()
    if mutation=='unknown':card.pop('photo_provenance')
    elif mutation=='demo':card['is_demo']=True
    elif mutation=='wrong_site':card['photo_provenance']['site_code']='brea'
    elif mutation=='wrong_file':card['photo_provenance']['file_id']='task-closeup'
    elif mutation=='wrong_camera':card['location_code']='other-camera'
    elif mutation=='wrong_date':card['date']='2025-09-18'
    elif mutation=='hash':card['photo_provenance']['source_sha256']='not-a-sha'
    images,messages=render_daily(tmp_path,[card])
    assert images == []
    assert messages.count('No daily photo available') == 5


def test_renderer_keeps_local_capture_date_fullframe_and_honest_missing_days(tmp_path):
    images,messages=render_daily(tmp_path,[valid_card()])
    assert images == [('original',False)]
    assert messages.count('No daily photo available') == 4
    assert '17 SEP 2025' in ' '.join(messages)
    assert 'Missing daily photos: 15 Sep, 16 Sep, 18 Sep, 19 Sep' in messages


@pytest.mark.parametrize('manifest', [{}, {'original':{'kind':'vision_artifact','sha256':'a'*64}},
                                   {'original':{'kind':'photo','sha256':'b'*64}}])
def test_renderer_requires_original_photo_in_frozen_asset_manifest(tmp_path,manifest):
    images,messages=render_daily(tmp_path,[valid_card()],asset_manifest=manifest)
    assert images == []
    assert messages.count('No daily photo available') == 5
