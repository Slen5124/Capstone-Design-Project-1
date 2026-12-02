import hashlib
import json
import multiprocessing
import os
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/vision'))

import project_daily_worker as worker  # noqa: E402
from project_daily_worker import (  # noqa: E402
    EXPECTED_BUNDLE_SHA256,
    APIClient,
    MAX_SURFACE_REQUEST_BYTES,
    InferenceTimeout,
    PermanentCandidateError,
    _infer,
    _run_child_with_timeout,
)


def test_project_token_reader_does_not_accept_arbitrary_group_read_file(tmp_path, monkeypatch):
    if os.name == 'nt':
        pytest.skip('POSIX credential mode semantics are not available on Windows.')
    path = tmp_path / 'api-token'
    path.write_text('t' * 40, encoding='utf-8')
    os.chmod(path, 0o440)
    monkeypatch.setenv('CREDENTIALS_DIRECTORY', str(tmp_path))
    with pytest.raises(ValueError, match='permissions'):
        worker._read_token()


class RecordingOpener:
    def __init__(self):
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        raise AssertionError('invalid download URL reached the HTTP client')


class UploadResponse:
    status=201
    headers={}

    def __enter__(self):
        return self

    def __exit__(self,*_args):
        return False

    def read(self,_limit):
        return json.dumps({'id':'00000000-0000-4000-8000-000000000001',
                           'sha256':'a'*64}).encode()


class UploadOpener:
    def __init__(self):
        self.request=None

    def open(self,request,timeout):
        self.request=request
        assert timeout==45
        return UploadResponse()


class JSONResponse:
    status = 200
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return b'{}'


class JSONOpener:
    def __init__(self):
        self.request = None

    def open(self, request, timeout):
        self.request = request
        return JSONResponse()


def _hang_forever(_connection):
    time.sleep(10)


def test_inference_deadline_terminates_hung_child():
    active_before={process.pid for process in multiprocessing.active_children()}
    with pytest.raises(InferenceTimeout):
        _run_child_with_timeout(_hang_forever, (), timeout_seconds=0.2)
    active_after={process.pid for process in multiprocessing.active_children()}
    assert active_after <= active_before


def test_photo_upload_uses_sha_filename_and_checksum_header():
    client=APIClient('http://127.0.0.1:8002','t'*32)
    opener=UploadOpener()
    client.opener=opener
    result=client.upload_photo('example-site','00000000-0000-4000-8000-000000000001',
        'a'*64+'.jpg',b'photo',hashlib.sha256(b'photo').hexdigest())
    assert result['id']=='00000000-0000-4000-8000-000000000001'
    assert opener.request.get_header('X-content-sha256')==hashlib.sha256(b'photo').hexdigest()
    assert 'filename=' + ('a'*64+'.jpg') in opener.request.full_url
    assert 'Authorization' in opener.request.headers


def test_photo_upload_rejects_original_filename_and_wrong_sha_before_http():
    client=APIClient('http://127.0.0.1:8002','t'*32)
    opener=RecordingOpener()
    client.opener=opener
    sha=hashlib.sha256(b'photo').hexdigest()
    with pytest.raises(ValueError,match='canonical SHA-256 filename'):
        client.upload_photo('example-site','00000000-0000-4000-8000-000000000001','bad,#.jpg',b'photo',sha)
    with pytest.raises(ValueError,match='bytes or SHA-256'):
        client.upload_photo('example-site','00000000-0000-4000-8000-000000000001',sha+'.jpg',b'photo','a'*64)
    assert opener.requests==[]


def test_post_json_keeps_default_two_mib_request_cap():
    client = APIClient('http://127.0.0.1:8002', 't' * 32)
    client.opener = RecordingOpener()

    payload = {'surface_result': {'raw_result_bytes_base64': 'x' * (2 * 1024 * 1024)}}
    with pytest.raises(ValueError, match='request body'):
        client.post_json('/api/v1/sites/example-site/vision-jobs/candidate/result', payload)


def test_post_json_allows_surface_opt_in_request_cap_above_two_mib():
    client = APIClient('http://127.0.0.1:8002', 't' * 32)
    opener = JSONOpener()
    client.opener = opener

    payload = {'surface_result': {'raw_result_bytes_base64': 'x' * (2 * 1024 * 1024 + 1024)}}
    status, response = client.post_json(
        '/api/v1/sites/example-site/vision-jobs/candidate/result', payload,
        max_request_bytes=MAX_SURFACE_REQUEST_BYTES)

    assert status == 200
    assert response == {}
    assert len(opener.request.data) > 2 * 1024 * 1024


def test_post_json_rejects_surface_payload_above_thirty_two_mib_cap():
    client = APIClient('http://127.0.0.1:8002', 't' * 32)
    client.opener = RecordingOpener()

    payload = {'surface_result': {'raw_result_bytes_base64': 'x' * MAX_SURFACE_REQUEST_BYTES}}
    with pytest.raises(ValueError, match='request body'):
        client.post_json(
            '/api/v1/sites/example-site/vision-jobs/candidate/result', payload,
            max_request_bytes=MAX_SURFACE_REQUEST_BYTES)


@pytest.mark.parametrize('download_url', [
    '/api/v1/sites/example-site/files/../../admin',
    '/api/v1/sites/example-site/files/%2e%2e%2fadmin',
])
def test_photo_download_rejects_non_file_paths_before_sending_token(download_url):
    client = APIClient('http://127.0.0.1:8002', 't' * 32)
    opener = RecordingOpener()
    client.opener = opener

    with pytest.raises(PermanentCandidateError, match='invalid_photo_download_url'):
        client.get_photo(download_url, 'example-site')

    assert opener.requests == []


def test_model_runtime_error_is_deferred_instead_of_permanently_failing_candidate(monkeypatch):
    numpy = ModuleType('numpy')
    monkeypatch.setitem(sys.modules, 'numpy', numpy)

    adapter = ModuleType('project_roi_adapter')
    adapter.measure_target = lambda *args, **kwargs: None
    adapter.transform_target_rois = lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, 'project_roi_adapter', adapter)

    preprocessing = ModuleType('vision_preprocessing')
    preprocessing.__path__ = []
    rasterize = ModuleType('vision_preprocessing.rasterize')
    rasterize.apply_mask = lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, 'vision_preprocessing', preprocessing)
    monkeypatch.setitem(sys.modules, 'vision_preprocessing.rasterize', rasterize)

    class Predictor:
        def predict(self, _image):
            raise RuntimeError('temporary CPU allocation failure')

    class Engine:
        predictor = Predictor()

        def decode(self, _photo):
            return SimpleNamespace(size=(10, 10)), [10, 10], 1, 100.0

    photo = b'photo bytes'
    claim = {
        'candidate_id': '00000000-0000-4000-8000-000000000001',
        'source_sha256': hashlib.sha256(photo).hexdigest(),
        'model_fingerprint': EXPECTED_BUNDLE_SHA256,
    }

    with pytest.raises(RuntimeError, match='temporary CPU allocation failure') as error:
        _infer(Engine(), claim, photo, EXPECTED_BUNDLE_SHA256)

    assert not isinstance(error.value, PermanentCandidateError)


def test_run_once_claims_downloads_infers_and_posts_result_without_live_api(monkeypatch):
    candidate_id = '00000000-0000-4000-8000-000000000010'
    claim_id = '00000000-0000-4000-8000-000000000011'
    photo = b'local-test-photo-bytes'
    expected_result = {'schema_version': 'vision-result-v2', 'candidate_id': candidate_id}
    calls = []

    class FakeClient:
        def get_json(self, route):
            calls.append(('poll', route))
            return {'items': [{'candidate_id': candidate_id}]}

        def post_json(self, route, payload):
            calls.append(('post', route, payload))
            if route.endswith('/claim'):
                assert payload == {'id': claim_id, 'worker_id': 'test-worker'}
                return 200, {
                    'input_fingerprint': 'f' * 64,
                    'source_sha256': hashlib.sha256(photo).hexdigest(),
                    'model_fingerprint': EXPECTED_BUNDLE_SHA256,
                    'photo': {'download_url': f'/api/v1/sites/example-site/files/{candidate_id}'},
                }
            return 200, {'status': 'succeeded'}

        def get_photo(self, download_url, site_code):
            calls.append(('download', download_url, site_code))
            return photo

    monkeypatch.setattr(worker, 'uuid4', lambda: claim_id)
    monkeypatch.setattr(worker, '_infer_with_deadline',
                        lambda *_args, **_kwargs: expected_result)
    worker.run_once(FakeClient(), Path('unused-model-root'), ['example-site'], 'test-worker',
                    EXPECTED_BUNDLE_SHA256, inference_timeout=30)

    assert [call[0] for call in calls] == ['poll', 'post', 'download', 'post']
    result_call = calls[-1]
    assert result_call[1].endswith(f'/vision-jobs/{candidate_id}/result')
    assert result_call[2]['claim_id'] == claim_id
    assert result_call[2]['status'] == 'succeeded'
    assert result_call[2]['result'] == expected_result
