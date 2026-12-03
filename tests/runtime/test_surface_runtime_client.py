import hashlib
import json
import os
from urllib.error import HTTPError
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/vision'))

from surface_runtime_client import (  # noqa: E402
    RuntimeArtifactError,
    RuntimeBusyError,
    RuntimeInference,
    SurfaceRuntimeClient,
    read_runtime_api_key,
)


class Response:
    status = 200
    headers = {'Content-Length': '999'}

    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self.data


class RecordingOpener:
    def __init__(self, response):
        self.response = response
        self.request = None

    def open(self, request, timeout):
        self.request = request
        assert timeout == 120
        return self.response


def _result(photo):
    return {
        'schema_version': 'aloha-vision-service/1.0',
        'inference_id': 'abc123',
        'source': {
            'sha256': hashlib.sha256(photo).hexdigest(),
            'reference_id': 'candidate-1',
        },
        'model': {'checkpoint_sha256': 'c' * 64},
        'surfaces': {},
        'quality': {'review_required': False, 'flags': []},
        'artifacts': {},
    }


def test_infer_keeps_exact_response_bytes_and_sends_reference_and_api_key():
    photo = b'photo-bytes'
    raw = b'{\n  "source": {"sha256": "' + hashlib.sha256(photo).hexdigest().encode() + b'"}\n}'
    opener = RecordingOpener(Response(raw))
    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=opener)

    # The body only needs to be decoded here to prove that the request is multipart.
    response = client.infer(photo, reference_id='candidate-1', filename='camera.jpg')

    assert isinstance(response, RuntimeInference)
    assert response.raw_bytes == raw
    assert json.loads(response.raw_bytes)['source']['sha256'] == hashlib.sha256(photo).hexdigest()
    assert opener.request.get_header('X-api-key') == 'k' * 32
    assert 'multipart/form-data; boundary=' in opener.request.get_header('Content-type')
    assert b'name="reference_id"' in opener.request.data
    assert b'candidate-1' in opener.request.data
    assert photo in opener.request.data


def test_busy_response_exposes_retry_after_without_retrying_or_reloading_model():
    error = HTTPError(
        'http://127.0.0.1:8004/v1/infer', 429, 'busy',
        {'Retry-After': '5'}, None,
    )

    class BusyOpener:
        def open(self, _request, timeout):
            assert timeout == 120
            raise error

    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=BusyOpener())
    with pytest.raises(RuntimeBusyError) as caught:
        client.infer(b'photo', reference_id='candidate-1')
    assert caught.value.status == 429
    assert caught.value.retry_after == 5


def test_runtime_key_reader_is_separate_from_project_api_token(tmp_path):
    (tmp_path / 'api-token').write_text('project-' + 'a' * 32, encoding='utf-8')
    (tmp_path / 'runtime-api-key').write_text('runtime-' + 'b' * 32, encoding='utf-8')
    if os.name != 'nt':
        os.chmod(tmp_path / 'runtime-api-key', 0o600)

    assert read_runtime_api_key(tmp_path) == 'runtime-' + 'b' * 32


def test_runtime_key_reader_does_not_accept_arbitrary_group_read_file(tmp_path):
    if os.name == 'nt':
        pytest.skip('POSIX credential mode semantics are not available on Windows.')
    path = tmp_path / 'runtime-api-key'
    path.write_text('runtime-' + 'b' * 32, encoding='utf-8')
    os.chmod(path, 0o440)
    with pytest.raises(ValueError, match='permissions'):
        read_runtime_api_key(tmp_path)


def test_download_artifacts_forwards_allowlisted_bytes_and_skips_raw_json():
    artifact_bytes = b'known-artifact-bytes'
    opener = RecordingOpener(Response(artifact_bytes))
    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=opener)
    inference_id = 'a' * 32
    metadata = [
        {'key': 'preview', 'filename': 'preview.jpg',
         'url': f'/v1/results/{inference_id}/files/preview.jpg'},
        {'key': 'result', 'filename': 'result.json',
         'url': f'/v1/results/{inference_id}/files/result.json'},
        {'key': 'state_confidence', 'filename': 'state_confidence.npy',
         'url': f'/v1/results/{inference_id}/files/state_confidence.npy'},
    ]

    records = client.download_artifacts(inference_id, metadata)

    assert records == [{
        'artifact_key': 'preview', 'filename': 'preview.jpg',
        'size_bytes': len(artifact_bytes),
        'sha256': hashlib.sha256(artifact_bytes).hexdigest(),
        'bytes_base64': 'a25vd24tYXJ0aWZhY3QtYnl0ZXM=',
    }]
    assert opener.request.full_url.endswith(f'/v1/results/{inference_id}/files/preview.jpg')


@pytest.mark.parametrize('metadata', [
    {'key': 'preview', 'filename': '../secret.png', 'url': '/v1/results/' + 'a' * 32 + '/files/../secret.png'},
    {'key': 'preview', 'filename': 'preview.jpg',
     'url': 'https://evil.example/v1/results/' + 'a' * 32 + '/files/preview.jpg'},
])
def test_download_artifacts_rejects_traversal_and_different_origin_before_http(metadata):
    opener = RecordingOpener(Response(b'bytes'))
    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=opener)

    with pytest.raises(RuntimeArtifactError):
        client.download_artifacts('a' * 32, [metadata])
    assert opener.request is None


def test_download_artifacts_rejects_oversized_response():
    oversized = b'x' * (10 * 1024 * 1024 + 1)
    response = Response(oversized)
    response.headers = {'Content-Length': str(len(oversized))}
    opener = RecordingOpener(response)
    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=opener)

    with pytest.raises(RuntimeArtifactError, match='artifact_too_large'):
        client.download_artifacts('a' * 32, [{
            'key': 'preview', 'filename': 'preview.jpg',
            'url': '/v1/results/' + 'a' * 32 + '/files/preview.jpg',
        }])


def test_download_artifacts_rejects_total_size_over_twenty_megabytes():
    chunk = b'x' * (8 * 1024 * 1024)
    opener = RecordingOpener(Response(chunk))
    client = SurfaceRuntimeClient('http://127.0.0.1:8004', 'k' * 32, opener=opener)
    inference_id = 'a' * 32
    metadata = [
        {'key': key, 'filename': filename,
         'url': f'/v1/results/{inference_id}/files/{filename}'}
        for key, filename in (
            ('preview', 'preview.jpg'),
            ('semantic_mask', 'semantic_mask.png'),
            ('state_mask', 'state_mask.png'),
        )
    ]

    with pytest.raises(RuntimeArtifactError, match='artifact_total_too_large'):
        client.download_artifacts(inference_id, metadata)
