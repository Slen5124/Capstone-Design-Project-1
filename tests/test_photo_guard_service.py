import base64
import io
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/backend'))
from photo_guard_service import app, _slots


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('ALO_PHOTO_GUARD_DEV_CHILD', '1')
    monkeypatch.setenv('ALO_PHOTO_GUARD_JOBS', str(tmp_path))
    with TestClient(app) as client:
        yield client
    assert list(tmp_path.iterdir()) == []


def test_raw_protocol_generates_clean_jpeg_and_rejects_paths_or_gif(client):
    output = io.BytesIO()
    Image.new('RGB', (12, 9), 'blue').save(output, format='PNG')
    result = client.post('/inspect?expected_format=PNG&normalize=1', content=output.getvalue())
    assert result.status_code == 200, result.text
    assert result.json()['format'] == 'PNG'
    with Image.open(io.BytesIO(base64.b64decode(result.json()['jpeg_base64']))) as image:
        assert image.size == (12, 9)
    assert client.post('/inspect', content=b'/etc/passwd').status_code == 422
    output = io.BytesIO()
    Image.new('RGB', (12, 9)).save(output, format='GIF')
    assert client.post('/inspect', content=output.getvalue()).status_code == 422


def test_saturated_guard_rejects_instead_of_queuing(client):
    assert _slots.acquire(blocking=False)
    assert _slots.acquire(blocking=False)
    try:
        assert client.post('/inspect', content=b'photo').status_code == 503
    finally:
        _slots.release()
        _slots.release()
