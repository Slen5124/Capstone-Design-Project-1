import os
import sys
from datetime import datetime, timedelta, timezone
import hashlib

import pytest

ROOT = __import__('pathlib').Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/vision'))

import project_photo_ingress as ingress_module  # noqa: E402
from project_photo_ingress import route_flat_inbox  # noqa: E402


NOW = datetime(2025, 2, 20, 12, tzinfo=timezone.utc)


def _profile(site, prefix, view='front-wall'):
    return {
        'site_code': site, 'location_id': f'00000000-0000-4000-8000-{site == "brea" and "000000000001" or "000000000002"}',
        'schedule_id': '00000000-0000-4000-8000-000000000010', 'view_key': view,
        'view_confirmed': True, 'mapping_version': 'mapping-v1', 'timezone': 'Etc/UTC',
        'capture_pattern': rf'{prefix}-(?P<captured_at>\d{{8}}T\d{{6}}[+-]\d{{4}})-',
        'capture_format': '%Y%m%dT%H%M%S%z', 'time_source_confirmed': True,
        'enabled': True, 'stable_seconds': 300,
    }


def _old(path, seconds=301):
    stamp = (NOW - timedelta(seconds=seconds)).timestamp()
    os.utime(path, (stamp, stamp))


def test_mixed_flat_photos_route_once_by_exact_profile_and_preserve_unknown(tmp_path):
    root = tmp_path / 'inbox'
    root.mkdir()
    brea = root / 'brea-20250220T110000+0000-camera.jpg'
    vegas = root / 'lv-20250220T110000+0000-camera.png'
    unknown = root / 'camera-20250220T110000+0000.jpg'
    brea.write_bytes(b'brea-bytes'); vegas.write_bytes(b'lv-bytes'); unknown.write_bytes(b'unknown')
    for path in (brea, vegas, unknown):
        _old(path)

    result = route_flat_inbox(root, [_profile('brea', 'brea'), _profile('lv', 'lv')], now=NOW)

    assert result['routed'] == 2
    assert (root / 'brea/front-wall' / brea.name).read_bytes() == b'brea-bytes'
    assert (root / 'lv/front-wall' / vegas.name).read_bytes() == b'lv-bytes'
    assert unknown.read_bytes() == b'unknown'


def test_flat_photo_waits_until_profile_stable_seconds(tmp_path):
    root = tmp_path / 'inbox'; root.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'; source.write_bytes(b'photo')
    _old(source, seconds=299)
    profile = _profile('brea', 'brea')

    assert route_flat_inbox(root, [profile], now=NOW)['routed'] == 0
    assert source.is_file()
    _old(source, seconds=300)
    assert route_flat_inbox(root, [profile], now=NOW)['routed'] == 1


def test_destination_collision_leaves_flat_source_untouched(tmp_path):
    root = tmp_path / 'inbox'; root.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'; source.write_bytes(b'new')
    _old(source)
    destination = root / 'brea/front-wall' / source.name
    destination.parent.mkdir(parents=True); destination.write_bytes(b'existing')

    result = route_flat_inbox(root, [_profile('brea', 'brea')], now=NOW)

    assert result['conflicts'] == 1
    assert source.read_bytes() == b'new'
    assert destination.read_bytes() == b'existing'


def test_producer_replacement_after_link_keeps_new_flat_source(tmp_path, monkeypatch):
    root = tmp_path / 'inbox'; root.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'
    source.write_bytes(b'old-photo'); _old(source)
    real_link = ingress_module.os.link

    def link_with_producer_replacement(src, dst, *args, **kwargs):
        result = real_link(src, dst, *args, **kwargs)
        if __import__('pathlib').Path(src).name.startswith('.route-claim-'):
            source.write_bytes(b'new-photo')
        return result

    monkeypatch.setattr(ingress_module.os, 'link', link_with_producer_replacement)

    result = route_flat_inbox(root, [_profile('brea', 'brea')], now=NOW)

    destination = root / 'brea/front-wall' / source.name
    assert result['routed'] == 1
    assert destination.read_bytes() == b'old-photo'
    assert source.read_bytes() == b'new-photo'
    assert not list(root.glob('.route-claim-*'))


def test_restart_claim_restores_and_routes_original_photo(tmp_path):
    root = tmp_path / 'inbox'; root.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'
    payload = b'restarted-photo'
    claim = root / f'.route-claim-restart--{source.name}'
    claim.write_bytes(payload); _old(claim)

    result = route_flat_inbox(root, [_profile('brea', 'brea')], now=NOW)

    destination = root / 'brea/front-wall' / source.name
    assert result['routed'] == 1
    assert hashlib.sha256(destination.read_bytes()).digest() == hashlib.sha256(payload).digest()
    assert not source.exists()
    assert not claim.exists()


def test_restart_claim_collision_preserves_claim_and_new_source(tmp_path):
    root = tmp_path / 'inbox'; root.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'
    claim = root / f'.route-claim-restart--{source.name}'
    source.write_bytes(b'new-photo'); claim.write_bytes(b'old-photo')
    _old(source); _old(claim)

    result = route_flat_inbox(root, [_profile('brea', 'brea')], now=NOW)

    assert result['routed'] == 0
    assert source.read_bytes() == b'new-photo'
    assert claim.read_bytes() == b'old-photo'


def test_symlink_site_folder_refuses_flat_route(tmp_path):
    root = tmp_path / 'inbox'; root.mkdir()
    outside = tmp_path / 'outside'; outside.mkdir()
    source = root / 'brea-20250220T110000+0000-camera.jpg'; source.write_bytes(b'photo')
    _old(source)
    try:
        (root / 'brea').symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlink creation is unavailable')

    result = route_flat_inbox(root, [_profile('brea', 'brea')], now=NOW)

    assert result['routed'] == 0
    assert result['skipped'] == 1
    assert source.is_file()
    assert not (outside / 'front-wall' / source.name).exists()
