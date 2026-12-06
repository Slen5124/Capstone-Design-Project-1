"""Exercise decoder boundaries in a child, plus unchanged API evidence bytes."""
import hashlib
import importlib
import io
import os
from pathlib import Path
import struct
import sys
import time
import zlib

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/backend'))


@pytest.fixture
def guard(monkeypatch):
    monkeypatch.setenv('ALO_PHOTO_GUARD_DEV_CHILD', '1')
    monkeypatch.delenv('ALO_PHOTO_GUARD_REQUIRED', raising=False)
    monkeypatch.delenv('ALO_PHOTO_GUARD_SOCKET', raising=False)
    return importlib.import_module('photo_guard')


def picture(tmp_path, fmt='JPEG', size=(37, 23), **options):
    path = tmp_path / 'input.bin'
    image = Image.new('RGB', size, 'red')
    image.save(path, format=fmt, **options)
    return path


@pytest.mark.parametrize('fmt', ['JPEG', 'PNG', 'WEBP'])
def test_complete_allowed_images_preserve_original_and_strip_normalized_metadata(guard, tmp_path, fmt):
    path = picture(tmp_path, fmt)
    raw = path.read_bytes()
    result = guard.process_photo(path, expected_format=fmt, normalize=True)
    assert (result['format'], result['width'], result['height']) == (fmt, 37, 23)
    assert result['sha256'] == hashlib.sha256(raw).hexdigest()
    assert path.read_bytes() == raw
    with Image.open(io.BytesIO(result['jpeg_bytes'])) as normalized:
        assert normalized.format == 'JPEG'
        assert normalized.size == (37, 23)
        assert normalized.getexif() == {}
    with Image.open(io.BytesIO(guard.preview_photo(path))) as preview:
        assert preview.format == 'JPEG'


@pytest.mark.parametrize('kind', ['gif', 'spoof', 'truncated', 'animated'])
def test_rejects_disallowed_spoofed_damaged_and_multiframe(guard, tmp_path, kind):
    path = picture(tmp_path)
    expected = 'JPEG'
    if kind == 'gif':
        Image.new('RGB', (10, 10)).save(path, format='GIF')
        expected = None
    elif kind == 'spoof':
        picture(tmp_path, 'PNG')
    elif kind == 'truncated':
        path.write_bytes(path.read_bytes()[:-30])
    else:
        frames = [Image.new('RGB', (10, 10), color) for color in ['red', 'green']]
        frames[0].save(path, format='PNG', save_all=True, append_images=frames[1:])
        expected = 'PNG'
    with pytest.raises(guard.PhotoRejected):
        guard.process_photo(path, expected_format=expected)


def test_rejects_dimensions_before_allocating_pixels_and_oversize_input(guard, tmp_path):
    path = picture(tmp_path, 'PNG')
    raw = bytearray(path.read_bytes())
    raw[16:24] = struct.pack('>II', 5001, 5000)
    raw[29:33] = struct.pack('>I', zlib.crc32(raw[12:29]))
    path.write_bytes(raw)
    with pytest.raises(guard.PhotoRejected):
        guard.process_photo(path)
    with path.open('wb') as stream:
        stream.truncate(20 * 1024**2 + 1)
    with pytest.raises(guard.PhotoRejected):
        guard.process_photo(path)


def test_production_never_falls_back_when_guard_is_down(guard, tmp_path, monkeypatch):
    path = picture(tmp_path)
    monkeypatch.setenv('ALO_PHOTO_GUARD_REQUIRED', '1')
    monkeypatch.setenv('ALO_PHOTO_GUARD_SOCKET', str(tmp_path / 'absent.sock'))
    with pytest.raises(guard.GuardUnavailable):
        guard.process_photo(path)


def test_child_deadline_fails_closed(guard, tmp_path, monkeypatch):
    path = picture(tmp_path)
    monkeypatch.setattr(guard, 'CHILD_TIMEOUT_SECONDS', 0.001)
    start = time.monotonic()
    with pytest.raises(guard.GuardUnavailable):
        guard.process_photo(path)
    assert time.monotonic() - start < 3


def test_no_default_development_fallback(guard, tmp_path, monkeypatch):
    monkeypatch.delenv('ALO_PHOTO_GUARD_DEV_CHILD')
    with pytest.raises(guard.GuardUnavailable):
        guard.process_photo(picture(tmp_path))

def test_child_cannot_return_output_linked_outside_its_job(guard, tmp_path, monkeypatch):
    import json
    import subprocess
    path = picture(tmp_path)
    outside = tmp_path / 'external-result.json'
    outside.write_text(json.dumps({'format': 'JPEG', 'width': 37, 'height': 23,
        'elapsed_ms': 1, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}))
    def compromised_worker(command, **kwargs):
        os.link(outside, command[4])
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(guard.subprocess, 'run', compromised_worker)
    with pytest.raises(guard.GuardUnavailable):
        guard.process_photo(path)

def test_quality_math_runs_in_child_and_keeps_selection_thresholds(guard, monkeypatch):
    image = Image.new('L', (4, 4))
    image.putdata([64 if (x+y)%2 else 192 for y in range(4) for x in range(4)])
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    def parent_decoder_forbidden(*args, **kwargs):
        raise AssertionError('Parent process decoded source pixels')
    monkeypatch.setattr(Image, 'open', parent_decoder_forbidden)
    result = guard.process_photo_bytes(stream.getvalue(), expected_format='PNG', quality=True)
    quality = result['quality']
    assert quality['mean_input_luma'] == 128
    assert quality['sharpness_score'] == 262144
    assert quality['extreme_luma_fraction'] == 0
    assert quality['sharpness_threshold'] == 100
    assert quality['mean_luma_threshold'] == [40.0, 220.0]
    assert quality['reasons'] == []
