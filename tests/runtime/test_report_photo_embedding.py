"""PDF compression must leave registered sources and analysis pixels unchanged."""
import hashlib
from pathlib import Path
import random
import sys

from PIL import Image
from pypdf import PdfReader
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/reporting'))
from report_renderer import Renderer


def renderer(tmp_path, source, kind='photo', **values):
    payload = {'site_code': 'brea', 'site_name': 'Brea', 'week': 7,
               'period_start': '2025-02-17', 'period_end': '2025-02-23',
               'schedule_version': 'v001', 'tasks': [],
               'asset_manifest': {'image': {'kind': kind}}, **values}
    return Renderer(payload, tmp_path / 'out.pdf', lambda _: source)


def draw_one_image(tmp_path, source, kind='photo'):
    report = renderer(tmp_path, source, kind)
    report.image('image', (38, 90, 766, 400))
    report.c.save()
    return report.out, list(PdfReader(report.out).pages[0].images)[0]


@pytest.fixture
def large_png(tmp_path):
    image = Image.frombytes('RGB', (2200, 1800), random.Random(7).randbytes(2200 * 1800 * 3))
    path = tmp_path / 'original.png'
    image.save(path)
    return path


def test_large_png_photo_fits_upload_limit_without_modifying_source(tmp_path, large_png):
    original_sha = hashlib.sha256(large_png.read_bytes()).hexdigest()
    output, embedded = draw_one_image(tmp_path, large_png)
    assert output.stat().st_size < 10 * 1024 * 1024
    assert embedded.indirect_reference.get_object().get_data().startswith(b'\xff\xd8')
    assert hashlib.sha256(large_png.read_bytes()).hexdigest() == original_sha


def test_cover_uses_the_same_photo_compression(tmp_path, large_png):
    original_sha = hashlib.sha256(large_png.read_bytes()).hexdigest()
    report = renderer(tmp_path, large_png, cover_photo_file_id='image')
    report.build()
    assert report.out.stat().st_size < 10 * 1024 * 1024
    embedded = list(PdfReader(report.out).pages[0].images)[0]
    assert embedded.indirect_reference.get_object().get_data().startswith(b'\xff\xd8')
    assert hashlib.sha256(large_png.read_bytes()).hexdigest() == original_sha


def test_registered_jpeg_stream_is_embedded_byte_identically(tmp_path):
    source = tmp_path / 'original.jpg'
    Image.new('RGB', (120, 80), (41, 137, 219)).save(source, quality=95)
    original = source.read_bytes()
    _, embedded = draw_one_image(tmp_path, source)
    assert embedded.indirect_reference.get_object().get_data() == original
    assert source.read_bytes() == original


@pytest.mark.parametrize('mode', ['RGB', 'L', 'RGBA'])
def test_analysis_masks_and_overlays_remain_lossless(tmp_path, mode):
    source = tmp_path / 'analysis.png'
    original = Image.new(mode, (40, 20), {'RGB': (3, 128, 250), 'L': 99, 'RGBA': (3, 128, 250, 127)}[mode])
    original.putpixel((20, 10), {'RGB': (251, 9, 51), 'L': 202, 'RGBA': (251, 9, 51, 251)}[mode])
    original.save(source)
    original_bytes = source.read_bytes()
    _, embedded = draw_one_image(tmp_path, source, kind='vision_artifact')
    assert '/DCTDecode' not in str(embedded.indirect_reference.get_object().get('/Filter'))
    assert embedded.image.mode == original.mode
    assert embedded.image.tobytes() == original.tobytes()
    assert source.read_bytes() == original_bytes


@pytest.mark.parametrize('mode', ['RGBA', 'P'])
def test_transparent_photo_is_composited_on_white_before_jpeg(tmp_path, mode):
    source = tmp_path / 'transparent.png'
    if mode == 'RGBA':
        image = Image.new('RGBA', (120, 80), (255, 0, 0, 0))
        image.paste((0, 160, 0, 255), (60, 0, 120, 80))
    else:
        image = Image.new('P', (120, 80), 0)
        image.putpalette([255, 0, 0, 0, 160, 0] + [0, 0, 0] * 254)
        image.paste(1, (60, 0, 120, 80))
        image.info['transparency'] = 0
    image.save(source)
    original = source.read_bytes()
    _, embedded = draw_one_image(tmp_path, source)
    assert embedded.indirect_reference.get_object().get_data().startswith(b'\xff\xd8')
    assert all(abs(value - 255) <= 3 for value in embedded.image.getpixel((10, 40)))
    assert all(abs(value - wanted) <= 3 for value, wanted in zip(embedded.image.getpixel((110, 40)), (0, 160, 0)))
    assert source.read_bytes() == original
