import hashlib
import json
import sys
from pathlib import Path
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/reporting'))

import report_worker as worker  # noqa: E402


def _payload(asset=b'asset'):
    payload = {
        'schema_version': worker.CONTRACT,
        'template_version': worker.TEMPLATE,
        'generator_version': worker.GENERATOR,
        'site_code': 'brea',
        'period_start': '2025-02-17',
        'period_end': '2025-02-21',
        'period_finish': '2025-02-23',
        'generation_mode': 'draft',
        'ready_for_final': False,
        'tasks': [],
        'asset_manifest': {str(uuid4()): {'sha256': hashlib.sha256(asset).hexdigest(), 'size_bytes': len(asset)}},
    }
    payload['input_digest'] = worker.digest(payload)
    return payload


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.posts = []
        self.files_requested = 0
        self.uploads = []

    def post(self, path, body):
        self.posts.append((path, body))
        if path.endswith('/claim'):
            return {'claim_id': body['id']}
        if path.endswith('/result'):
            return {'status': body['status']}
        raise AssertionError(path)

    def get(self, path):
        return self.payload

    def file(self, site, file_id):
        self.files_requested += 1
        return b'asset'

    def upload(self, site, file_id, data):
        self.uploads.append((site, file_id, data))
        return {'id': file_id}


def test_input_validation_failure_posts_failed_result_and_does_not_download_assets(tmp_path):
    payload = _payload()
    payload['input_digest'] = '0' * 64
    client = FakeClient(payload)

    with pytest.raises(ValueError, match='Frozen input digest mismatch'):
        worker.run_job(client, 'brea', {'id': str(uuid4())}, temp_root=tmp_path)

    result_posts = [body for path, body in client.posts if path.endswith('/result')]
    assert len(result_posts) == 1
    assert result_posts[0]['status'] == 'failed'
    assert result_posts[0]['input_digest'] == '0' * 64
    assert client.files_requested == 0


def test_worker_render_isolated_subprocess_uses_real_timeout_and_manifest(monkeypatch, tmp_path):
    payload = _payload()
    file_id = next(iter(payload['asset_manifest']))
    client = FakeClient(payload)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        input_path = Path(command[command.index('--worker-input') + 1])
        output_path = Path(command[command.index('--worker-output') + 1])
        manifest_path = Path(command[command.index('--worker-manifest') + 1])
        envelope = json.loads(input_path.read_text(encoding='utf-8'))
        assert envelope['assets'][file_id].endswith(file_id)
        output_path.write_bytes(b'fake-pdf')
        manifest_path.write_text(json.dumps({'pages': []}), encoding='utf-8')
        return type('Completed', (), {'stdout': '', 'stderr': ''})()

    monkeypatch.setattr(worker.subprocess, 'run', fake_run)
    monkeypatch.setattr(worker, 'validate_pdf', lambda *_args: 1)
    result = worker.run_job(client, 'brea', {'id': str(uuid4())}, temp_root=tmp_path)

    assert result['status'] == 'validated'
    assert calls and calls[0][1]['timeout'] == worker.RENDER_TIMEOUT_SECONDS
    assert calls[0][1]['check'] is True
    assert list(tmp_path.iterdir()) == []


def test_validate_input_does_not_accept_renderer_envelope_digest():
    payload = _payload()
    payload['renderer_input_digest'] = payload['input_digest']
    payload['input_digest'] = worker.digest({k: v for k, v in payload.items() if k != 'input_digest'})
    with pytest.raises(ValueError, match='Unsupported report contract'):
        worker._validate_input(payload)


def test_worker_preserves_canonical_readiness_without_fabricating_generation_mode():
    assert worker._render_ready_for_final({'ready_for_final': True}) is True
    assert worker._render_ready_for_final({'ready_for_final': True, 'generation_mode': 'draft'}) is False
    assert worker._render_ready_for_final({'ready_for_final': True, 'generation_mode': 'final'}) is True


@pytest.mark.skipif(__import__('importlib.util').util.find_spec('reportlab') is None,
                    reason='real PDF evidence requires the pinned reportlab dependency')
def test_real_renderer_subprocess_writes_valid_pdf(tmp_path):
    payload = _payload()
    payload.update({
        'week': 1,
        'schedule_version': 'v001',
        'site_name': 'Brea',
        'timezone': 'America/Los_Angeles',
        'next_week_tasks': [],
        'daily_site_photos': [],
        'extension_requests': [],
        'previous_week_schedule_changes': [],
        'ready_for_final': False,
        'asset_manifest': {},
    })
    directory = tmp_path / 'job'
    directory.mkdir()
    output = directory / 'report.pdf'
    manifest = worker._render_in_subprocess(payload, {}, output, directory)
    data = output.read_bytes()
    assert data.startswith(b'%PDF-')
    assert worker.validate_pdf(data, manifest, payload) >= 1
