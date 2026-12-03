import hashlib
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/vision'))

from project_photo_ingress import PhotoIngress, ProfileBlocked, parse_captured_at  # noqa: E402
from project_daily_worker import APIError  # noqa: E402


def _profile(**overrides):
    return {
        'site_code':'example-site',
        'location_id':'00000000-0000-4000-8000-000000000001',
        'schedule_id':'00000000-0000-4000-8000-000000000002',
        'view_key':'front-wall',
        'view_confirmed':True,
        'mapping_version':'mapping-v1',
        'timezone':'Etc/UTC',
        'capture_pattern':r'(?P<captured_at>\d{8}T\d{6}[+-]\d{4})',
        'capture_format':'%Y%m%dT%H%M%S%z',
        'time_source_confirmed':True,
        'enabled':True,
        **overrides,
    }


def _jpeg(color='white'):
    stream=io.BytesIO()
    Image.new('RGB',(16,16),color).save(stream,format='JPEG')
    return stream.getvalue()


class FakeAPI:
    def __init__(self):
        self.uploads=[]
        self.intakes=[]
        self.preflights=[]
        self.preflight_failures=[]
        self.upload_failures=[]
        self.post_failures=[]

    def get_json(self,path):
        self.preflights.append(path)
        if self.preflight_failures:
            raise self.preflight_failures.pop(0)
        return {
            'site_code':'example-site','location_id':'00000000-0000-4000-8000-000000000001',
            'schedule_id':'00000000-0000-4000-8000-000000000002',
            'view_key':'front-wall','mapping_version':'mapping-v1',
            'mapping_status':'approved','model_type':'upernet',
        }

    def upload_photo(self,site_code,file_id,filename,data,sha256):
        self.uploads.append((site_code,file_id,filename,data,sha256))
        if self.upload_failures:
            raise self.upload_failures.pop(0)
        assert hashlib.sha256(data).hexdigest()==sha256
        return {
            'id':file_id,'kind':'photo','size_bytes':len(data),'status':'ready',
            'visibility':'site','filename':filename,
            'download_url':f'/api/v1/sites/{site_code}/files/{file_id}',
        }

    def post_json(self,path,payload):
        self.intakes.append((path,payload))
        if self.post_failures:
            raise self.post_failures.pop(0)
        return 201,{'candidate_id':payload['id'],'daily_record_id':'daily-test','status':'pending'}


def test_photo_ingress_uploads_private_snapshot_with_canonical_name_and_idempotent_ids(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        clock=lambda:datetime(2025,2,20,12,tzinfo=timezone.utc))

    first=ingress.run_once()
    second=ingress.run_once()
    assert first['enqueued']==1
    assert second['enqueued']==0
    assert len(api.preflights)==1
    assert len(api.uploads)==1
    assert len(api.intakes)==1
    site_code,file_id,filename,uploaded,sha=api.uploads[0]
    assert site_code=='example-site'
    assert filename==f'{sha}.jpg'
    assert uploaded==source.read_bytes()
    assert api.intakes[0][1]['photo_file_id']==file_id
    assert api.intakes[0][1]['captured_at']=='2025-02-19T20:15:00+00:00'
    assert source.is_file()


def test_photo_ingress_accepts_actual_public_file_upload_receipt(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        clock=lambda:datetime(2025,2,20,12,tzinfo=timezone.utc),min_free_bytes=0)

    result=ingress.run_once()

    assert result['enqueued']==1
    assert api.intakes and api.intakes[0][1]['photo_file_id']==api.uploads[0][1]


def test_photo_ingress_skips_part_files_and_rejects_unconfirmed_time_source(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    (inbox/'20250219T201500+0000_camera.jpg.part').write_bytes(_jpeg())
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api)
    assert ingress.run_once()['enqueued']==0
    assert api.uploads==[]
    with pytest.raises(ProfileBlocked,match='time_source_unconfirmed'):
        PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
            ledger_path=tmp_path/'other.sqlite3',profiles=[_profile(time_source_confirmed=False)],client=api)
    with pytest.raises(ProfileBlocked,match='camera_view_unconfirmed'):
        PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
            ledger_path=tmp_path/'third.sqlite3',profiles=[_profile(view_confirmed=False)],client=api)


def test_special_character_filename_is_stored_raw_but_uploaded_as_safe_sha_name(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_카메라 (현장) #1.JPG'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        min_free_bytes=0)

    assert ingress.run_once()['enqueued']==1
    assert len(api.uploads)==1
    assert api.uploads[0][2]==f'{api.uploads[0][4]}.jpg'
    assert source.is_file()


def test_capture_time_rejects_dst_gap_and_ambiguous_local_time():
    profile=_profile(timezone='America/New_York',capture_pattern=r'(?P<captured_at>\d{8}T\d{6})',capture_format='%Y%m%dT%H%M%S')
    with pytest.raises(ValueError,match='nonexistent_local_time'):
        parse_captured_at('20250309T023000-camera.jpg',profile)
    with pytest.raises(ValueError,match='ambiguous_local_time'):
        parse_captured_at('20251102T013000-camera.jpg',profile)


def test_transient_upload_retries_after_backoff_with_same_ids(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    (inbox/'20250219T201500+0000_camera.jpg').write_bytes(_jpeg())
    api=FakeAPI()
    api.upload_failures=[APIError(503)]
    now=[datetime(2025,2,20,12,tzinfo=timezone.utc)]
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        clock=lambda:now[0],min_free_bytes=0)
    assert ingress.run_once()['retry_wait']==1
    assert ingress.run_once()['retry_wait']==1
    assert len(api.uploads)==1
    now[0]=datetime(2025,2,20,12,0,31,tzinfo=timezone.utc)
    assert ingress.run_once()['enqueued']==1
    assert len(api.uploads)==2
    assert api.uploads[0][1]==api.uploads[1][1]
    assert api.intakes[0][1]['id']


def test_auth_failure_blocks_rest_of_site_and_preserves_source_files(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    first=inbox/'20250219T201500+0000_camera.jpg'
    second=inbox/'20250219T211500+0000_camera.jpg'
    first.write_bytes(_jpeg('white'))
    second.write_bytes(_jpeg('navy'))
    api=FakeAPI()
    api.upload_failures=[APIError(403)]
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,min_free_bytes=0)
    result=ingress.run_once()
    assert result['blocked']==1
    assert result['skipped']==1
    assert len(api.uploads)==1
    assert first.is_file() and second.is_file()


def test_spool_space_guard_stops_without_upload_or_source_deletion(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile(stable_seconds=0)],client=api,
        min_free_bytes=10**20)
    result=ingress.run_once()
    assert result['disk_full']==1
    assert result['archive_failures']==1
    assert api.uploads==[]
    assert source.is_file()


def test_unapproved_mapping_preflight_stops_before_photo_upload(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    api.preflight_failures=[APIError(409)]
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,min_free_bytes=0)
    result=ingress.run_once()
    assert result['blocked']==1
    assert api.preflights
    assert api.uploads==[]
    assert source.is_file()


def test_source_replacement_with_same_metadata_is_blocked_without_duplicate_upload(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    original=b'A'*128
    replacement=b'B'*128
    source.write_bytes(original)
    original_stat=source.stat()
    api=FakeAPI()
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        min_free_bytes=0)

    assert ingress.run_once()['enqueued']==1
    source.write_bytes(replacement)
    source.touch()
    os.utime(source,ns=(original_stat.st_atime_ns,original_stat.st_mtime_ns))

    result=ingress.run_once()

    assert result['blocked']==1
    assert result['skipped']==0
    assert len(api.uploads)==1
    assert source.read_bytes()==replacement


def test_post_response_loss_restarts_from_uploaded_receipt_with_same_request_id(tmp_path):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    (inbox/'20250219T201500+0000_camera.jpg').write_bytes(_jpeg())
    api=FakeAPI()
    api.post_failures=[ConnectionError('response lost after server accepted request')]
    now=[datetime(2025,2,20,12,tzinfo=timezone.utc)]
    kwargs=dict(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        clock=lambda:now[0],min_free_bytes=0)
    first=PhotoIngress(**kwargs)
    assert first.run_once()['retry_wait']==1

    now[0]=datetime(2025,2,20,12,0,31,tzinfo=timezone.utc)
    restarted=PhotoIngress(**kwargs)
    assert restarted.run_once()['enqueued']==1

    assert len(api.uploads)==1
    assert len(api.intakes)==2
    assert api.intakes[0][1]['id']==api.intakes[1][1]['id']
    assert api.intakes[0][1]['photo_file_id']==api.intakes[1][1]['photo_file_id']


@pytest.mark.parametrize('status,expected_outcome,expected_state,expected_error_code',[
    (401,'blocked','blocked','http_401'),
    (409,'blocked','blocked','http_409_conflict'),
    (413,'rejected','rejected','http_413'),
    (422,'rejected','rejected','http_422'),
    (429,'retry_wait','retry_wait','http_429'),
    (500,'retry_wait','retry_wait','http_500'),
    (400,'blocked','blocked','http_400'),
])
def test_upload_http_error_classification_preserves_source_and_receipt(tmp_path,
        status,expected_outcome,expected_state,expected_error_code):
    inbox=tmp_path/'inbox'/'example-site'/'front-wall'
    inbox.mkdir(parents=True)
    source=inbox/'20250219T201500+0000_camera.jpg'
    source.write_bytes(_jpeg())
    api=FakeAPI()
    api.upload_failures=[APIError(status)]
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        min_free_bytes=0)

    result=ingress.run_once()

    assert result[expected_outcome]==1
    assert source.is_file()
    with sqlite3.connect(tmp_path/'receipt.sqlite3') as connection:
        state,error_code=connection.execute(
            'SELECT status,error_code FROM receipts').fetchone()
    assert state==expected_state
    assert error_code==expected_error_code


def test_daily_archive_survives_preflight_failure_and_keeps_latest(tmp_path):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    older=folder/'20250219T201500+0000_camera.jpg'; newer=folder/'20250219T211500+0000_camera.jpg'
    older.write_bytes(_jpeg('white')); newer.write_bytes(_jpeg('navy'))
    api=FakeAPI(); api.preflight_failures=[APIError(409)]
    profile=_profile(stable_seconds=0)
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=api,min_free_bytes=0)
    assert ingress.run_once()['blocked']==1
    archive=tmp_path/'spool'/'daily-archive'/'example-site'/'front-wall'/'2025-02-19'
    metadata=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
    assert metadata['captured_at']=='2025-02-19T21:15:00+00:00'
    assert metadata['site_code']=='example-site' and metadata['view_key']=='front-wall'
    assert metadata['sha256']==hashlib.sha256(newer.read_bytes()).hexdigest()
    assert metadata['size_bytes']==len(newer.read_bytes())
    assert (archive/metadata['filename']).read_bytes()==newer.read_bytes()
    assert len([p for p in archive.iterdir() if p.suffix=='.jpg'])==1
    assert older.exists() and newer.exists()
    ingress.archive_photo(profile,older)
    assert json.loads((archive/'manifest.json').read_text(encoding='utf-8'))==metadata


def test_daily_archive_respects_local_date_and_disk_space(tmp_path):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    a=folder/'20250220T001500-0800_camera.jpg'; a.write_bytes(_jpeg())
    profile=_profile(timezone='America/Los_Angeles',stable_seconds=0)
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=FakeAPI(),min_free_bytes=10**20)
    with pytest.raises(OSError): ingress.archive_photo(profile,a)
    assert a.is_file()
    ingress.min_free_bytes=0
    metadata=ingress.archive_photo(profile,a)
    assert metadata['observation_date']=='2025-02-20'
    assert (tmp_path/'spool'/'daily-archive'/'example-site'/'front-wall'/'2025-02-20'/metadata['filename']).is_file()


def test_daily_archive_detects_corrupted_retained_photo_and_never_falls_back(tmp_path):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    source=folder/'20250219T201500+0000_camera.jpg'; source.write_bytes(_jpeg())
    profile=_profile(stable_seconds=0)
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=FakeAPI(),min_free_bytes=0)
    metadata=ingress.archive_photo(profile,source)
    target=tmp_path/'spool'/'daily-archive'/'example-site'/'front-wall'/'2025-02-19'/metadata['filename']
    target.write_bytes(b'corrupt')
    with pytest.raises(OSError): ingress.archive_photo(profile,source)
    assert source.read_bytes()==_jpeg()


def test_daily_archive_recovers_interrupted_manifest_update(tmp_path,monkeypatch):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    older=folder/'20250219T201500+0000_camera.jpg'; older.write_bytes(_jpeg('white'))
    newer=folder/'20250219T211500+0000_camera.jpg'; newer.write_bytes(_jpeg('navy'))
    profile=_profile(stable_seconds=0)
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=FakeAPI(),min_free_bytes=0)
    first=ingress.archive_photo(profile,older)
    real_replace=os.replace
    def broken_replace(src,dst):
        if Path(dst).name=='manifest.json': raise OSError('interrupted')
        return real_replace(src,dst)
    with monkeypatch.context() as patch:
        patch.setattr(os,'replace',broken_replace)
        with pytest.raises(OSError): ingress.archive_photo(profile,newer)
    folder=tmp_path/'spool'/'daily-archive'/'example-site'/'front-wall'/'2025-02-19'
    assert json.loads((folder/'manifest.json').read_text(encoding='utf-8'))==first
    ingress.archive_photo(profile,older)
    assert len(list(folder.glob('*.jpg')))==1
    final=ingress.archive_photo(profile,newer)
    assert (folder/final['filename']).read_bytes()==newer.read_bytes()
    assert len(list(folder.glob('*.jpg')))==1


def test_daily_archive_refuses_source_or_archive_symlink(tmp_path):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    outside=tmp_path/'outside.jpg'; outside.write_bytes(_jpeg())
    source=folder/'20250219T201500+0000_camera.jpg'
    try:
        source.symlink_to(outside)
    except OSError:
        pytest.skip('symlink creation unavailable')
    profile=_profile(stable_seconds=0)
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=FakeAPI(),min_free_bytes=0)
    with pytest.raises(ValueError): ingress.archive_photo(profile,source)
    source.unlink(); source.write_bytes(_jpeg('navy'))
    (tmp_path/'spool'/'daily-archive').symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError): ingress.archive_photo(profile,source)
    assert source.is_file() and outside.read_bytes()==_jpeg()


def test_archive_scans_only_latest_stable_source_per_local_day(tmp_path,monkeypatch):
    folder=tmp_path/'inbox'/'example-site'/'front-wall'; folder.mkdir(parents=True)
    for name in ('20250219T101500+0000_camera.jpg','20250219T211500+0000_camera.jpg',
                 '20250220T101500+0000_camera.jpg','20250220T111500+0000_camera.jpg'):
        (folder/name).write_bytes(_jpeg())
    unstable=folder/'20250219T221500+0000_camera.jpg'; unstable.write_bytes(_jpeg())
    future_mtime=datetime.now(timezone.utc).timestamp()+60
    os.utime(unstable,(future_mtime,future_mtime))
    profile=_profile(stable_seconds=0)
    api=FakeAPI(); api.preflight_failures=[APIError(409)]
    ingress=PhotoIngress(inbox_root=tmp_path/'inbox',spool_root=tmp_path/'spool',
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[profile],client=api,min_free_bytes=0)
    calls=[]; original=ingress.archive_photo
    def record(profile,source):
        calls.append(source.name)
        return original(profile,source)
    monkeypatch.setattr(ingress,'archive_photo',record)
    ingress.run_once()
    assert calls==['20250219T211500+0000_camera.jpg','20250220T111500+0000_camera.jpg']
    for day in ('2025-02-19','2025-02-20'):
        assert (tmp_path/'spool'/'daily-archive'/'example-site'/'front-wall'/day/'manifest.json').is_file()
