import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/reporting'))

import report_worker as worker  # noqa: E402


def test_loadcredential_reads_file_and_rejects_environment_token(tmp_path, monkeypatch):
    credential_dir = tmp_path / 'credentials'
    credential_dir.mkdir()
    (credential_dir / 'api-token').write_text('t' * 40, encoding='utf-8')
    monkeypatch.setenv('CREDENTIALS_DIRECTORY', str(credential_dir))
    monkeypatch.delenv('ALO_PROJECT_AGENT_TOKEN', raising=False)
    if os.name != 'nt':
        os.chmod(credential_dir / 'api-token', 0o600)

    assert worker.read_api_token() == 't' * 40

    monkeypatch.setenv('ALO_PROJECT_AGENT_TOKEN', 'e' * 40)
    with pytest.raises(worker.CredentialError, match='LoadCredential'):
        worker.read_api_token()


def test_loadcredential_does_not_accept_arbitrary_group_read_file(tmp_path, monkeypatch):
    if os.name == 'nt':
        pytest.skip('POSIX credential mode semantics are not available on Windows.')
    credential_dir = tmp_path / 'credentials'
    credential_dir.mkdir()
    path = credential_dir / 'api-token'
    path.write_text('t' * 40, encoding='utf-8')
    os.chmod(path, 0o440)
    monkeypatch.setenv('CREDENTIALS_DIRECTORY', str(credential_dir))
    monkeypatch.delenv('ALO_PROJECT_AGENT_TOKEN', raising=False)
    with pytest.raises(worker.CredentialError, match='permissions'):
        worker.read_api_token()


def test_project_client_requires_loopback_http_or_https(monkeypatch):
    monkeypatch.setattr(worker.time, 'sleep', lambda _seconds: None)
    with pytest.raises(ValueError, match='loopback'):
        worker.ProjectClient(base='http://report.example.test', token='t' * 40)
    with pytest.raises(ValueError, match='credentials'):
        worker.ProjectClient(base='https://user:pass@example.test', token='t' * 40)


def test_project_client_retries_same_request_after_server_error(monkeypatch):
    calls = []

    def handler(request):
        calls.append((request.method, str(request.url), request.content))
        if len(calls) == 1:
            return httpx.Response(503, request=request)
        return httpx.Response(200, request=request, json={'items': []})

    monkeypatch.setattr(worker.time, 'sleep', lambda _seconds: None)
    client = worker.ProjectClient(base='http://127.0.0.1:8002', token='t' * 40,
                                  transport=httpx.MockTransport(handler))

    assert client.get('/api/v1/sites/brea/report-jobs') == {'items': []}
    assert len(calls) == 2
    assert calls[0] == calls[1]


def test_run_job_uses_current_result_contract_and_cleans_job_temp(monkeypatch, tmp_path):
    report_id = str(uuid4())
    file_id = str(uuid4())
    asset = b'asset-bytes'
    payload = {
        'schema_version': worker.CONTRACT,
        'template_version': worker.TEMPLATE,
        'generator_version': worker.GENERATOR,
        'site_code': 'brea',
        'period_start': '2025-02-17',
        'period_finish': '2025-02-23',
        'generation_mode': 'draft',
        'ready_for_final': False,
        'tasks': [],
        'asset_manifest': {
            file_id: {'sha256': hashlib.sha256(asset).hexdigest(), 'size_bytes': len(asset)},
        },
    }
    payload['input_digest'] = worker.digest(payload)

    class FakeClient:
        def __init__(self):
            self.posts = []
            self.uploads = []

        def post(self, path, body):
            self.posts.append((path, body))
            if path.endswith('/claim'):
                return {'claim_id': body['id']}
            if path.endswith('/result'):
                return {'id': report_id, 'status': body['status']}
            raise AssertionError(path)

        def get(self, path):
            assert path.endswith('/input')
            return dict(payload)

        def file(self, site, requested_id):
            assert site == 'brea' and requested_id == file_id
            return asset

        def upload(self, site, requested_id, data):
            self.uploads.append((site, requested_id, data))
            return {'id': requested_id}

    def fake_render(render_input, paths, output_path, directory):
        assert render_input['input_digest'] == payload['input_digest']
        assert paths[file_id].read_bytes() == asset
        output_path.write_bytes(b'fake-pdf')
        return {'pages': []}

    monkeypatch.setattr(worker, '_render_in_subprocess', fake_render)
    monkeypatch.setattr(worker, 'validate_pdf', lambda *_args: 1)
    client = FakeClient()
    temp_root = tmp_path / 'worker-temp'
    temp_root.mkdir()

    result = worker.run_job(client, 'brea', {'id': report_id}, temp_root=temp_root)

    assert result['status'] == 'validated'
    assert list(temp_root.iterdir()) == []
    result_posts = [body for path, body in client.posts if path.endswith('/result')]
    assert len(result_posts) == 1
    assert set(result_posts[0]) == {'claim_id', 'status', 'input_digest', 'report_file_id'}
    assert client.uploads and client.uploads[0][0] == 'brea'


def test_current_api_material_shape_is_rejected_before_asset_download():
    # The current API's schedule report-input/material shape has no frozen
    # renderer contract or asset manifest yet. Fail closed instead of trying to
    # guess file IDs or silently producing a report from incomplete material.
    raw = {'site_code': 'brea', 'tasks': [], 'next_week_tasks': []}
    raw['input_digest'] = worker.digest(raw)
    with pytest.raises(ValueError, match='Unsupported report contract'):
        worker._validate_input(raw)


def test_tick_continues_other_sites_after_job_list_failure():
    class Client:
        def get(self, path):
            if '/bad/' in path:
                raise httpx.ConnectError('temporary failure')
            return {'items': []}

    results = worker.tick(Client(), ['bad', 'good'])
    assert results == [{'site': 'bad', 'status': 'worker_error', 'error_type': 'ConnectError'}]


def test_tick_handles_malformed_job_without_stopping_other_jobs(monkeypatch):
    class Client:
        def get(self, path):
            return {'items': [None, {'id': 'valid'}]}

    monkeypatch.setattr(worker, 'run_job', lambda client, site, job, **kwargs: {'status': 'validated'})
    results = worker.tick(Client(), ['brea'])
    assert results == [
        {'site': 'brea', 'report_id': '', 'status': 'worker_error', 'error_type': 'ValueError'},
        {'status': 'validated'},
    ]
