from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import socket
import sqlite3
import ssl
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

import pytest
from protected_file_fixtures import protected_files

import oxblue_monitor as monitor


@pytest.fixture(autouse=True)
def provisioned_monitor_files(tmp_path,protected_files):
    protected_files(tmp_path/'ingress.json')
    protected_files(tmp_path/'collector-health.json')
    protected_files(tmp_path/'collector-config.json')

NOW = datetime(2026, 12, 4, 12, 15, tzinfo=timezone.utc)
PROFILE = dict(site_code='las-vegas', location_id='loc', schedule_id='schedule',
               view_key='overview', mapping_version='v1', timezone='America/Los_Angeles', enabled=True)
SOURCE = dict(view_key='overview',url='https://snapshot.example/approved', allowed_hosts=['snapshot.example'])


def receipt(captured, *, profile=PROFILE, status='enqueued', sha=None):
    captured = captured.isoformat()
    sha = sha or hashlib.sha256(captured.encode()).hexdigest()
    identity = ':'.join(str(profile[k]) for k in ('site_code','location_id','schedule_id','view_key','mapping_version'))
    rid = str(uuid5(NAMESPACE_URL, f'aloha-photo-receipt:{identity}:{captured}:{sha}'))
    request_id = str(uuid5(NAMESPACE_URL, f'aloha-photo-intake:{rid}'))
    return dict(receipt_id=rid, site_code=profile['site_code'], captured_at=captured,
                source_sha256=sha, status=status, updated_at=NOW.isoformat(),
                source_path=f'/inbox/{profile["site_code"]}/{profile["view_key"]}/original.jpg',
                file_uploaded=1, candidate_id=request_id, request_id=request_id, daily_record_id='daily')


def ledger(tmp_path, rows):
    path=tmp_path/'receipts.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE receipts (receipt_id TEXT, site_code TEXT, captured_at TEXT, source_sha256 TEXT, status TEXT, updated_at TEXT, source_path TEXT, file_uploaded INTEGER, candidate_id TEXT, request_id TEXT, daily_record_id TEXT)')
        for row in rows:
            db.execute('INSERT INTO receipts VALUES ('+','.join('?' for _ in row)+')', tuple(row.values()))
    return path


def state(tmp_path, rows, **kw):
    return monitor.build_state([PROFILE], ledger(tmp_path,rows), now=NOW, **kw)['sites']['las-vegas']


def test_unconfigured_is_error_even_when_all_receipts_are_fresh(tmp_path):
    rows=[receipt(NOW.replace(minute=5)-timedelta(hours=i)) for i in range(1,25)]
    result=state(tmp_path,rows)
    assert result['status']=='error'
    assert 'OXBLUE_SOURCE_NOT_CONFIGURED' in result['codes']
    assert result['missing_hours']==[]
    assert result['received_hours']==24


def test_probe_has_no_capture_timestamp_and_cannot_fill_missing_hours(tmp_path):
    result=state(tmp_path,[], probe_config={'sources':{'las-vegas':SOURCE}}, probe=lambda *a,**kw: {'state':'image_access_ok','code':'OXBLUE_IMAGE_ACCESS_OK','checked_at':NOW.isoformat()})
    assert result['source_connection']['state']=='image_access_ok'
    assert result['status']=='error'
    assert len(result['missing_hours'])==24
    assert 'latest_captured_at' not in result
    assert 'OXBLUE_STALE_CAPTURE' in result['codes']


def test_other_camera_does_not_satisfy_hour_and_stale_capture_uses_captured_not_update(tmp_path):
    rows=[receipt(NOW-timedelta(days=20)),receipt(NOW-timedelta(hours=1),profile={**PROFILE,'view_key':'other'})]
    result=state(tmp_path, rows)
    assert len(result['missing_hours'])==24
    assert 'OXBLUE_STALE_CAPTURE' in result['codes']


def test_repeated_bytes_cannot_fill_24_hours(tmp_path):
    result=state(tmp_path,[receipt(NOW-timedelta(hours=i),sha='a'*64) for i in range(1,25)])
    assert result['received_hours']==1


def test_registration_pending_and_rejected_are_not_successful_photos(tmp_path):
    rows=[receipt(NOW-timedelta(hours=1),status='uploaded'),receipt(NOW-timedelta(hours=2),status='blocked')]
    result=state(tmp_path,rows)
    assert result['received_hours']==0
    assert 'OXBLUE_REGISTRATION_PENDING' in result['codes']
    assert 'OXBLUE_INGRESS_REJECTED' in result['codes']


def test_grace_and_dst_return_24_distinct_completed_absolute_slots():
    before=datetime(2026,12,4,12,9,tzinfo=timezone.utc)
    after=before+timedelta(minutes=1)
    assert monitor.completed_hours(before,'America/Los_Angeles')[-1].hour==2
    assert monitor.completed_hours(after,'America/Los_Angeles')[-1].hour==3
    slots=monitor.completed_hours(datetime(2026,11,1,11,15,tzinfo=timezone.utc),'America/Los_Angeles')
    assert len({hour.astimezone(timezone.utc) for hour in slots})==24
    assert len([h for h in slots if h.hour==1])==2


def test_disabled_skips_probe_and_missing_ledger(tmp_path):
    result=monitor.build_state([{**PROFILE,'enabled':False}],tmp_path/'absent',now=NOW,probe=lambda *a,**kw:pytest.fail())['sites']['las-vegas']
    assert result['status']=='disabled'
    assert result['missing_hours']==[]


def test_unavailable_ledger_fails_closed_without_exposing_path(tmp_path):
    path=tmp_path/'private-secret.sqlite3'
    result=monitor.build_state([PROFILE],path,now=NOW)
    assert 'OXBLUE_RECEIPT_LEDGER_UNAVAILABLE' in result['sites']['las-vegas']['codes']
    assert str(path) not in json.dumps(result)
    assert not path.exists()


@pytest.mark.parametrize('status,body,expected',[(200,b'<html>login</html>','NOT_IMAGE'),(401,b'secret','AUTH_REQUIRED'),(403,b'secret','FORBIDDEN'),(302,b'secret','REDIRECT')])
def test_probe_http_failures_are_safe(status,body,expected):
    result=monitor.probe_source(SOURCE,now=NOW,fetch=lambda *a:(status,'text/html',body),inspect=lambda b:pytest.fail())
    assert result['code']=='OXBLUE_'+expected
    assert 'secret' not in json.dumps(result)
    assert 'snapshot.example' not in json.dumps(result)


@pytest.mark.parametrize('error,code',[(TimeoutError(),'TIMEOUT'),(socket.gaierror(),'DNS_ERROR'),(ssl.SSLError(),'TLS_ERROR')])
def test_probe_network_failures(error,code):
    def fail(*a): raise error
    assert monitor.probe_source(SOURCE,now=NOW,fetch=fail)['code']=='OXBLUE_'+code


def test_oversize_and_fake_image_never_pass_guard():
    def reject(_): raise ValueError('private decoder detail')
    result=monitor.probe_source(SOURCE,now=NOW,fetch=lambda *a:(200,'image/jpeg',b'fake'),inspect=reject)
    assert result['code']=='OXBLUE_NOT_IMAGE'
    result=monitor.probe_source(SOURCE,now=NOW,fetch=lambda *a:(200,'image/jpeg',b'x'*(20*1024*1024+1)),inspect=lambda b:pytest.fail())
    assert result['code']=='OXBLUE_NOT_IMAGE'


def test_guard_inspected_image_is_access_only():
    result=monitor.probe_source(SOURCE,now=NOW,fetch=lambda *a:(200,'image/jpeg',b'jpeg'),inspect=lambda b:{'format':'JPEG'})
    assert result['state']=='image_access_ok'
    assert set(result)=={'state','code','checked_at','http_status'}


@pytest.mark.parametrize('url,hosts',[('http://snapshot.example/a',['snapshot.example']),('https://127.0.0.1/a',['127.0.0.1']),('https://user:pass@snapshot.example/a',['snapshot.example']),('https://evil.example/a',['snapshot.example']),('https://snapshot.example:8443/a',['snapshot.example'])])
def test_invalid_approved_target_never_fetches(url,hosts):
    result=monitor.probe_source(dict(url=url,allowed_hosts=hosts),now=NOW,fetch=lambda *a:pytest.fail())
    assert result['code']=='OXBLUE_SOURCE_CONFIG_INVALID'


def test_dns_rejects_all_private_or_mixed_answers_before_connect(monkeypatch):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *a,**kw:[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443)),(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443))])
    monkeypatch.setattr(socket.socket,'connect',lambda *a:pytest.fail('must not connect'))
    assert monitor.probe_source(SOURCE,now=NOW)['code']=='OXBLUE_DNS_ERROR'


def test_atomic_state_write_and_stale_state(tmp_path):
    path=tmp_path/'health.json'
    value={'schema_version':1,'checked_at':NOW.isoformat(),'sites':{}}
    monitor.write_state(path,value)
    assert json.loads(path.read_text())==value
    assert monitor.state_is_stale(value,now=NOW+timedelta(minutes=31))
    assert not monitor.state_is_stale(value,now=NOW+timedelta(minutes=5))
    assert monitor.state_is_stale({**value,'checked_at':'2026-12-04T12:15:00'},now=NOW)


def test_only_verified_probe_and_complete_registered_window_is_ok(tmp_path):
    rows=[receipt(NOW.replace(minute=5)-timedelta(hours=i)) for i in range(1,25)]
    result=state(tmp_path,rows,probe_config={'sources':{'las-vegas':SOURCE}},probe=lambda *a,**kw:{'state':'image_access_ok','code':'OXBLUE_IMAGE_ACCESS_OK','checked_at':NOW.isoformat()})
    assert result['status']=='ok'
    assert result['codes']==[]
    assert result['received_hours']==24


def test_source_approval_for_different_view_fails_before_probe(tmp_path):
    result=state(tmp_path,[],probe_config={'sources':{'las-vegas':{**SOURCE,'view_key':'wrong'}}},probe=lambda *a,**kw:pytest.fail())
    assert result['source_connection']['code']=='OXBLUE_SOURCE_CONFIG_INVALID'


def test_bad_candidate_cannot_be_registered_coverage(tmp_path):
    row=receipt(NOW-timedelta(hours=1))
    row['candidate_id']='another-request'
    result=state(tmp_path,[row])
    assert 'OXBLUE_REGISTRATION_PENDING' in result['codes']
    assert result['received_hours']==0


def test_unverified_guard_is_not_source_connection_ok(monkeypatch):
    class GuardUnavailable(RuntimeError): pass
    def unavailable(_): raise GuardUnavailable('private socket detail')
    result=monitor.probe_source(SOURCE,now=NOW,fetch=lambda *a:(200,'image/jpeg',b'jpeg'),inspect=unavailable)
    assert result['code']=='OXBLUE_GUARD_UNAVAILABLE'
    assert result['state']=='error'
    assert 'private' not in json.dumps(result)


def test_config_invalid_and_missing_defaults_never_include_source_details(tmp_path):
    path=tmp_path/'config.json'
    assert monitor.load_probe_config(path)=={'sources':{}}
    path.write_text('{"schema_version":1,"sources":{"las-vegas":{"url":"https://user:secret@example.com/secret"}}}')
    result=monitor.load_probe_config(path)
    assert result=={'sources':{},'invalid':True}
    assert 'secret' not in json.dumps(result)


def test_credentials_are_confined_and_header_injection_rejected(tmp_path,monkeypatch):
    monkeypatch.setenv('CREDENTIALS_DIRECTORY',str(tmp_path))
    (tmp_path/'approved').write_text('Bearer private-test-value\n')
    assert monitor._authorization({**SOURCE,'credential':'approved'})=='Bearer private-test-value'
    for name in ['../approved','/approved','approved']:
        if name=='approved':
            (tmp_path/'approved').write_text('Bearer test\r\nX-Fake: private')
        with pytest.raises(monitor.ProbeError,match='OXBLUE_AUTH_REQUIRED'):
            monitor._authorization({**SOURCE,'credential':name})


def test_approved_dns_address_is_pinned_and_tls_uses_original_host(monkeypatch):
    calls=[]
    class Transport:
        def settimeout(self,value): assert 0<value<=5
        def connect(self,address): calls.append(('connect',address))
        def close(self): pass
    class Context:
        verify_mode=ssl.CERT_REQUIRED
        check_hostname=True
        def wrap_socket(self,raw,*,server_hostname):
            calls.append(('tls_host',server_hostname))
            return raw
    monkeypatch.setattr(socket,'socket',lambda *a:Transport())
    monkeypatch.setattr(socket,'getaddrinfo',lambda *a,**kw:pytest.fail('DNS must not repeat'))
    monkeypatch.setattr(ssl,'create_default_context',lambda:Context())
    addresses=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))]
    connection=monitor._PinnedHTTPS('snapshot.example',addresses,monitor.time.monotonic()+5)
    connection.connect()
    assert calls==[('connect',('8.8.8.8',443)),('tls_host','snapshot.example')]


def test_real_probe_uses_default_validating_ssl_context():
    addresses=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))]
    connection=monitor._PinnedHTTPS('snapshot.example',addresses,monitor.time.monotonic()+5)
    assert connection._context.verify_mode==ssl.CERT_REQUIRED
    assert connection._context.check_hostname
    connection.close()


def test_dns_failure_and_timeout_do_not_print_underlying_errors(monkeypatch,capsys):
    def resolve(*a,**kw): raise OSError('secret-host-and-token')
    monkeypatch.setattr(socket,'getaddrinfo',resolve)
    assert monitor.probe_source(SOURCE,now=NOW)['code']=='OXBLUE_DNS_ERROR'
    assert capsys.readouterr()==('','')


def test_state_writer_refuses_destination_symlink(tmp_path):
    target=tmp_path/'real.json'
    target.write_text('original')
    path=tmp_path/'state.json'
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip('Windows symlink privilege is unavailable')
    with pytest.raises(ValueError): monitor.write_state(path,{'checked_at':NOW.isoformat()})
    assert target.read_text()=='original'


def collector_document(*,mode='live',captured=None,as_of=None):
    slots=monitor.completed_hours(NOW,PROFILE['timezone'])
    return {'schema_version':1,'checked_at':NOW.isoformat(),'sites':{'las-vegas':{
        'site_code':'las-vegas','camera_id':'approved-camera','view_key':'overview',
        'timezone':PROFILE['timezone'],'mode':mode,'historical_as_of':as_of,
        'source_connection':{'state':'historical_test' if mode=='historical_test' else 'image_access_ok',
            'code':'OXBLUE_HISTORICAL_TEST' if mode=='historical_test' else 'OXBLUE_IMAGE_ACCESS_OK',
            'checked_at':NOW.isoformat(),'captured_at':(captured or NOW-timedelta(hours=1)).isoformat(),
            'is_online':True,'is_archiving':True,'source_status':1},'guard_validated':True,
        'source_hours':[slot.isoformat() for slot in slots]}}}


def collector_config(tmp_path,doc):
    path=tmp_path/'collector-health.json';path.write_text(json.dumps(doc))
    path.chmod(0o600)
    return {'sources':{'las-vegas':{'view_key':'overview','camera_id':'approved-camera','collector_state_path':str(path)}}}


def test_official_collector_state_replaces_generic_snapshot_probe(tmp_path):
    config=collector_config(tmp_path,collector_document())
    rows=[receipt(NOW.replace(minute=5)-timedelta(hours=i)) for i in range(1,25)]
    result=state(tmp_path,rows,probe_config=config,probe=lambda *a,**kw:pytest.fail('generic probe must not run'))
    assert result['status']=='ok'
    assert result['source_hourly_coverage']['received_hours']==24
    assert result['received_hours']==24
    assert result['source_connection']['state']=='image_access_ok'


def test_historical_collector_coverage_never_means_current_source_healthy(tmp_path):
    doc=collector_document(mode='historical_test',as_of='2025-10-03')
    reference=datetime(2025,10,4,0,10,tzinfo=ZoneInfo(PROFILE['timezone']))
    doc['sites']['las-vegas']['source_hours']=[h.isoformat() for h in monitor.completed_hours(reference,PROFILE['timezone'])]
    result=state(tmp_path,[],probe_config=collector_config(tmp_path,doc))
    assert result['status']=='error'
    assert 'OXBLUE_HISTORICAL_TEST' in result['codes']
    assert result['source_hourly_coverage']['received_hours']==24
    assert result['source_hourly_coverage']['mode']=='historical_test'
    assert result['received_hours']==0


@pytest.mark.parametrize('mutation,code',[
    (lambda d:d.update(checked_at=(NOW-timedelta(minutes=91)).isoformat()),'OXBLUE_COLLECTOR_STALE'),
    (lambda d:d['sites']['las-vegas'].update(camera_id='different-camera'),'OXBLUE_COLLECTOR_STATE_INVALID'),
    (lambda d:d['sites']['las-vegas'].update(view_key='different-view'),'OXBLUE_COLLECTOR_STATE_INVALID'),
    (lambda d:d['sites']['las-vegas'].update(timezone='Asia/Seoul'),'OXBLUE_COLLECTOR_STATE_INVALID'),
    (lambda d:d['sites']['las-vegas'].update(guard_validated=False),'OXBLUE_COLLECTOR_STATE_INVALID'),
    (lambda d:d['sites']['las-vegas']['source_connection'].update(is_archiving=False),'OXBLUE_ARCHIVE_NOT_SUPPORTED'),
    (lambda d:d['sites']['las-vegas']['source_connection'].update(captured_at=(NOW-timedelta(days=20)).isoformat()),'OXBLUE_STALE_CAPTURE'),
])
def test_collector_state_fails_closed_without_secrets(tmp_path,mutation,code):
    doc=collector_document();mutation(doc)
    result=state(tmp_path,[],probe_config=collector_config(tmp_path,doc))
    assert result['status']=='error'
    assert result['source_connection']['code']==code
    assert 'collector-health.json' not in json.dumps(result)


def test_api_collector_inactive_status_cannot_mark_live_source_ok(tmp_path):
    doc=collector_document()
    doc['sites']['las-vegas']['source_connection']['source_status']=0
    rows=[receipt(NOW.replace(minute=5)-timedelta(hours=i)) for i in range(1,25)]
    result=state(tmp_path,rows,probe_config=collector_config(tmp_path,doc))
    assert result['status']=='error'
    assert result['source_connection']['code']=='OXBLUE_SOURCE_OFFLINE'


def test_empty_historical_archive_preserves_real_zero_coverage(tmp_path):
    doc=collector_document(mode='historical_test',as_of='2025-10-03')
    item=doc['sites']['las-vegas'];item['guard_validated']=False;item['source_hours']=[]
    item['source_connection'].pop('captured_at')
    result=state(tmp_path,[],probe_config=collector_config(tmp_path,doc))
    assert result['source_hourly_coverage']['received_hours']==0
    assert len(result['source_hourly_coverage']['missing_hours'])==24
    assert result['source_connection']['code']=='OXBLUE_CAPTURE_NOT_AVAILABLE'
    assert result['status']=='error'


def test_hourly_collector_previous_window_is_valid_and_counts_current_intersection(tmp_path):
    doc=collector_document();previous=NOW-timedelta(minutes=31)
    item=doc['sites']['las-vegas']
    doc['checked_at']=previous.isoformat();item['source_connection']['checked_at']=previous.isoformat()
    slots=monitor.completed_hours(previous,PROFILE['timezone'])
    item['source_hours']=[hour.isoformat() for hour in slots]
    item['source_connection']['captured_at']=(slots[-1]+timedelta(minutes=5)).isoformat()
    result=state(tmp_path,[],probe_config=collector_config(tmp_path,doc))
    assert result['source_connection']['code'] not in {'OXBLUE_COLLECTOR_STALE','OXBLUE_COLLECTOR_STATE_INVALID'}
    assert result['source_hourly_coverage']['received_hours']==23
    assert len(result['source_hourly_coverage']['missing_hours'])==1
    assert 'OXBLUE_MISSING_HOURLY_PHOTO' in result['codes']


def test_missing_site_in_valid_collector_document_is_unconfigured(tmp_path):
    doc=collector_document();doc['sites']={}
    result=state(tmp_path,[],probe_config=collector_config(tmp_path,doc))
    assert result['source_connection']['code']=='OXBLUE_SOURCE_NOT_CONFIGURED'
    assert result['status']=='error'


COLLECTOR_ONLY = dict(site_code='remote-site', camera_id='a' * 32, view_key='oxblue-main',
                      timezone='America/Denver', enabled=True, filename_prefix='Remote Site #1 - ')


def source_only_binding(tmp_path, *, historical=False, registration_blocked=False):
    mode = 'historical_test' if historical else 'live'
    doc = collector_document(mode=mode, as_of='2025-10-03' if historical else None)
    profile = COLLECTOR_ONLY
    item = doc['sites'].pop('las-vegas')
    item.update({key: profile[key] for key in ('site_code', 'camera_id', 'view_key', 'timezone')})
    doc['sites'][profile['site_code']] = item
    start = (datetime(2025, 10, 3, tzinfo=ZoneInfo('America/Denver')) if historical else
             datetime(2026, 12, 3, 5, tzinfo=ZoneInfo('America/Denver')))
    item['source_hours'] = [(start + timedelta(hours=i)).isoformat() for i in range(11 if historical else 24)]
    item['source_connection']['captured_at'] = item['source_hours'][-1]
    if registration_blocked:
        item['source_connection'].update(state='error', code='OXBLUE_VISION_PROFILE_NOT_CONFIGURED')
    path = tmp_path/'collector-health.json'
    path.write_text(json.dumps(doc))
    path.chmod(0o600)
    return {'sources': {'remote-site': {'camera_id': profile['camera_id'], 'view_key': profile['view_key'],
                                       'collector_state_path': str(path)}}}


@pytest.mark.parametrize('historical,expected', [(False, 24), (True, 11)])
def test_source_only_coverage_cannot_fill_registered_hours(tmp_path, historical, expected):
    config = source_only_binding(tmp_path, historical=historical)
    result = monitor.build_state([], tmp_path/'absent-ledger', now=NOW, probe_config=config,
                                 collector_profiles=[COLLECTOR_ONLY])['sites']['remote-site']
    assert result['source_hourly_coverage']['received_hours'] == expected
    assert len(result['source_hourly_coverage']['missing_hours']) == 24 - expected
    assert result['source_hourly_coverage']['mode'] == ('historical_test' if historical else 'live')
    assert result['received_hours'] == 0
    assert len(result['missing_hours']) == 24
    assert result['status'] == 'error'
    assert 'OXBLUE_VISION_PROFILE_NOT_CONFIGURED' in result['codes']
    assert 'OXBLUE_RECEIPT_LEDGER_UNAVAILABLE' not in result['codes']
    assert COLLECTOR_ONLY['camera_id'] not in json.dumps(result)
    assert str(tmp_path) not in json.dumps(result)


def test_source_only_config_does_not_infer_sites_from_collector_document(tmp_path):
    config = source_only_binding(tmp_path)
    disabled = {**COLLECTOR_ONLY, 'enabled': False}
    brea = {**PROFILE, 'site_code': 'brea', 'enabled': False}
    result = monitor.build_state([brea], tmp_path/'absent-ledger', now=NOW, probe_config=config,
                                 collector_profiles=[disabled])
    assert set(result['sites']) == {'brea'}
    assert result['sites']['brea']['status'] == 'disabled'


def test_disabled_ingress_does_not_hide_an_approved_collector(tmp_path):
    config = source_only_binding(tmp_path, historical=True)
    disabled_ingress = {**PROFILE, 'site_code': 'remote-site', 'enabled': False}
    result = monitor.build_state([disabled_ingress], tmp_path/'absent-ledger', now=NOW,
                                 probe_config=config, collector_profiles=[COLLECTOR_ONLY])['sites']['remote-site']
    assert result['status'] == 'error'
    assert result['view_key'] == 'oxblue-main'
    assert result['source_hourly_coverage']['received_hours'] == 11
    assert result['received_hours'] == 0
    assert result['codes'] == ['OXBLUE_HISTORICAL_TEST', 'OXBLUE_VISION_PROFILE_NOT_CONFIGURED']


def test_live_collector_retains_source_coverage_when_vision_binding_is_missing(tmp_path):
    config = source_only_binding(tmp_path, registration_blocked=True)
    result = monitor.build_state([], tmp_path/'absent-ledger', now=NOW, probe_config=config,
                                 collector_profiles=[COLLECTOR_ONLY])['sites']['remote-site']
    assert result['status'] == 'error'
    assert result['source_connection']['code'] == 'OXBLUE_VISION_PROFILE_NOT_CONFIGURED'
    assert result['source_hourly_coverage']['received_hours'] == 24
    assert result['received_hours'] == 0
    assert result['codes'] == ['OXBLUE_VISION_PROFILE_NOT_CONFIGURED']


def test_collector_profiles_preserve_registered_ingress_coverage(tmp_path):
    config = collector_config(tmp_path, collector_document())
    rows = [receipt(NOW.replace(minute=5)-timedelta(hours=i)) for i in range(1, 25)]
    result = state(tmp_path, rows, probe_config=config, collector_profiles=[
        {**COLLECTOR_ONLY, 'site_code': 'las-vegas', 'enabled': False}, COLLECTOR_ONLY,
    ])
    assert result['status'] == 'ok'
    assert result['received_hours'] == result['source_hourly_coverage']['received_hours'] == 24
    assert result['codes'] == []


@pytest.mark.parametrize('change,expected', [('config', 'OXBLUE_SOURCE_CONFIG_INVALID'),
                                            ('state', 'OXBLUE_COLLECTOR_STATE_INVALID')])
def test_source_only_probe_binding_must_match_approved_camera(tmp_path, change, expected):
    config = source_only_binding(tmp_path)
    binding = config['sources']['remote-site']
    if change == 'config':
        binding['camera_id'] = 'b' * 32
    else:
        path = Path(binding['collector_state_path'])
        doc = json.loads(path.read_text())
        doc['sites']['remote-site']['camera_id'] = 'b' * 32
        path.write_text(json.dumps(doc))
    result = monitor.build_state([], tmp_path/'absent-ledger', now=NOW, probe_config=config,
                                 collector_profiles=[COLLECTOR_ONLY])['sites']['remote-site']
    assert result['source_connection']['code'] == expected
    assert 'source_hourly_coverage' not in result


@pytest.mark.parametrize('duplicate', [None, 'site_code', 'camera_id'])
def test_monitor_cli_loads_protected_collector_profiles(tmp_path, duplicate):
    ingress = tmp_path/'ingress.json'
    ingress.write_text(json.dumps({'schema_version': 1, 'profiles': []}))
    ingress.chmod(0o600)
    collector = tmp_path/'collector-config.json'
    profiles = [COLLECTOR_ONLY]
    if duplicate:
        other = {**COLLECTOR_ONLY, 'site_code': 'brea', 'camera_id': 'b' * 32, 'filename_prefix': 'Brea #1 - '}
        other[duplicate] = COLLECTOR_ONLY[duplicate]
        profiles.append(other)
    collector.write_text(json.dumps({'schema_version': 1, 'profiles': profiles}))
    collector.chmod(0o600)
    output = tmp_path/'health.json'
    result = monitor.main(['--ingress-config', str(ingress), '--collector-config', str(collector),
                           '--probe-config', str(tmp_path/'no-probe-config'), '--state', str(output)])
    if duplicate:
        assert result == 1
        assert not output.exists()
    else:
        assert result == 0
        site = json.loads(output.read_text())['sites']['remote-site']
        assert site['source_connection']['code'] == 'OXBLUE_SOURCE_NOT_CONFIGURED'
        assert 'OXBLUE_VISION_PROFILE_NOT_CONFIGURED' in site['codes']
