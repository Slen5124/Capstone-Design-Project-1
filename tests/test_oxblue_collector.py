"""Offline official API contracts; fixture secrets never leave this process."""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re
import sqlite3
import sys

import pytest
from protected_file_fixtures import protected_files

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src/vision'))
sys.path.insert(0, str(ROOT/'src/backend'))
import oxblue_collector as collector


@pytest.fixture(autouse=True)
def provisioned_collector_files(tmp_path,protected_files):
    protected_files(tmp_path/'collector.json')
    protected_files(tmp_path/'collector'/'health.json')

CAMERA = '0123456789abcdef0123456789abcdef'
CREDENTIAL = {'schema_version': 1, 'session_token': 'fixture-session', 'app_id': 'fixture-app'}
PROFILE = {'site_code':'las-vegas', 'camera_id':CAMERA, 'view_key':'oxblue-main',
    'timezone':'America/Los_Angeles', 'filename_prefix':'Alo_Yoga_-_#130_-_Las_Vegas,_NV-', 'enabled':True}
BREA = {**PROFILE, 'site_code':'brea', 'camera_id':'b'*32, 'filename_prefix':'Alo_Yoga_-_#120_-_Brea,_CA-'}
JPEG = b'\xff\xd8\xfffixture-original-not-normalized'


def image_metadata(day='20251003', time='105900', *, camera_id=CAMERA, **extra):
    return {'date':day, 'time':time, 'dateTime':day+time, 'times':['100100','105900','123400'],
        'paths':{'savePath':f'https://oxblue.com/pro/save_jpg/{day}/{time}/{camera_id}/'+
            'a'*32+'/0.jpg?tkn=fixture-url-secret'}, **extra}


def inspection(data):
    assert data.startswith(JPEG)
    return {'format':'JPEG','width':2688,'height':1512,'sha256':hashlib.sha256(data).hexdigest()}


class API:
    def __init__(self, *, archived=False, times=None, bad=None, cameras=(CAMERA,), dates=('20251003',)):
        self.calls = []
        self.archived = archived
        self.times = times or ['100100','105900','123400']
        self.bad = bad
        self.cameras = cameras
        self.dates = dates

    def __call__(self, url, headers, *, max_bytes, timeout):
        from urllib.parse import urlsplit, parse_qs
        parsed = urlsplit(url); self.calls.append((url,dict(headers)))
        if parsed.hostname == 'oxblue.com':
            assert 'Authorization' not in headers and 'X-APP-ID' not in headers
            assert headers['Referer'] == 'https://app.oxblue.com/'
            assert headers['User-Agent'] == 'Mozilla/5.0'
            _, _, _, _, capture, camera_id, *_ = parsed.path.split('/')
            suffix = capture if camera_id == CAMERA else capture + camera_id
            return (200,'image/jpeg',b'html-login') if self.bad=='image' else (200,'image/jpeg',JPEG+suffix.encode())
        assert parsed.hostname == 'api.oxblue.com'
        assert headers['Authorization']=='Bearer fixture-session' and headers['X-APP-ID']=='fixture-app'
        if self.bad=='auth': return 401,'application/json',b'{"secret":"not logged"}'
        if parsed.path.endswith('/cameras'):
            body={'cameras':[{'id':camera_id,'isOnline':not self.archived,'isArchiving':True,'status':0 if self.archived else 1,
                'offsetFromUTC':'-8:00','firstUpload':'2025-09-09 09:14:27','lastUpload':'11/19/2025 12:34 PM'}
                for camera_id in self.cameras]}
        elif parsed.path.endswith('/dates'): body={'dates':self.dates}
        else:
            query=parse_qs(parsed.query); day=query['date'][0]; time=query.get('time',['100100'])[0]
            body=image_metadata(day,time,camera_id=parsed.path.split('/')[-2],times=self.times)
        return 200,'application/json',json.dumps(body).encode()


def window():
    return collector.collection_window(as_of=date(2025,10,3), now=datetime(2026,12,4,tzinfo=timezone.utc))


def ingress_profile(profile, **changes):
    return {**profile,
        'capture_pattern':rf'^{re.escape(profile["filename_prefix"])}(?P<captured_at>\d{{8}}-\d{{6}})\.(?i:jpg|jpeg)$',
        'capture_format':'%Y%m%d-%H%M%S', 'time_source_confirmed':True, 'view_confirmed':True, **changes}


def test_exact_hour_latest_is_refetched_and_original_keeps_bytes_without_auth_leak(tmp_path):
    fetch=API(); client=collector.OxBlueClient(CREDENTIAL,fetch=fetch)
    state=collector.collect_once([PROFILE],client,state_root=tmp_path/'collector',
        window=window(), inspect=inspection, min_free_bytes=0)
    rows=list((tmp_path/'collector'/'photos').glob('*.jpg'))
    assert len(rows)==2 and sorted(path.read_bytes() for path in rows)==[JPEG+b'105900',JPEG+b'123400']
    image_queries=[url for url,_ in fetch.calls if '/images?' in url]
    assert any('time=105900' in url for url in image_queries)
    assert any('time=123400' in url for url in image_queries)
    assert not any('time=100100' in url for url in image_queries)
    site=state['sites']['las-vegas']
    assert site['mode']=='historical_test' and site['source_connection']['state']=='historical_test'
    assert site['source_connection']['code']=='OXBLUE_HISTORICAL_TEST'
    assert site['guard_validated'] is True and len(site['source_hours'])==2
    assert 'OXBLUE_MISSING_HOURLY_PHOTO' in site['codes']
    receipt_text='\n'.join(p.read_text(encoding='utf8') for p in (tmp_path/'collector'/'receipts').glob('*.json'))
    assert 'fixture-session' not in receipt_text and 'fixture-url-secret' not in receipt_text
    assert 'save_jpg' not in receipt_text
    assert '2025-10-03T10:59:00-07:00' in receipt_text


@pytest.mark.parametrize('change', [
    {'date':'20251002'}, {'time':'105800'}, {'dateTime':'20251002105900'},
    {'paths':{'savePath':f'https://evil.test/pro/save_jpg/20251003/105900/{CAMERA}/'+ 'a'*32+'/0.jpg?tkn=hidden'}},
    {'paths':{'savePath':f'https://oxblue.com/pro/load_jpg/20251003/105900/{CAMERA}/'+ 'a'*32+'/0.jpg?tkn=hidden'}},
    {'paths':{'savePath':f'https://oxblue.com/pro/save_jpg/20251003/105900/{CAMERA}/'+ 'a'*32+'/1.jpg?tkn=hidden'}},
])
def test_original_requires_exact_requested_date_time_camera_and_save_variant(change):
    with pytest.raises(collector.CollectorError):
        collector.validate_original_metadata(PROFILE,'20251003','105900',image_metadata(**change))


def test_html_disguised_as_image_never_reaches_guard_or_spool(tmp_path):
    client=collector.OxBlueClient(CREDENTIAL,fetch=API(bad='image'))
    state=collector.collect_once([PROFILE],client,state_root=tmp_path/'collector',window=window(),
        inspect=lambda data:pytest.fail('Not a JPEG'),min_free_bytes=0)
    assert state['sites']['las-vegas']['source_connection']['code']=='OXBLUE_NOT_IMAGE'
    assert not list((tmp_path/'collector').rglob('*.jpg'))


def test_expired_session_has_only_stable_error_and_no_sensitive_body(tmp_path):
    state=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(bad='auth')),
        state_root=tmp_path/'collector',window=window(),inspect=inspection,min_free_bytes=0)
    assert state['sites']['las-vegas']['source_connection']['code']=='OXBLUE_AUTH_REQUIRED'
    assert 'fixture-session' not in json.dumps(state) and 'secret' not in json.dumps(state)


def test_retry_deduplicates_originals_and_repairs_receipt_after_publication_crash(tmp_path):
    root=tmp_path/'collector'; fetch=API(); client=collector.OxBlueClient(CREDENTIAL,fetch=fetch)
    first=collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    receipts=list((root/'receipts').glob('*.json')); receipts[0].unlink()
    fetch.calls.clear()
    again=collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert again['sites']['las-vegas']['source_hours']==first['sites']['las-vegas']['source_hours']
    assert len(list((root/'receipts').glob('*.json')))==2
    assert len(list((root/'photos').glob('*.jpg')))==2
    assert not any('/pro/save_jpg/' in url for url,_ in fetch.calls)


def test_live_archived_camera_is_never_healthy_even_with_valid_originals(tmp_path):
    now=datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    state=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(archived=True)),
        state_root=tmp_path/'collector',window=collector.collection_window(now=now),
        inspect=inspection,min_free_bytes=0)
    item=state['sites']['las-vegas']
    assert item['source_connection']['state']=='error'
    assert item['source_connection']['code']=='OXBLUE_SOURCE_OFFLINE'
    assert item['mode']=='live'


def test_reference_window_excludes_future_and_historical_range_is_bounded():
    result=window()
    assert result['mode']=='historical_test' and result['end'].isoformat()=='2025-10-04T00:00:00-07:00'
    assert (result['end'].astimezone(timezone.utc)-result['start'].astimezone(timezone.utc)).total_seconds()==86400
    with pytest.raises(collector.CollectorError):
        collector.collection_window(start=date(2025,8,1),end=date(2025,10,3))
    with pytest.raises(collector.CollectorError):
        collector.collection_window(as_of=date(2025,10,3),start=date(2025,10,3),end=date(2025,10,4))


def test_dst_ambiguous_provider_timestamp_fails_closed():
    with pytest.raises(collector.CollectorError,match='OXBLUE_CAPTURE_TIME_INVALID'):
        collector.capture_instant('20251102','013000','America/Los_Angeles')


def test_ambiguous_time_does_not_block_other_hours_on_fall_back_day(tmp_path):
    now = datetime.fromisoformat('2025-11-02T03:20:00-08:00')
    root = tmp_path/'collector'
    fetch = API(times=['001500','011500','021500'],dates=('20251102',))
    state = collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=root,window=collector.collection_window(now=now),inspect=inspection,min_free_bytes=0)
    item = state['sites']['las-vegas']
    assert item['source_hours'] == ['2025-11-02T00:00:00-07:00','2025-11-02T02:00:00-08:00']
    assert item['source_connection']['code'] == 'OXBLUE_CAPTURE_TIME_INVALID'
    assert {path.name for path in (root/'photos').iterdir()} == {
        PROFILE['filename_prefix']+'20251102-001500.jpg',PROFILE['filename_prefix']+'20251102-021500.jpg'}


def test_credential_file_requires_loadcredential_and_exact_json_schema(tmp_path,monkeypatch):
    monkeypatch.delenv('CREDENTIALS_DIRECTORY',raising=False)
    with pytest.raises(collector.CollectorError,match='OXBLUE_AUTH_REQUIRED'):collector.read_credential()
    monkeypatch.setenv('CREDENTIALS_DIRECTORY',str(tmp_path))
    (tmp_path/'source-session').write_text(json.dumps(CREDENTIAL),encoding='utf8')
    (tmp_path/'source-session').chmod(0o600)
    assert collector.read_credential()==CREDENTIAL
    (tmp_path/'source-session').write_text(json.dumps({**CREDENTIAL,'session_token':'bad\r\nheader'}))
    with pytest.raises(collector.CollectorError):collector.read_credential()


@pytest.mark.parametrize('failure,code', [
    ((403,'application/json',b'private-body'),'OXBLUE_FORBIDDEN'),
    ((302,'text/html',b'login'),'OXBLUE_REDIRECT'),
    ((200,'text/html',b'login'),'OXBLUE_SOURCE_METADATA_INVALID'),
    (TimeoutError('https://private/?token=secret'),'OXBLUE_TIMEOUT'),
])
def test_actual_request_errors_are_stable_and_never_echo_private_responses(tmp_path,failure,code):
    def fetch(*args,**kwargs):
        if isinstance(failure,Exception):raise failure
        return failure
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=tmp_path/'collector',window=window(),inspect=inspection,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code']==code
    assert 'private' not in json.dumps(result) and 'secret' not in json.dumps(result)


def test_guard_failure_creates_neither_original_nor_receipt(tmp_path):
    from photo_guard import GuardUnavailable
    def guard(raw):raise GuardUnavailable('private socket path')
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API()),
        state_root=tmp_path/'collector',window=window(),inspect=guard,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code']=='OXBLUE_GUARD_UNAVAILABLE'
    assert not list((tmp_path/'collector').rglob('*.jpg'))
    assert not list((tmp_path/'collector'/'receipts').glob('*.json'))


def test_historical_mode_never_publishes_into_live_ingress_inbox(tmp_path):
    collector.collect_once([PROFILE,BREA],collector.OxBlueClient(CREDENTIAL,fetch=API(cameras=(CAMERA,BREA['camera_id']))),
        state_root=tmp_path/'collector',window=window(),inspect=inspection,min_free_bytes=0,
        inbox_root=tmp_path/'inbox')
    assert not (tmp_path/'inbox').exists()


def test_live_inbox_filename_matches_existing_approved_ingress_contract(tmp_path):
    from project_photo_ingress import parse_captured_at, route_flat_inbox
    profiles = [PROFILE, BREA]
    client = collector.OxBlueClient(CREDENTIAL,fetch=API(cameras=(CAMERA,BREA['camera_id'])))
    inbox = tmp_path/'inbox'
    now=datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    ingress_profiles = [ingress_profile(profile) for profile in profiles]
    kwargs = {'state_root':tmp_path/'collector','window':collector.collection_window(now=now),
        'inspect':inspection,'min_free_bytes':0,'inbox_root':inbox,'ingress_profiles':ingress_profiles}
    collector.collect_once(profiles, client, **kwargs)
    files = {path.name:path.read_bytes() for path in inbox.glob('*.jpg')}
    assert len(files) == 4 and not any(path.is_dir() for path in inbox.iterdir())
    assert route_flat_inbox(inbox, ingress_profiles, now=datetime.now(timezone.utc)+timedelta(minutes=6)) == {
        'routed':4, 'skipped':0, 'conflicts':0}
    for profile in ingress_profiles:
        routed = list((inbox/profile['site_code']/profile['view_key']).glob('*.jpg'))
        assert sorted(parse_captured_at(path.name,profile) for path in routed) == [
            '2025-10-03T10:59:00-07:00','2025-10-03T12:34:00-07:00']
        assert all(path.read_bytes() == files[path.name] for path in routed)
    collector.collect_once(profiles, client, **kwargs)
    assert not list(inbox.glob('*.jpg'))
    assert len(list((tmp_path/'collector'/'photos').glob('*.jpg'))) == 4


@pytest.mark.parametrize('binding', ['missing','wrong_site','wrong_view','wrong_zone','wrong_time','ambiguous'])
def test_live_inbox_requires_a_unique_approved_route(tmp_path, binding):
    other = ingress_profile(BREA,capture_pattern=r'(?P<captured_at>\d{8}-\d{6})\.jpg$')
    profiles = {
        'missing':[ingress_profile(PROFILE,enabled=False)],
        'wrong_site':[other],
        'wrong_view':[ingress_profile(PROFILE,view_key='other')],
        'wrong_zone':[ingress_profile(PROFILE,timezone='America/Denver')],
        'wrong_time':[ingress_profile(PROFILE,capture_pattern=r'(?P<captured_at>\d{8}-\d{4})\d{2}\.jpg$',
                                     capture_format='%Y%m%d-%H%M')],
        'ambiguous':[other,ingress_profile(PROFILE)],
    }[binding]
    root = tmp_path/'collector'
    inbox = tmp_path/'inbox'
    now = datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    state = collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['123405'])),
        state_root=root,window=collector.collection_window(now=now),inspect=inspection,min_free_bytes=0,
        inbox_root=inbox,ingress_profiles=profiles)
    item = state['sites']['las-vegas']
    expected = 'OXBLUE_VISION_PROFILE_NOT_CONFIGURED' if binding == 'missing' else 'OXBLUE_SOURCE_CONFIG_INVALID'
    assert item['source_connection']['state'] == 'error'
    assert item['source_connection']['code'] == expected and expected in item['codes']
    assert item['guard_validated'] is True and item['source_hours'] == ['2025-10-03T12:00:00-07:00']
    assert not inbox.exists()
    assert next((root/'photos').glob('*.jpg')).read_bytes() == JPEG+b'123405'
    assert len(list((root/'receipts').glob('*.json'))) == 1


@pytest.mark.parametrize('competing_folder', ['canonical','inbox'])
def test_photo_publication_never_overwrites_a_concurrently_created_target(tmp_path, monkeypatch, competing_folder):
    inbox = tmp_path/'inbox'
    photos = tmp_path/'collector'/'photos'
    filename = PROFILE['filename_prefix']+'20251003-123400.jpg'
    target = (inbox if competing_folder == 'inbox' else photos)/filename
    mkstemp = collector.tempfile.mkstemp

    def create_during_stage(*args, **kwargs):
        staged = mkstemp(*args, **kwargs)
        if kwargs.get('dir') == target.parent:
            target.write_bytes(b'competing original')
        return staged

    monkeypatch.setattr(collector.tempfile,'mkstemp',create_during_stage)
    now = datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    state = collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['123400'])),
        state_root=tmp_path/'collector',window=collector.collection_window(now=now),
        inspect=inspection,min_free_bytes=0,inbox_root=inbox,ingress_profiles=[ingress_profile(PROFILE)])
    assert state['sites']['las-vegas']['source_connection']['code'] == 'OXBLUE_ORIGINAL_CONFLICT'
    assert target.read_bytes() == b'competing original'
    if competing_folder == 'inbox':
        assert (photos/filename).read_bytes() == JPEG+b'123400'
    else:
        assert not inbox.exists()


def test_preexisting_hardlinked_canonical_original_is_rejected_on_first_collection(tmp_path):
    root = tmp_path/'collector'
    photos = root/'photos'
    photos.mkdir(parents=True)
    source = tmp_path/'external.jpg'
    source.write_bytes(JPEG+b'105900')
    target = photos/(PROFILE['filename_prefix']+'20251003-105900.jpg')
    target.hardlink_to(source)
    result = collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['105900'])),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code'] == 'OXBLUE_ORIGINAL_CONFLICT'
    assert source.read_bytes() == target.read_bytes() == JPEG+b'105900'
    assert not list((root/'receipts').iterdir())


def test_immutable_publish_leaves_one_link_even_if_staging_cleanup_is_interrupted(tmp_path, monkeypatch):
    target = tmp_path/'original.jpg'
    unlink = Path.unlink

    def interrupt_staging_cleanup(path, *args, **kwargs):
        if path.parent == tmp_path and path.name.startswith('.collector-'):
            raise SystemExit('interrupted before staging cleanup')
        return unlink(path,*args,**kwargs)

    monkeypatch.setattr(Path,'unlink',interrupt_staging_cleanup)
    with pytest.raises(SystemExit,match='interrupted before staging cleanup'):
        collector._atomic(target,JPEG,immutable=True)

    assert target.read_bytes() == JPEG and target.stat().st_nlink == 1
    assert list(tmp_path.iterdir()) == [target]


def test_missing_hours_are_retried_and_new_later_capture_does_not_replace_old_original(tmp_path):
    root=tmp_path/'collector'
    first=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['100100'])),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    after=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['100100','105900','110500'])),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert len(first['sites']['las-vegas']['source_hours'])==1
    assert len(after['sites']['las-vegas']['source_hours'])==2
    assert len(list((root/'photos').glob('*.jpg')))==3
    assert after['sites']['las-vegas']['source_connection']['captured_at']=='2025-10-03T11:05:00-07:00'


def test_original_corruption_fails_closed_without_overwriting_bytes(tmp_path):
    root=tmp_path/'collector'; client=collector.OxBlueClient(CREDENTIAL,fetch=API())
    collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    path=next((root/'photos').glob('*.jpg'));path.write_bytes(b'changed')
    result=collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code']=='OXBLUE_ORIGINAL_CONFLICT'
    assert path.read_bytes()==b'changed'


def test_same_second_collects_distinct_store_originals_in_one_folder(tmp_path):
    profiles = [PROFILE, BREA]
    fetch = API(times=['105900'], cameras=(CAMERA,BREA['camera_id']))
    root = tmp_path/'collector'
    state = collector.collect_once(profiles, collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    for profile in profiles:
        assert state['sites'][profile['site_code']]['source_connection']['captured_at'] == '2025-10-03T10:59:00-07:00'
    expected = {PROFILE['filename_prefix']+'20251003-105900.jpg':JPEG+b'105900',
        BREA['filename_prefix']+'20251003-105900.jpg':JPEG+b'105900'+BREA['camera_id'].encode()}
    assert {path.name:path.read_bytes() for path in (root/'photos').iterdir()} == expected
    assert not (root/'originals').exists()
    receipts = [json.loads(path.read_text()) for path in (root/'receipts').glob('*.json')]
    assert {item['relative_path'] for item in receipts} == {'photos/'+name for name in expected}
    assert all(item['source_sha256'] == hashlib.sha256(expected[item['source_filename']]).hexdigest() for item in receipts)


def test_preexisting_same_name_with_different_bytes_is_not_overwritten(tmp_path):
    root = tmp_path/'collector'
    (root/'photos').mkdir(parents=True)
    existing = root/'photos'/(PROFILE['filename_prefix']+'20251003-105900.jpg')
    existing.write_bytes(JPEG+b'bad900')
    result = collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['105900'])),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code'] == 'OXBLUE_ORIGINAL_CONFLICT'
    assert existing.read_bytes() == JPEG+b'bad900'
    assert not list((root/'receipts').iterdir())


@pytest.mark.parametrize('duplicate', [
    {'site_code':PROFILE['site_code']},
    {'camera_id':PROFILE['camera_id']},
    {'filename_prefix':PROFILE['filename_prefix']},
    {'filename_prefix':PROFILE['filename_prefix'].lower()},
])
def test_ambiguous_enabled_profiles_fail_before_disk_or_network(tmp_path, duplicate):
    profiles = [PROFILE, {**BREA, **duplicate}]
    root = tmp_path/'collector'
    config = tmp_path/'collector.json'
    config.write_text(json.dumps({'schema_version':1,'profiles':profiles}))
    config.chmod(0o600)
    with pytest.raises(collector.CollectorError, match='OXBLUE_SOURCE_CONFIG_INVALID'):
        collector.load_profiles(config)
    fetch = API()
    with pytest.raises(collector.CollectorError, match='OXBLUE_SOURCE_CONFIG_INVALID'):
        collector.collect_once(profiles,collector.OxBlueClient(CREDENTIAL,fetch=fetch),
            state_root=root,window=window(),inspect=inspection,min_free_bytes=0,inbox_root=tmp_path/'inbox')
    assert not fetch.calls
    assert not root.exists() and not (tmp_path/'inbox').exists()


def test_catalogue_allows_nine_approved_profiles_and_disabled_alternatives(tmp_path):
    profiles = [{**PROFILE, 'site_code':f'site-{i}', 'camera_id':f'{i:032x}',
        'filename_prefix':f'catalogue-{i}-'} for i in range(9)]
    profiles.append({**profiles[0], 'enabled':False})
    config = tmp_path/'collector.json'
    config.write_text(json.dumps({'schema_version':1,'profiles':profiles}))
    config.chmod(0o600)
    assert collector.load_profiles(config) == profiles


@pytest.mark.parametrize('remove_sqlite_row', [False, True])
def test_legacy_receipt_preserves_original_and_repairs_missing_index(tmp_path, remove_sqlite_row):
    root = tmp_path/'collector'
    fetch = API(times=['105900'])
    client = collector.OxBlueClient(CREDENTIAL,fetch=fetch)
    kwargs = {'state_root':root,'window':window(),'inspect':inspection,'min_free_bytes':0}
    first = collector.collect_once([PROFILE],client,**kwargs)
    receipt_path = next((root/'receipts').glob('*.json'))
    metadata = json.loads(receipt_path.read_text())
    original = root/metadata['relative_path']
    metadata['relative_path'] = 'originals/las-vegas/oxblue-main/20251003-105900_'+metadata['source_sha256']+'.jpg'
    legacy_path = root/metadata['relative_path']
    legacy_path.parent.mkdir(parents=True,exist_ok=True)
    original.rename(legacy_path)
    legacy_receipt = json.dumps(metadata,sort_keys=True,separators=(',',':'))
    receipt_path.write_text(legacy_receipt)
    with sqlite3.connect(root/'receipts.sqlite3') as connection:
        if remove_sqlite_row:
            connection.execute('DELETE FROM receipts')
        else:
            connection.execute('UPDATE receipts SET metadata=?',(legacy_receipt,))
    fetch.calls.clear()
    again = collector.collect_once([PROFILE],client,**kwargs)
    assert again['sites']['las-vegas']['source_hours'] == first['sites']['las-vegas']['source_hours']
    assert legacy_path.read_bytes() == JPEG+b'105900' and not original.exists()
    assert receipt_path.read_text() == legacy_receipt
    assert any('/pro/save_jpg/' in url for url,_ in fetch.calls) is remove_sqlite_row
    with sqlite3.connect(root/'receipts.sqlite3') as connection:
        assert connection.execute('SELECT metadata FROM receipts').fetchone() == (legacy_receipt,)


def test_one_unavailable_camera_does_not_block_another_store(tmp_path):
    root = tmp_path/'collector'
    fetch = API(times=['105900'])
    state = collector.collect_once([BREA,PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert state['sites']['brea']['source_connection']['code'] == 'OXBLUE_CAMERA_NOT_AVAILABLE'
    assert state['sites']['las-vegas']['guard_validated'] is True
    assert [path.name for path in (root/'photos').iterdir()] == [PROFILE['filename_prefix']+'20251003-105900.jpg']


@pytest.mark.parametrize('explicit_range', [False, True])
def test_historical_capture_day_follows_each_store_timezone(tmp_path, explicit_range):
    profile = {**PROFILE, 'site_code':'pittsburgh', 'camera_id':'d'*32,
        'filename_prefix':'Pittsburgh-', 'timezone':'America/New_York'}
    fetch = API(times=['000100','235900'],cameras=(profile['camera_id'],))
    reference = date(2025,10,3)
    request = collector.collection_window(as_of=reference, start=reference, end=reference) if explicit_range else window()
    root = tmp_path/'collector'
    state = collector.collect_once([profile],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=root,window=request,inspect=inspection,min_free_bytes=0)
    assert {path.name for path in (root/'photos').iterdir()} == {
        'Pittsburgh-20251003-000100.jpg','Pittsburgh-20251003-235900.jpg'}
    assert state['sites']['pittsburgh']['source_hours'] == [
        '2025-10-03T00:00:00-04:00','2025-10-03T23:00:00-04:00']


def test_http_transport_caps_deadline_body_redirect_and_pins_host(monkeypatch):
    captured={}
    class Connection:
        transport=None
        def __init__(self,host,addresses,deadline):
            self.transport=self;captured.update(host=host,addresses=addresses,deadline=deadline)
        def request(self,method,target,headers):captured.update(method=method,target=target,headers=headers)
        def settimeout(self,value):pass
        def remaining(self):return 1
        def getresponse(self):return self
        status=302
        def getheader(self,key,default=''):return default
        def abort(self):pass
        def close(self):captured['closed']=True
    monkeypatch.setattr(collector,'_public_addresses',lambda host,deadline:['approved-public-ip'])
    monkeypatch.setattr(collector,'_PinnedHTTPS',Connection)
    assert collector.fetch_https('https://api.oxblue.com/v1/cameras',{},max_bytes=10,timeout=20)==(302,'',b'')
    assert captured['host']=='api.oxblue.com' and captured['addresses']==['approved-public-ip']
    assert captured['method']=='GET' and captured['closed'] is True
    with pytest.raises(collector.CollectorError):
        collector.fetch_https('https://127.0.0.1/internal',{},max_bytes=10,timeout=20)


def test_rejected_hour_does_not_prevent_other_real_hour_from_being_collected(tmp_path):
    api=API()
    def fetch(url,headers,**kwargs):
        if '/save_jpg/20251003/105900/' in url:return 200,'image/jpeg',b'html failure'
        return api(url,headers,**kwargs)
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=tmp_path/'collector',window=window(),inspect=inspection,min_free_bytes=0)
    item=result['sites']['las-vegas']
    assert item['source_hours']==['2025-10-03T12:00:00-07:00']
    assert item['guard_validated'] is True
    assert 'OXBLUE_NOT_IMAGE' in item['codes']


def test_archive_support_true_is_required_for_healthy_live_source(tmp_path):
    now=datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API()),
        state_root=tmp_path/'collector',window=collector.collection_window(now=now),inspect=inspection,min_free_bytes=0)
    connection=result['sites']['las-vegas']['source_connection']
    assert connection['state']=='image_access_ok' and connection['code']=='OXBLUE_IMAGE_ACCESS_OK'
    assert connection['is_archiving'] is True and connection['source_status']==1


def test_live_capture_missing_the_last_completed_hour_is_stale(tmp_path):
    now=datetime.fromisoformat('2025-10-03T13:15:00-07:00')
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API(times=['115900'])),
        state_root=tmp_path/'collector',window=collector.collection_window(now=now),inspect=inspection,min_free_bytes=0)
    assert result['sites']['las-vegas']['source_connection']['code']=='OXBLUE_STALE_CAPTURE'


def test_same_image_bytes_cannot_fulfil_two_source_hours(tmp_path):
    api=API()
    def fetch(url,headers,**kwargs):
        if '/pro/save_jpg/' in url:return 200,'image/jpeg',JPEG
        return api(url,headers,**kwargs)
    result=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=tmp_path/'collector',window=window(),inspect=inspection,min_free_bytes=0)
    item=result['sites']['las-vegas']
    assert item['source_hours']==['2025-10-03T10:00:00-07:00']
    assert 'OXBLUE_REPEATED_IMAGE' in item['codes']


@pytest.mark.parametrize('source_state,code,exit_code,marker', [
    ('historical_test','OXBLUE_MISSING_HOURLY_PHOTO',2,'OXBLUE_COLLECTION_PARTIAL'),
    ('error','OXBLUE_AUTH_REQUIRED',1,'OXBLUE_COLLECTION_FAILED'),
])
def test_main_distinguishes_partial_historical_coverage_from_failure(monkeypatch,capsys,source_state,code,exit_code,marker):
    monkeypatch.setattr(sys,'argv',['oxblue_collector','--as-of','2025-10-03'])
    monkeypatch.setattr(collector,'load_profiles',lambda path:[PROFILE])
    monkeypatch.setattr(collector,'read_credential',lambda:CREDENTIAL)
    monkeypatch.setattr(collector,'collect_once',lambda *args,**kwargs:{'sites':{'las-vegas':{
        'codes':[code],'source_connection':{'state':source_state}}}})
    assert collector.main() == exit_code
    assert json.loads(capsys.readouterr().out)['code'] == marker


@pytest.mark.parametrize('flags,read_ingress', [
    (['--inbox-root','live-photos'],True),
    (['--inbox-root','live-photos','--as-of','2025-10-03'],False),
    ([],False),
])
def test_main_loads_protected_ingress_configuration_only_for_live_publication(monkeypatch,flags,read_ingress):
    reads = []
    bound = [ingress_profile(PROFILE)]

    def fake_load(path):
        reads.append(path)
        return bound

    def fake_collect(*args, **kwargs):
        assert kwargs.get('ingress_profiles') == (bound if read_ingress else None)
        return {'sites': {'las-vegas':{'codes':[],'source_connection':{'state':'historical_test'}}}}

    monkeypatch.setattr(sys,'argv',['oxblue_collector',*flags])
    monkeypatch.setattr(collector,'load_profiles',lambda path:[PROFILE])
    monkeypatch.setattr(collector,'load_ingress_config',fake_load,raising=False)
    monkeypatch.setattr(collector,'read_credential',lambda:CREDENTIAL)
    monkeypatch.setattr(collector,'collect_once',fake_collect)
    assert collector.main() == 0
    assert reads == (['/etc/alo-vision/ingress.json'] if read_ingress else [])


def test_receipt_written_before_sqlite_commit_is_recovered_without_original_conflict(tmp_path):
    root=tmp_path/'collector';client=collector.OxBlueClient(CREDENTIAL,fetch=API())
    collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    before={path.name:path.read_bytes() for path in (root/'receipts').glob('*.json')}
    with sqlite3.connect(root/'receipts.sqlite3') as connection:
        connection.execute('DELETE FROM receipts')
    again=collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert again['sites']['las-vegas']['source_connection']['state']=='historical_test'
    assert again['sites']['las-vegas']['source_hours']==['2025-10-03T10:00:00-07:00','2025-10-03T12:00:00-07:00']
    assert {path.name:path.read_bytes() for path in (root/'receipts').glob('*.json')}==before


def test_repeated_image_in_an_older_day_cannot_make_current_source_hour_healthy(tmp_path):
    root=tmp_path/'collector';api=API()
    def fetch(url,headers,**kwargs):
        if '/pro/save_jpg/' in url:return 200,'image/jpeg',JPEG
        return api(url,headers,**kwargs)
    client=collector.OxBlueClient(CREDENTIAL,fetch=fetch)
    collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    now=datetime.fromisoformat('2025-10-04T13:15:00-07:00')
    later=collector.collect_once([PROFILE],client,state_root=root,window=collector.collection_window(now=now),
        inspect=inspection,min_free_bytes=0)
    assert later['sites']['las-vegas']['source_hours']==[]
    assert later['sites']['las-vegas']['source_connection']['code']=='OXBLUE_STALE_CAPTURE'


def test_end_to_end_collector_state_is_accepted_by_monitor_with_historical_mode_preserved(tmp_path):
    import oxblue_monitor
    root=tmp_path/'collector'
    collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=API()),
        state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    source={'view_key':'oxblue-main','camera_id':CAMERA,'collector_state_path':str(root/'health.json')}
    checked=datetime.now(timezone.utc)
    # This is the adapter used by the real protected monitor, with no generic URL probe.
    result,coverage=oxblue_monitor.collector_source(source,PROFILE,now=checked,slots=oxblue_monitor.completed_hours(checked,PROFILE['timezone']))
    assert result['state']=='error' and result['code']=='OXBLUE_HISTORICAL_TEST'
    assert coverage['mode']=='historical_test' and coverage['received_hours']==2


def test_tampered_sqlite_receipt_cannot_count_an_external_path_as_guarded_original(tmp_path):
    root=tmp_path/'collector';client=collector.OxBlueClient(CREDENTIAL,fetch=API(times=['105900']))
    collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    (tmp_path/'external.jpg').write_bytes(JPEG+b'105900')
    with sqlite3.connect(root/'receipts.sqlite3') as connection:
        row=connection.execute('SELECT metadata FROM receipts').fetchone()
        value=json.loads(row[0]);value['relative_path']='../external.jpg'
        connection.execute('UPDATE receipts SET metadata=?',(json.dumps(value),))
    next((root/'receipts').glob('*.json')).unlink()
    after=collector.collect_once([PROFILE],client,state_root=root,window=window(),inspect=inspection,min_free_bytes=0)
    assert after['sites']['las-vegas']['source_connection']['code']=='OXBLUE_RECEIPT_INVALID'
    assert after['sites']['las-vegas']['guard_validated'] is False


def test_explicit_range_uses_actual_end_as_monitor_reference_below_later_ceiling(tmp_path):
    import oxblue_monitor
    bounded=collector.collection_window(as_of=date(2025,10,3),start=date(2025,9,9),end=date(2025,9,15))
    assert bounded['as_of']=='2025-09-15'
    api=API()
    def fetch(url,headers,**kwargs):
        if url.endswith('/dates'):return 200,'application/json',b'{"dates":["20250915"]}'
        return api(url,headers,**kwargs)
    root=tmp_path/'collector'
    state=collector.collect_once([PROFILE],collector.OxBlueClient(CREDENTIAL,fetch=fetch),
        state_root=root,window=bounded,inspect=inspection,min_free_bytes=0)
    assert state['sites']['las-vegas']['historical_as_of']=='2025-09-15'
    checked=datetime.now(timezone.utc)
    connection,coverage=oxblue_monitor.collector_source(
        {'view_key':'oxblue-main','camera_id':CAMERA,'collector_state_path':str(root/'health.json')},
        PROFILE,now=checked,slots=oxblue_monitor.completed_hours(checked,PROFILE['timezone']))
    assert connection['code']=='OXBLUE_HISTORICAL_TEST'
    assert coverage['historical_as_of']=='2025-09-15' and coverage['received_hours']==2
