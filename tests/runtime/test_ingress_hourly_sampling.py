from datetime import datetime
import hashlib
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/vision'))

from project_photo_ingress import PhotoIngress  # noqa: E402
from surface_hourly_sampling import PhotoSample, select_latest_stable_by_hour  # noqa: E402


def test_selects_latest_stable_photo_for_each_closed_local_hour():
    zone = ZoneInfo('America/Los_Angeles')
    now = datetime(2025, 2, 20, 12, 15, tzinfo=zone)
    samples = [
        PhotoSample(Path('09-first.jpg'), datetime(2025, 2, 20, 9, 5, tzinfo=zone), now.timestamp() - 600),
        PhotoSample(Path('09-latest.jpg'), datetime(2025, 2, 20, 9, 55, tzinfo=zone), now.timestamp() - 600),
        PhotoSample(Path('10-latest.jpg'), datetime(2025, 2, 20, 10, 45, tzinfo=zone), now.timestamp() - 600),
        PhotoSample(Path('12-open.jpg'), datetime(2025, 2, 20, 12, 5, tzinfo=zone), now.timestamp() - 600),
        PhotoSample(Path('08-unstable.jpg'), datetime(2025, 2, 20, 8, 45, tzinfo=zone), now.timestamp() - 10),
    ]

    selected = select_latest_stable_by_hour(samples, now=now, stable_seconds=300)

    assert [sample.path.name for sample in selected] == ['09-latest.jpg', '10-latest.jpg']


def test_does_not_treat_a_future_or_open_slot_as_a_completed_hour():
    zone = ZoneInfo('America/Los_Angeles')
    now = datetime(2025, 2, 20, 10, 0, tzinfo=zone)
    samples = [PhotoSample(Path('10-boundary.jpg'), datetime(2025, 2, 20, 10, 0, tzinfo=zone), now.timestamp() - 3600)]

    assert select_latest_stable_by_hour(samples, now=now, stable_seconds=0) == []


def test_photo_ingress_can_apply_hourly_sampling_without_deleting_non_selected_sources(tmp_path):
    zone = ZoneInfo('Etc/UTC')
    inbox = tmp_path / 'inbox' / 'example-site' / 'front-wall'
    inbox.mkdir(parents=True)
    first = inbox / '20250219T091500+0000_first.jpg'
    latest = inbox / '20250219T095500+0000_latest.jpg'
    first.write_bytes(b'first')
    latest.write_bytes(b'latest')
    stable_mtime = datetime(2025, 2, 19, 12, 0, tzinfo=zone).timestamp()
    first.touch(); latest.touch()
    import os
    os.utime(first, (stable_mtime, stable_mtime))
    os.utime(latest, (stable_mtime, stable_mtime))

    profile = {
        'site_code': 'example-site',
        'location_id': '00000000-0000-4000-8000-000000000001',
        'schedule_id': '00000000-0000-4000-8000-000000000002',
        'view_key': 'front-wall', 'view_confirmed': True, 'mapping_version': 'mapping-v1',
        'timezone': 'Etc/UTC',
        'capture_pattern': r'(?P<captured_at>\d{8}T\d{6}[+-]\d{4})',
        'capture_format': '%Y%m%dT%H%M%S%z', 'time_source_confirmed': True,
        'enabled': True, 'hourly_sampling': True,
    }

    class API:
        def __init__(self):
            self.uploads = []

        def get_json(self, _path):
            return {'site_code': 'example-site', 'location_id': profile['location_id'],
                    'schedule_id': profile['schedule_id'], 'view_key': 'front-wall',
                    'mapping_version': 'mapping-v1', 'mapping_status': 'approved',
                    'model_type': 'upernet'}

        def upload_photo(self, site, file_id, filename, data, sha256):
            self.uploads.append((site, file_id, filename, data, sha256))
            return {'id': file_id, 'kind': 'photo', 'size_bytes': len(data), 'status': 'ready',
                    'visibility': 'site', 'filename': filename,
                    'download_url': f'/api/v1/sites/{site}/files/{file_id}'}

        def post_json(self, _path, payload):
            return 201, {'candidate_id': payload['id'], 'daily_record_id': 'daily-test'}

    api = API()
    ingress = PhotoIngress(
        inbox_root=tmp_path / 'inbox', spool_root=tmp_path / 'spool',
        ledger_path=tmp_path / 'receipt.sqlite3', profiles=[profile], client=api,
        clock=lambda: datetime(2025, 2, 19, 12, 15, tzinfo=zone), min_free_bytes=0,
    )

    result = ingress.run_once()

    assert result['enqueued'] == 1
    assert api.uploads[0][3] == b'latest'
    assert first.is_file() and latest.is_file()
