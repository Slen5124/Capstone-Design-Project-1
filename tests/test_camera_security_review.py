"""Independent synthetic checks of camera trust boundaries and recovery."""
import hashlib
import io
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from test_camera_intake import camera, send
from protected_file_fixtures import protected_files


def test_bad_format_stale_time_and_cross_device_receipts(camera, monkeypatch):
    import camera_intake
    client, photo, clean, calls, config, device, now, root = camera
    assert send(client, photo, captured='not-a-date').status_code == 422
    assert send(client, photo, captured='2026-12-01T12:00:00Z').status_code == 422
    headers = {'Authorization': 'Bearer camera-only-test-key',
        'X-Request-ID': str(uuid4()), 'X-Captured-At': now.isoformat(),
        'X-Content-SHA256': hashlib.sha256(photo).hexdigest(), 'Content-Type': 'image/gif'}
    assert client.post('/v1/cameras/' + device['id'] + '/photos', headers=headers, content=photo).status_code == 415
    assert not calls
    receipt = send(client, photo).json()
    other = {**device, 'id': 'other-device',
        'token_sha256': hashlib.sha256(b'other-device-only-key').hexdigest()}
    config.write_text(json.dumps({'schema_version': 1, 'devices': [device, other]}))
    assert client.get('/v1/cameras/other-device/receipts/' + receipt['id'],
        headers={'Authorization': 'Bearer other-device-only-key'}).status_code == 404
    assert send(client, photo, camera='other-device').status_code == 401

    monkeypatch.setenv('ALO_PHOTO_GUARD_DEV_CHILD', '1')
    monkeypatch.delenv('ALO_PHOTO_GUARD_REQUIRED', raising=False)
    monkeypatch.delenv('ALO_PHOTO_GUARD_SOCKET', raising=False)
    actual = TestClient(camera_intake.create_app(config_path=config,
        storage_root=root.parent / 'actual-decoder', clock=lambda: now))
    image = io.BytesIO()
    Image.new('RGB', (8, 8)).save(image, format='PNG')
    assert send(actual, image.getvalue()).status_code == 422
    assert not list((root.parent / 'actual-decoder' / 'accepted').rglob('*.jpg'))


def test_storage_quota_counts_uncommitted_orphans(camera, monkeypatch):
    import camera_intake
    client, photo, clean, calls, config, device, now, root = camera
    camera_intake.write_new(root / 'quarantine' / device['id'] / (str(uuid4()) + '.bin'), b'x' * 11)
    monkeypatch.setattr(camera_intake, 'MAX_STORAGE', 2 * camera_intake.MAX_BYTES + 10)
    assert send(client, photo).status_code == 507
    assert not calls
    assert not list((root / 'staging').iterdir())


def test_identical_retained_retry_survives_acceptance_quota(camera, monkeypatch):
    import camera_intake
    client, photo, clean, calls, config, device, now, root = camera
    rid = uuid4()
    original = send(client, photo, id=rid)
    assert original.status_code == 201
    monkeypatch.setattr(camera_intake, 'MAX_STORAGE', 0)
    replay = send(client, photo, id=rid)
    assert replay.status_code == 200 and replay.json() == original.json()
    assert len(calls) == 1


def test_failed_delivery_keeps_receipt_and_retries_without_decoding(camera, tmp_path):
    import camera_intake
    client, photo, clean, calls, config, device, now, root = camera
    device['vision_delivery'] = {'enabled': True, 'filename_prefix': 'fixed_'}
    config.write_text(json.dumps({'schema_version': 1, 'devices': [device]}))
    inbox = tmp_path / 'inbox'
    inbox.write_bytes(b'blocked destination')
    def inspect(path, **kwargs):
        calls.append(path.read_bytes())
        return dict(format='JPEG', width=320, height=180, elapsed_ms=12.5,
            sha256=hashlib.sha256(photo).hexdigest(), jpeg_bytes=clean)
    client = TestClient(camera_intake.create_app(config_path=config, storage_root=root,
        inspector=inspect, clock=lambda: now, vision_inbox=inbox))
    rid = uuid4()
    failed = send(client, photo, id=rid)
    assert failed.status_code == 503
    receipt_url = '/v1/cameras/' + device['id'] + '/receipts/' + str(rid)
    headers = {'Authorization': 'Bearer camera-only-test-key'}
    pending = client.get(receipt_url, headers=headers)
    assert pending.status_code == 200 and pending.json()['vision_queued'] is False
    assert len(calls) == 1
    assert (root / 'quarantine' / device['id'] / (str(rid) + '.bin')).read_bytes() == photo
    inbox.unlink()
    inbox.mkdir()
    retried = send(client, photo, id=rid)
    assert retried.status_code == 200 and retried.json()['vision_queued'] is True
    assert len(calls) == 1
    assert [path.read_bytes() for path in inbox.rglob('*.jpg')] == [clean]
    assert send(client, photo, id=rid).json() == retried.json()
    assert len(list(inbox.rglob('*.jpg'))) == 1


def test_fsync_failure_removes_new_partial_write(tmp_path, monkeypatch):
    import camera_intake
    path = tmp_path / 'partial.bin'
    def fail_fsync(fd):
        raise OSError('synthetic disk write failure')
    monkeypatch.setattr(camera_intake.os, 'fsync', fail_fsync)
    with pytest.raises(OSError):
        camera_intake.write_new(path, b'synthetic')
    assert not path.exists()
