from pathlib import Path
from sqlalchemy import create_engine
from project_app import create_app

ROOT=Path(__file__).resolve().parents[1]

def test_one_canonical_api_source():
    assert not (ROOT/'src/runtime_api').exists()

def test_one_app_exposes_operating_and_optional_routes(monkeypatch,tmp_path):
    monkeypatch.setenv('ALO_ENABLE_COPILOT','1')
    monkeypatch.setenv('ALO_ENABLE_WEEKLY_REPORTS','1')
    monkeypatch.delenv('ALO_PORTAL_REGISTRATION_ENABLED',raising=False)
    app=create_app(engine=create_engine('sqlite://'),tables={},identities=[],storage_root=str(tmp_path))
    paths=set(app.openapi()['paths'])
    assert any('/daily-records' in p for p in paths)
    assert any('/lifecycle' in p or '/closure' in p for p in paths)
    assert any('/copilot' in p for p in paths)
    assert any('/weekly/' in p for p in paths)

def test_portal_and_ci_use_canonical_backend():
    for name in ['src/portal/live_entry.py','.github/workflows/project-contracts.yml','docs/public/PROJECT_GUIDE.md']:
        assert 'runtime_api' not in (ROOT/name).read_text(encoding='utf-8')


def test_weekly_aliases_keep_explicit_service_scopes():
    from project_service import required_service_scope as scope
    root='/api/v1/weekly/sites/demo/schedules/schedule'
    assert scope('GET',root+'/report-input','','agent')=='report.input.read'
    assert scope('POST','/api/v1/weekly/sites/demo/report-jobs/job/result','','agent')=='report.results.write'
    assert scope('POST',root+'/vision-deliveries','','vision')=='vision.daily.finalize'
    assert scope('POST',root+'/vision-deliveries','','agent') is None
    assert scope('POST','/api/v1/weekly/sites/demo/reports/job/decision','','agent') is None
    assert scope('DELETE',root+'/report-input','','agent') is None


def test_canonical_app_preserves_all_operating_routes(monkeypatch,tmp_path):
    import json
    monkeypatch.delenv('ALO_ENABLE_COPILOT',raising=False)
    monkeypatch.delenv('ALO_ENABLE_WEEKLY_REPORTS',raising=False)
    monkeypatch.delenv('ALO_PORTAL_REGISTRATION_ENABLED',raising=False)
    monkeypatch.setenv('ALO_SCHEDULE_INTAKE_ENABLED','1')
    app=create_app(engine=create_engine('sqlite://'),tables={},identities=[],storage_root=str(tmp_path))
    operations={method.upper()+' '+path for path,value in app.openapi()['paths'].items()
                for method in value if method in {'get','post','put','patch','delete'}}
    expected=set(json.loads((ROOT/'tests/fixtures/aws_api_operations.json').read_text()))
    assert expected <= operations, sorted(expected-operations)
