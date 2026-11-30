import hashlib
import io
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
        return {'id':file_id,'sha256':sha256}

    def post_json(self,path,payload):
        self.intakes.append((path,payload))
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
        ledger_path=tmp_path/'receipt.sqlite3',profiles=[_profile()],client=api,
        min_free_bytes=10**20)
    assert ingress.run_once()['disk_full']==1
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
