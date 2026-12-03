import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/runtime_api'))

from project_service import ProjectService, required_service_scope  # noqa: E402
from project_app import load_identities  # noqa: E402


def _request(method, path, query=''):
    return SimpleNamespace(
        method=method,
        url=SimpleNamespace(path=path, query=query),
        headers={'authorization': 'Bearer service-secret'},
    )


def _service(identity):
    return ProjectService(
        engine=None,
        tables={},
        identities=[identity],
        storage_root=ROOT,
    )


def _identity(kind, scopes):
    return {
        'kind': kind,
        'site_ids': ['00000000-0000-4000-8000-000000000001'],
        'scopes': scopes,
        'token_sha256': hashlib.sha256(b'service-secret').hexdigest(),
    }


def test_ingress_scope_can_upload_photo_but_not_claim_inference_jobs():
    service = _service(_identity('vision', ['vision.photo.upload', 'vision.intake.read', 'vision.intake.write']))

    assert service.authenticate(_request('POST', '/api/v1/sites/brea/files', 'purpose=photo'))['kind'] == 'vision'
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('GET', '/api/v1/sites/brea/vision-jobs'))
    assert error.value.status_code == 403


def test_inference_scope_cannot_upload_files_or_finalize_daily_records():
    scopes = ['vision.jobs.read', 'vision.jobs.claim', 'vision.results.write', 'vision.photo.read']
    service = _service(_identity('vision', scopes))

    assert service.authenticate(_request('GET', '/api/v1/sites/brea/vision-jobs'))['kind'] == 'vision'
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('POST', '/api/v1/sites/brea/daily-records/00000000-0000-4000-8000-000000000002/finalize'))
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('POST', '/api/v1/sites/brea/files', 'purpose=photo'))
    assert error.value.status_code == 403


def test_report_scope_cannot_read_unfinalized_vision_job_or_approve_report():
    service = _service(_identity('agent', ['report.jobs.read', 'report.input.read', 'report.jobs.claim', 'report.results.write']))

    assert service.authenticate(_request('GET', '/api/v1/sites/brea/report-jobs'))['kind'] == 'agent'
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('GET', '/api/v1/sites/brea/vision-jobs'))
    assert error.value.status_code == 403


def test_report_scheduler_paths_have_separate_capability():
    service = _service(_identity('agent', ['report.projects.read', 'report.input.read']))

    assert service.authenticate(_request('GET', '/api/v1/agent-projects'))['kind'] == 'agent'
    assert service.authenticate(_request('GET', '/api/v1/sites/brea/schedules/00000000-0000-4000-8000-000000000001/report-input'))['kind'] == 'agent'
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('POST', '/api/v1/sites/brea/schedules/00000000-0000-4000-8000-000000000001/reports/auto'))
    assert error.value.status_code == 403
    assert required_service_scope(
        'POST', '/api/v1/sites/brea/schedules/00000000-0000-4000-8000-000000000001/reports/auto', '', 'agent'
    ) == 'report.jobs.schedule'
    assert required_service_scope(
        'POST', '/api/v1/sites/brea/report-jobs/00000000-0000-4000-8000-000000000001/heartbeat', '', 'agent'
    ) == 'report.jobs.heartbeat'
    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('POST', '/api/v1/sites/brea/reports/00000000-0000-4000-8000-000000000002/decision'))
    assert error.value.status_code == 403


def test_service_identity_with_no_matching_route_fails_closed():
    service = _service(_identity('vision', ['vision.jobs.read']))

    with pytest.raises(HTTPException) as error:
        service.authenticate(_request('GET', '/api/v1/sites/brea/users'))
    assert error.value.status_code == 403


def test_service_identity_configuration_requires_known_nonempty_scopes(monkeypatch):
    token_hash = hashlib.sha256(b'secret').hexdigest()
    row = {
        'kind': 'vision',
        'site_ids': ['00000000-0000-4000-8000-000000000001'],
        'token_sha256': token_hash,
    }
    monkeypatch.setenv('ALO_API_IDENTITIES', __import__('json').dumps([row]))

    with pytest.raises(HTTPException) as error:
        load_identities()
    assert error.value.status_code == 503

    row['scopes'] = ['vision.jobs.read', 'unsupported.scope']
    monkeypatch.setenv('ALO_API_IDENTITIES', __import__('json').dumps([row]))
    with pytest.raises(HTTPException) as error:
        load_identities()
    assert error.value.status_code == 503


def test_service_identity_configuration_accepts_known_scopes(monkeypatch):
    row = _identity('agent', ['report.jobs.read'])
    monkeypatch.setenv('ALO_API_IDENTITIES', __import__('json').dumps([row]))

    assert load_identities() == [row]
