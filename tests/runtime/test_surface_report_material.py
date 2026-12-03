import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Column, Date, DateTime, Integer, JSON, MetaData, String, Table, Uuid, create_engine, insert, select, update

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))
from project_report_material import build_material  # noqa: E402


class FakeService:
    def __init__(self, tables, root, now):
        self._tables = tables
        self.root = Path(root)
        self._now = now

    def table(self, name):
        return self._tables[name]

    def clock(self):
        return self._now

    def verify_bytes(self, row):
        path = (self.root / row['relative_path']).resolve()
        assert path.is_relative_to(self.root)
        assert path.is_file()
        assert path.stat().st_size == row['size_bytes']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256']
        return path

    def daily_review_state(self, c, site_id, daily_id, *, as_of=None):
        state = self.review_states.get(str(daily_id), {})
        reviewed_at = state.get('reviewed_at')
        if reviewed_at is not None and as_of is not None and reviewed_at > as_of:
            return {}
        return state


def move_camera_fixture_photo(service, connection, file_id, captured):
    files = service.table('files')
    row = connection.execute(select(files).where(files.c.id == file_id)).mappings().one()
    local = captured.astimezone(ZoneInfo('America/Los_Angeles'))
    relative = f'sites/brea/camera/oxblue-main/{local:%Y%m%d-%H%M%S}.jpg'
    target = service.root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((service.root / row['relative_path']).read_bytes())
    connection.execute(update(files).where(files.c.id == file_id).values(relative_path=relative))


@pytest.fixture
def material_fixture(tmp_path):
    metadata = MetaData()
    sites = Table('sites', metadata, Column('id', Uuid, primary_key=True), Column('code', String), Column('name', String), Column('timezone', String), Column('address', String))
    schedules = Table('schedules', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('version', String))
    tasks = Table('schedule_tasks', metadata, Column('id', Uuid, primary_key=True), Column('schedule_id', Uuid), Column('source_task_id', String), Column('task_name', String), Column('display_order', Integer), Column('start', Date), Column('finish', Date), Column('effective_start', Date), Column('effective_finish', Date), Column('surface_type', String), Column('processing_route', String), Column('category_codes', JSON))
    events = Table('task_events', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('schedule_id', Uuid), Column('task_id', Uuid), Column('event_type', String), Column('occurred_at', DateTime(timezone=True)), Column('request_id', Uuid), Column('target_event_id', Uuid), Column('observation_id', Uuid), Column('body', String), Column('details', JSON))
    observations = Table('task_observations', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('schedule_id', Uuid), Column('task_id', Uuid), Column('daily_record_id', Uuid), Column('target_key', String), Column('view_key', String), Column('revision', Integer), Column('installed_ratio', Integer), Column('status', String), Column('hold_reason', String), Column('overlay_file_id', Uuid), Column('created_at', DateTime(timezone=True)))
    daily = Table('daily_records', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('location_id', Uuid), Column('photo_file_id', Uuid), Column('observation_date', Date), Column('captured_at', DateTime(timezone=True)), Column('schedule_id', Uuid), Column('result_file_id', Uuid), Column('selection_state', String), Column('selected_candidate_id', Uuid), Column('selection_version', Integer))
    candidates = Table('vision_photo_candidates', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('daily_record_id', Uuid), Column('photo_file_id', Uuid), Column('captured_at', DateTime(timezone=True)), Column('view_key', String), Column('mapping_id', Uuid), Column('mapping_version', String), Column('quality_policy_version', String), Column('source_sha256', String), Column('status', String), Column('quality_summary', JSON), Column('result_file_id', Uuid), Column('manifest_sha256', String), Column('created_at', DateTime(timezone=True)))
    locations = Table('locations', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('code', String), Column('name', String), Column('camera_provider', String))
    files = Table('files', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('relative_path', String), Column('kind', String), Column('size_bytes', Integer), Column('sha256', String), Column('status', String), Column('visibility', String), Column('created_at', DateTime(timezone=True)))
    links = Table('schedule_task_locations', metadata, Column('site_id', Uuid), Column('schedule_id', Uuid), Column('task_id', Uuid), Column('location_id', Uuid))
    changes = Table('change_requests', metadata, Column('id', Uuid, primary_key=True), Column('site_id', Uuid), Column('schedule_id', Uuid), Column('task_id', Uuid), Column('request_type', String), Column('proposed_start', Date), Column('proposed_finish', Date), Column('proposed_work', String), Column('reason', String), Column('created_at', DateTime(timezone=True)))
    tables = {table.name: table for table in (sites, schedules, tasks, events, observations, daily, candidates, locations, files, links, changes)}
    engine = create_engine('sqlite://')
    metadata.create_all(engine)
    now = datetime(2025, 2, 20, 9, tzinfo=timezone.utc)
    site_id, schedule_id, task_id, location_id = (uuid4() for _ in range(4))
    accepted_daily, rejected_daily, weekend_daily = uuid4(), uuid4(), uuid4()
    photo_id, rejected_photo_id, weekend_photo_id, weekend_result_id = (uuid4() for _ in range(4))
    content = b'photo'
    rejected_content = b'rejected-photo'
    weekend_content = b'weekend-photo'
    photo_path = tmp_path / 'sites/brea/photo.jpg'
    photo_path.parent.mkdir(parents=True)
    photo_path.write_bytes(content)
    rejected_path = tmp_path / 'sites/brea/rejected-photo.jpg'
    rejected_path.write_bytes(rejected_content)
    weekend_path = tmp_path / 'sites/brea/weekend-photo.jpg'
    weekend_path.write_bytes(weekend_content)
    projection = {
        'schema_version': 'vision-surface-projection/1',
        'candidate_id': 'pending', 'source_sha256': 'source',
        'quality_summary': {
            'eligible': True, 'measurement_scope': 'semantic_detected_surface_union',
            'mapping_role': 'surface_context', 'raw_result_sha256': 'raw' * 16,
            'surface_measurements': [{'surface': 'wall', 'status': 'estimated',
                                      'held': False, 'installed_fraction': .5, 'reasons': []}],
            'surfaces': {'wall': {'held': False, 'reasons': []}},
        },
    }
    projection_path = tmp_path / 'sites/brea/weekend-result.json'
    projection_path.write_text(json.dumps(projection), encoding='utf-8')
    with engine.begin() as c:
        c.execute(insert(sites).values(id=site_id, code='brea', name='Brea', timezone='America/Los_Angeles', address=''))
        c.execute(insert(schedules).values(id=schedule_id, site_id=site_id, version='v001'))
        c.execute(insert(tasks).values(id=task_id, schedule_id=schedule_id, source_task_id='45', task_name='Wall surface observation', display_order=1, start=date(2025, 2, 18), finish=date(2025, 2, 21), effective_start=None, effective_finish=None, surface_type='wall', processing_route='ai', category_codes=['wall']))
        c.execute(insert(locations).values(id=location_id, site_id=site_id, code='oxblue-main', name='Main camera', camera_provider='oxblue'))
        c.execute(insert(links).values(site_id=site_id, schedule_id=schedule_id, task_id=task_id, location_id=location_id))
        c.execute(insert(files).values(id=photo_id, site_id=site_id, relative_path='sites/brea/photo.jpg', kind='photo', size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), status='ready', visibility='site', created_at=now))
        c.execute(insert(files).values(id=rejected_photo_id, site_id=site_id, relative_path='sites/brea/rejected-photo.jpg', kind='photo', size_bytes=len(rejected_content), sha256=hashlib.sha256(rejected_content).hexdigest(), status='ready', visibility='site', created_at=now))
        c.execute(insert(files).values(id=weekend_photo_id, site_id=site_id, relative_path='sites/brea/weekend-photo.jpg', kind='photo', size_bytes=len(weekend_content), sha256=hashlib.sha256(weekend_content).hexdigest(), status='ready', visibility='site', created_at=now))
        projection['candidate_id'] = str(uuid4())
        projection['source_sha256'] = hashlib.sha256(weekend_content).hexdigest()
        projection_bytes = json.dumps(projection).encode('utf-8')
        projection_path.write_bytes(projection_bytes)
        c.execute(insert(files).values(id=weekend_result_id, site_id=site_id, relative_path='sites/brea/weekend-result.json', kind='vision_result_json', size_bytes=len(projection_bytes), sha256=hashlib.sha256(projection_bytes).hexdigest(), status='ready', visibility='internal', created_at=now))
        c.execute(insert(daily).values(id=accepted_daily, site_id=site_id, location_id=location_id, photo_file_id=photo_id, observation_date=date(2025, 2, 19), captured_at=datetime(2025, 2, 19, 17, tzinfo=timezone.utc), schedule_id=schedule_id, result_file_id=None, selection_state='finalized'))
        c.execute(insert(daily).values(id=rejected_daily, site_id=site_id, location_id=location_id, photo_file_id=rejected_photo_id, observation_date=date(2025, 2, 20), captured_at=None, schedule_id=schedule_id, result_file_id=None, selection_state='finalized'))
        weekend_candidate_id = UUID(projection['candidate_id'])
        c.execute(insert(daily).values(id=weekend_daily, site_id=site_id, location_id=location_id, photo_file_id=weekend_photo_id, observation_date=date(2025, 2, 22), captured_at=datetime(2025, 2, 22, 17, tzinfo=timezone.utc), schedule_id=schedule_id, result_file_id=weekend_result_id, selection_state='finalized', selected_candidate_id=weekend_candidate_id, selection_version=1))
        c.execute(insert(candidates).values(id=weekend_candidate_id, site_id=site_id, daily_record_id=weekend_daily, photo_file_id=weekend_photo_id, captured_at=datetime(2025, 2, 22, 17, tzinfo=timezone.utc), view_key='front-wall', mapping_id=None, mapping_version='mapping-v1', quality_policy_version='surface-v1', source_sha256=hashlib.sha256(weekend_content).hexdigest(), status='succeeded', quality_summary=projection['quality_summary'], result_file_id=weekend_result_id, manifest_sha256=hashlib.sha256(projection_bytes).hexdigest(), created_at=now))
        c.execute(insert(observations).values(id=uuid4(), site_id=site_id, schedule_id=schedule_id, task_id=task_id, daily_record_id=rejected_daily, target_key='surface-aggregate', view_key='oxblue-main', revision=1, installed_ratio=0.75, status='observed', hold_reason=None, overlay_file_id=None, created_at=now))
    service = FakeService(tables, tmp_path, now)
    service.rejected_daily = rejected_daily
    service.rejected_photo_id = rejected_photo_id
    service.weekend_daily = weekend_daily
    service.weekend_photo_id = weekend_photo_id
    service.weekend_result_id = weekend_result_id
    service.weekend_candidate_id = weekend_candidate_id
    service.review_states = {str(rejected_daily): {'status': 'rejected', 'reason': 'FE rejected daily evidence', 'reviewed_at': now}}
    with engine.begin() as c:
        move_camera_fixture_photo(service,c,photo_id,datetime(2025,2,19,17,tzinfo=timezone.utc))
        move_camera_fixture_photo(service,c,rejected_photo_id,datetime(2025,2,20,17,tzinfo=timezone.utc))
        move_camera_fixture_photo(service,c,weekend_photo_id,datetime(2025,2,22,17,tzinfo=timezone.utc))
    ctx = {'site': {'id': site_id, 'code': 'brea', 'name': 'Brea', 'timezone': 'America/Los_Angeles', 'address': ''}, 'schedule': {'id': schedule_id, 'version': 'v001'}}
    return engine, service, ctx


def test_build_material_preserves_canonical_contract_and_rejected_nullable_daily(material_fixture):
    engine, service, ctx = material_fixture
    with engine.connect() as connection:
        payload = build_material(service, connection, ctx, date(2025, 2, 17))

    assert payload['schema_version'] == 'alo-report-input/2'
    assert payload['template_version'] == 'brea-formatted-final-2026-11-12.19'
    assert payload['generator_version'] == 'alo-formatted-worker/20'
    assert payload['tasks'][0]['source'] == 'missing'
    assert payload['tasks'][0]['analyses'] == []
    assert payload['tasks'][0]['unobserved'][0]['status'] == 'rejected'
    assert payload['tasks'][0]['unobserved'][0]['hold_reason'] in {'FE rejected daily evidence', 'Daily selection is held.'}
    assert [(p['date'], p['source'], p['analysis_status']) for p in payload['daily_site_photos']] == [('2025-02-19', 'daily_record', 'unanalyzed')]
    assert {issue['date'] for issue in payload['asset_issues'] if issue['reason'] == 'daily_photo_unavailable'} == {'2025-02-17', '2025-02-18', '2025-02-20', '2025-02-21'}
    assert payload['period_end'] == '2025-02-23'
    assert len(payload['daily_surface_references']) == 1
    weekend_reference = payload['daily_surface_references'][0]
    assert weekend_reference['daily_record_id'] == str(service.weekend_daily)
    assert weekend_reference['candidate_id'] == str(service.weekend_candidate_id)
    assert weekend_reference['photo_file_id'] == str(service.weekend_photo_id)
    assert str(service.weekend_photo_id) in payload['asset_manifest']
    assert weekend_reference['surfaces']['wall']['installed_fraction'] == .5
    assert weekend_reference['is_task_progress'] is False
    assert 'input_digest' not in payload


def test_surface_aggregate_never_invents_whole_task_progress_or_w01(material_fixture):
    engine, service, ctx = material_fixture
    with engine.begin() as connection:
        connection.execute(service.table('task_observations').update().values(daily_record_id=uuid4()))
    with engine.connect() as connection:
        payload = build_material(service, connection, ctx, date(2025, 2, 17))

    assert payload['tasks'][0]['source'] == 'missing'
    assert payload['tasks'][0].get('progress_percent') is None
    assert 'W01' not in str(payload)


def test_late_daily_rejection_changes_digest_and_removes_rejected_photo_asset(material_fixture):
    engine, service, ctx = material_fixture
    with engine.connect() as connection:
        accepted_daily = connection.execute(
            select(service.table('daily_records').c.id).where(
                service.table('daily_records').c.observation_date == date(2025, 2, 19)
            )
        ).scalar_one()
        before = build_material(service, connection, ctx, date(2025, 2, 17))

    assert str(service.rejected_photo_id) not in before['asset_manifest']
    late_review = datetime(2025, 3, 1, 9, tzinfo=timezone.utc)
    service._now = late_review
    service.review_states[str(accepted_daily)] = {
        'status': 'rejected', 'reason': 'Late FE rejection', 'reviewed_at': late_review,
    }
    service.review_states[str(service.weekend_daily)] = {
        'status': 'rejected', 'reason': 'Late FE rejection', 'reviewed_at': late_review,
    }
    with engine.connect() as connection:
        after = build_material(service, connection, ctx, date(2025, 2, 17))

    assert before['asset_manifest']
    assert str(service.weekend_photo_id) in before['asset_manifest']
    assert str(service.weekend_result_id) in before['asset_manifest']
    assert str(service.weekend_photo_id) not in after['asset_manifest']
    assert len(before['daily_site_photos']) == 1
    assert after['daily_site_photos'][0]['analysis_status'] == 'rejected'
    assert after['daily_surface_references'] == []


def test_daily_photo_requires_selected_verified_weekday_vision_candidate(material_fixture):
    engine, service, ctx = material_fixture
    with engine.begin() as connection:
        move_camera_fixture_photo(service,connection,service.weekend_photo_id,datetime(2025,2,21,17,tzinfo=timezone.utc))
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(
                observation_date=date(2025, 2, 21), captured_at=datetime(2025, 2, 21, 17, tzinfo=timezone.utc)))
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 21, 17, tzinfo=timezone.utc)))
    with engine.connect() as connection:
        payload = build_material(service, connection, ctx, date(2025, 2, 17))
    assert [(p['date'], p['analysis_status']) for p in payload['daily_site_photos']] == [('2025-02-19', 'unanalyzed'), ('2025-02-21', 'analyzed')]
    assert payload['daily_site_photos'][1]['file_id'] == str(service.weekend_photo_id)
    assert payload['daily_site_photos'][1]['source'] == 'vision_selected'
    with engine.begin() as connection:
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(selected_candidate_id=None))
    with engine.connect() as connection:
        payload = build_material(service, connection, ctx, date(2025, 2, 17))
    assert payload['daily_site_photos'][1]['analysis_status'] == 'held'
    assert payload['daily_site_photos'][1]['source'] == 'daily_record'

    with engine.begin() as connection:
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(
                selected_candidate_id=service.weekend_candidate_id))
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 22, 17, tzinfo=timezone.utc)))
    with engine.connect() as connection:
        assert build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos'][1]['analysis_status'] == 'held'
    with engine.begin() as connection:
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 21, 17, tzinfo=timezone.utc)))
    service.review_states[str(service.weekend_daily)] = {'status': 'rejected', 'reason': 'Rejected'}
    with engine.connect() as connection:
        assert build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos'][1]['analysis_status'] == 'rejected'


def test_historical_demo_delay_reference_keeps_real_request_time_and_provenance(material_fixture):
    engine, service, ctx = material_fixture
    service._now = datetime(2026, 12, 2, 8, tzinfo=timezone.utc)
    request_id, task_id, reference_id = uuid4(), None, uuid4()
    with engine.begin() as connection:
        task_id = connection.execute(select(service.table('schedule_tasks').c.id)).scalar_one()
        connection.execute(insert(service.table('change_requests')).values(
            id=request_id, site_id=ctx['site']['id'], schedule_id=ctx['schedule']['id'], task_id=task_id,
            request_type='extension', proposed_finish=date(2025, 2, 28), reason='Original request',
            created_at=datetime(2026, 12, 2, 7, tzinfo=timezone.utc)))
        connection.execute(insert(service.table('task_events')).values(
            id=reference_id, site_id=ctx['site']['id'], schedule_id=ctx['schedule']['id'], task_id=task_id,
            event_type='workflow_state', occurred_at=datetime(2026, 12, 2, 8, tzinfo=timezone.utc),
            details={'kind':'historical_demo_delay_reference', 'fixture_only':True,
                     'reporting_week_start':'2025-02-17', 'source_request_id':str(request_id)}))
    with engine.connect() as connection:
        payload = build_material(service, connection, ctx, date(2025, 2, 17))
    assert len(payload['extension_requests']) == 1
    item = payload['extension_requests'][0]
    assert item['request_id'] == str(request_id)
    assert item['proposed_finish'] == '2025-02-28'
    assert item['status'] == 'pending'
    assert item['historical_demo'] is True
    assert item['requested_at'] == '2026-12-02T07:00:00+00:00'
    assert item['demo_reference_event_id'] == str(reference_id)
    with engine.connect() as connection:
        other_week = build_material(service, connection, ctx, date(2025, 2, 24))
    assert other_week['extension_requests'] == []


def test_candidate_source_photo_survives_missing_daily_representative(material_fixture):
    engine, service, ctx = material_fixture
    with engine.begin() as connection:
        move_camera_fixture_photo(service,connection,service.weekend_photo_id,datetime(2025,2,21,17,tzinfo=timezone.utc))
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(
                observation_date=date(2025, 2, 21), captured_at=None, photo_file_id=None,
                selected_candidate_id=None, selection_state='held'))
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 21, 17, tzinfo=timezone.utc)))
    with engine.connect() as connection:
        photos = build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos']
    assert photos[-1]['file_id'] == str(service.weekend_photo_id)
    assert photos[-1]['source'] == 'vision_candidate'
    assert photos[-1]['analysis_status'] == 'held'


def test_official_photo_precedes_later_raw_and_processing_is_labeled(material_fixture):
    engine, service, ctx = material_fixture
    with engine.begin() as connection:
        move_camera_fixture_photo(service,connection,service.weekend_photo_id,datetime(2025,2,19,16,tzinfo=timezone.utc))
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(
                observation_date=date(2025, 2, 19), captured_at=datetime(2025, 2, 19, 16, tzinfo=timezone.utc)))
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 19, 16, tzinfo=timezone.utc)))
    with engine.connect() as connection:
        photos = build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos']
    assert len(photos) == 1
    assert photos[0]['file_id'] == str(service.weekend_photo_id)
    assert photos[0]['analysis_status'] == 'analyzed'
    with engine.begin() as connection:
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id == service.weekend_daily).values(selection_state='collecting'))
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(status='processing'))
    with engine.connect() as connection:
        photos = build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos']
    assert len(photos) == 1
    assert photos[0]['date'] == '2025-02-19'
    assert photos[0]['analysis_status'] == 'unanalyzed'  # 17:00 raw photo wins over 16:00 candidate
    with engine.begin() as connection:
        connection.execute(update(service.table('vision_photo_candidates')).where(
            service.table('vision_photo_candidates').c.id == service.weekend_candidate_id).values(
                captured_at=datetime(2025, 2, 19, 18, tzinfo=timezone.utc)))
        move_camera_fixture_photo(service,connection,service.weekend_photo_id,datetime(2025,2,19,18,tzinfo=timezone.utc))
    with engine.connect() as connection:
        photos = build_material(service, connection, ctx, date(2025, 2, 17))['daily_site_photos']
    assert photos[0]['source'] == 'vision_candidate'
    assert photos[0]['analysis_status'] == 'processing'


@pytest.mark.parametrize('mutation', ['candidate_hash', 'photo_id', 'result_candidate', 'result_source', 'missing_result_identity'])
def test_surface_reference_requires_bound_photo_and_result_identity(material_fixture, mutation):
    engine, service, ctx = material_fixture
    candidates=service.table('vision_photo_candidates')
    with engine.begin() as connection:
        if mutation == 'candidate_hash':
            connection.execute(update(candidates).where(candidates.c.id==service.weekend_candidate_id).values(source_sha256='0'*64))
        elif mutation == 'photo_id':
            connection.execute(update(candidates).where(candidates.c.id==service.weekend_candidate_id).values(photo_file_id=uuid4()))
        else:
            path=service.root/'sites/brea/weekend-result.json'
            result=json.loads(path.read_text(encoding='utf-8'))
            if mutation=='result_candidate': result['candidate_id']=str(uuid4())
            elif mutation=='result_source': result['source_sha256']='0'*64
            else: result.pop('candidate_id')
            data=json.dumps(result).encode('utf-8'); path.write_bytes(data)
            digest=hashlib.sha256(data).hexdigest()
            connection.execute(update(service.table('files')).where(service.table('files').c.id==service.weekend_result_id).values(size_bytes=len(data),sha256=digest))
            connection.execute(update(candidates).where(candidates.c.id==service.weekend_candidate_id).values(manifest_sha256=digest))
    with engine.connect() as connection:
        payload=build_material(service,connection,ctx,date(2025,2,17))
    assert payload['daily_surface_references']==[]
    assert str(service.weekend_photo_id) not in payload['asset_manifest']


def test_official_surface_reference_rejects_daily_selected_photo_mismatch(material_fixture):
    engine, service, ctx=material_fixture
    with engine.begin() as connection:
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id==service.weekend_daily).values(photo_file_id=service.rejected_photo_id))
    with engine.connect() as connection:
        payload=build_material(service,connection,ctx,date(2025,2,17))
    assert payload['daily_surface_references']==[]


def test_finalized_surface_reference_never_substitutes_unselected_candidate(material_fixture):
    engine, service, ctx=material_fixture
    with engine.begin() as connection:
        connection.execute(update(service.table('daily_records')).where(
            service.table('daily_records').c.id==service.weekend_daily).values(selected_candidate_id=uuid4()))
    with engine.connect() as connection:
        payload=build_material(service,connection,ctx,date(2025,2,17))
    assert payload['daily_surface_references']==[]


def test_surface_reference_preserves_separate_inference_date_and_model_identity(material_fixture):
    engine, service, ctx=material_fixture
    files=service.table('files');candidates=service.table('vision_photo_candidates')
    with engine.begin() as connection:
        row=connection.execute(select(files).where(files.c.id==service.weekend_result_id)).mappings().one()
        path=service.root/row['relative_path'];projection=json.loads(path.read_text())
        projection.update(inference_id='verified-runtime-replay',generated_utc='2025-02-24T01:00:00+00:00',
                          model={'encoder':'DINOv2 ViT-B/14','decoder':'upernet'},source_type='vision_runtime')
        data=json.dumps(projection).encode();path.write_bytes(data);sha=hashlib.sha256(data).hexdigest()
        connection.execute(update(files).where(files.c.id==service.weekend_result_id).values(sha256=sha,size_bytes=len(data)))
        connection.execute(update(candidates).where(candidates.c.id==service.weekend_candidate_id).values(manifest_sha256=sha))
    with engine.connect() as connection:
        reference=build_material(service,connection,ctx,date(2025,2,17))['daily_surface_references'][0]
    assert reference['date']=='2025-02-22'
    assert reference['generated_utc']=='2025-02-24T01:00:00+00:00'
    assert reference['inference_id']=='verified-runtime-replay'
    assert reference['model']=={'encoder':'DINOv2 ViT-B/14','decoder':'upernet'}
    assert reference['source_type']=='vision_runtime'


def test_weekday_camera_originals_are_not_hidden_by_internal_visibility_or_newer_demo(material_fixture):
    engine,service,ctx=material_fixture
    originals=[];files=service.table('files');daily=service.table('daily_records')
    camera_id=uuid4();demo_id=uuid4()
    with engine.begin() as connection:
        for location,code in [(camera_id,'oxblue-camera'),(demo_id,'demo-later')]:
            connection.execute(insert(service.table('locations')).values(id=location,site_id=ctx['site']['id'],code=code,name=code,
                camera_provider='oxblue' if location==camera_id else None))
        for number in range(17,22):
            for location,visibility in [(camera_id,'internal'),(demo_id,'site')]:
                key=uuid4();data=f'{location}:{number}'.encode()
                relative=(f'sites/brea/camera/oxblue-camera/202502{number}-100000.jpg' if visibility=='internal'
                          else f'sites/brea/{key}.jpg')
                (service.root/relative).parent.mkdir(parents=True,exist_ok=True)
                (service.root/relative).write_bytes(data)
                connection.execute(insert(files).values(id=key,site_id=ctx['site']['id'],relative_path=relative,
                    kind='photo',status='ready',visibility=visibility,sha256=hashlib.sha256(data).hexdigest(),
                    size_bytes=len(data),created_at=service.clock()))
                connection.execute(insert(daily).values(id=uuid4(),site_id=ctx['site']['id'],schedule_id=ctx['schedule']['id'],
                    location_id=location,photo_file_id=key,observation_date=date(2025,2,number),
                    captured_at=datetime(2025,2,number,18 if visibility=='internal' else 23,tzinfo=timezone.utc),
                    selection_state='collecting'))
                if visibility=='internal':originals.append(str(key))
    with engine.connect() as connection:
        photos=build_material(service,connection,ctx,date(2025,2,17))['daily_site_photos']
    assert [row['date'] for row in photos]==[f'2025-02-{number}' for number in range(17,22)]
    assert [row['file_id'] for row in photos]==originals
    assert not any(row['is_demo'] for row in photos)
    with engine.connect() as connection:
        assert all(row[0]=='internal' for row in connection.execute(select(files.c.visibility).where(files.c.id.in_([UUID(key) for key in originals]))))
