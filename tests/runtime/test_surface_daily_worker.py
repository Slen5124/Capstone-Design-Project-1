import base64
import hashlib
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/vision'))

import surface_daily_worker as worker  # noqa: E402
from surface_runtime_client import RuntimeInference  # noqa: E402


PHOTO = b'photo'
CANDIDATE = '00000000-0000-4000-8000-000000000010'
CLAIM = '00000000-0000-4000-8000-000000000011'


def _raw_result():
    return {
        'schema_version': 'aloha-vision-service/1.0',
        'status': 'completed',
        'roi_required': False,
        'inference_id': 'a' * 32,
        'source': {'sha256': hashlib.sha256(PHOTO).hexdigest(), 'reference_id': CANDIDATE},
        'model': {'checkpoint_sha256': 'c' * 64},
        'surfaces': {
            name: {
                'surface': name, 'detected_surface_pixels': 1000,
                'installed_pixels': 400, 'not_installed_pixels': 400,
                'occluded_pixels': 50, 'invalid_prediction_pixels': 50,
                'other_surface_or_non_target_pixels': 100,
                'state_classified_fraction_of_detected_surface': 0.8,
                'mean_state_confidence': 0.8, 'installed_fraction': 0.5,
                'status': 'estimated', 'reasons': [],
            }
            for name in ('wall', 'ceiling', 'floor')
        },
        'quality': {'review_required': False, 'flags': []},
        'artifacts': {'result': {'filename': 'result.json', 'url': '/v1/results/' + 'a' * 32 + '/files/result.json'},
                      'preview': {'filename': 'preview.jpg', 'url': '/v1/results/' + 'a' * 32 + '/files/preview.jpg'}},
    }


class FakeAPI:
    def __init__(self):
        self.calls = []
        self.result_request_cap = None

    def get_json(self, route):
        self.calls.append(('poll', route))
        assert route.endswith('?limit=20&analysis_mode=surface')
        return {'items': [{'candidate_id': CANDIDATE}]}

    def post_json(self, route, payload, **kwargs):
        self.calls.append(('post', route, payload))
        if route.endswith('/result'):
            self.result_request_cap = kwargs.get('max_request_bytes')
        if route.endswith('/claim'):
            assert payload == {'id': CLAIM, 'worker_id': 'surface-worker'}
            return 200, {
                'candidate_id': CANDIDATE,
                'claim_id': CLAIM,
                'input_fingerprint': 'f' * 64,
                'source_sha256': hashlib.sha256(PHOTO).hexdigest(),
                'photo': {'download_url': f'/api/v1/sites/example-site/files/{CANDIDATE}'},
            }
        return 200, {'status': 'succeeded'}

    def get_photo(self, _download_url, _site):
        return PHOTO


class FakeRuntime:
    def __init__(self):
        self.artifact_metadata = None

    def infer(self, photo, *, reference_id, filename='photo.jpg', content_type=None):
        assert photo == PHOTO
        assert reference_id == CANDIDATE
        return RuntimeInference(
            status=200,
            raw_bytes=(json.dumps(_raw_result(), separators=(',', ':'))).encode('utf-8'),
            result=_raw_result(),
        )

    def download_artifacts(self, inference_id, metadata):
        assert inference_id == 'a' * 32
        self.artifact_metadata = metadata
        return [{
            'artifact_key': 'preview', 'filename': 'preview.jpg', 'size_bytes': 5,
            'sha256': hashlib.sha256(b'bytes').hexdigest(),
            'bytes_base64': base64.b64encode(b'bytes').decode('ascii'),
        }]


def test_surface_worker_posts_surface_result_variant_without_fixed_roi_result(monkeypatch):
    monkeypatch.setattr(worker, 'uuid4', lambda: CLAIM)
    api = FakeAPI()
    runtime = FakeRuntime()

    worker.run_once(api, runtime, ['example-site'], 'surface-worker', 'c' * 64)

    result_call = api.calls[-1]
    payload = result_call[2]
    assert payload['status'] == 'succeeded'
    assert payload['claim_id'] == CLAIM
    assert 'result' not in payload
    surface_result = payload['surface_result']
    assert surface_result['raw_result']['source']['reference_id'] == CANDIDATE
    assert surface_result['artifacts'] == [{
        'artifact_key': 'preview', 'filename': 'preview.jpg', 'size_bytes': 5,
        'sha256': hashlib.sha256(b'bytes').hexdigest(),
        'bytes_base64': base64.b64encode(b'bytes').decode('ascii'),
    }]
    assert runtime.artifact_metadata[0]['key'] == 'result'
    assert base64.b64decode(surface_result['raw_result_bytes_base64'])
    assert surface_result['raw_result_sha256'] == hashlib.sha256(
        base64.b64decode(surface_result['raw_result_bytes_base64'])
    ).hexdigest()
    assert api.result_request_cap == worker.MAX_SURFACE_REQUEST_BYTES


def test_surface_worker_reports_normalizer_failure_as_failed_result(monkeypatch):
    monkeypatch.setattr(worker, 'uuid4', lambda: CLAIM)
    api = FakeAPI()

    class BadRuntime(FakeRuntime):
        def infer(self, *args, **kwargs):
            return RuntimeInference(status=200, raw_bytes=b'{}', result={})

    worker.run_once(api, BadRuntime(), ['example-site'], 'surface-worker', 'c' * 64)
    payload = api.calls[-1][2]
    assert payload['status'] == 'failed'
    assert payload['error_code'].startswith('surface_result_')
