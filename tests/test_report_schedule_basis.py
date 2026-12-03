"""A fresh schedule view must not move later evidence into an old report week."""
from datetime import datetime, timezone
import hashlib
from uuid import UUID, uuid4

from sqlalchemy import insert

from test_operating_project_api import api, base, change, headers, submit  # noqa: F401


def input_for(client, ids, basis=None):
    suffix = '' if basis is None else '&schedule_basis=' + basis
    return client.get(base(ids) + '/report-input?week_start=2025-02-17' + suffix,
                      headers=headers('hq'))


def late_extension(api, *, completed=False):
    client, ids, engine, tables, _ = api
    submitted = submit(client, ids, progress_percent=100 if completed else 75, body='Existing field report')
    assert submitted.status_code == 201, submitted.text
    if completed:
        reviewed = client.post(base(ids) + '/tasks/' + str(ids['task']) + '/reviews', json={
            'id': str(uuid4()), 'target_event_id': submitted.json()['id'], 'outcome': 'complete'},
            headers=headers('hq'))
        assert reviewed.status_code == 201, reviewed.text
    client.app.state.project_service.clock = lambda: datetime(2026, 12, 3, 1, tzinfo=timezone.utc)
    opened = change(client, ids, proposed_finish='2025-02-28')
    assert opened.status_code == 201, opened.text
    rid = opened.json()['id']
    accepted = client.post(base(ids) + '/change-requests/' + rid + '/decision',
                          json={'id': str(uuid4()), 'outcome': 'accept', 'body': 'Current approval'},
                          headers=headers('hq'))
    assert accepted.status_code == 200 and accepted.json()['status'] == 'applied'
    return rid, submitted.json()['id']


def test_latest_schedule_uses_real_late_approval_without_changing_period_evidence(api):
    client, ids, engine, tables, _ = api
    request_id, submitted_id = late_extension(api)
    # This later completion must not mark the 2025 reporting week complete.
    with engine.begin() as connection:
        connection.execute(insert(tables['task_events']).values(
            id=uuid4(), site_id=ids['site'], schedule_id=ids['schedule'], task_id=ids['task'],
            actor_id=ids['hq'], event_type='completion_confirm',
            occurred_at=datetime(2026, 12, 3, 1, 1, tzinfo=timezone.utc),
            target_event_id=UUID(submitted_id), details={'sequence': 100}))
    client.app.state.project_service.clock = lambda: datetime(2026, 12, 3, 1, 2, tzinfo=timezone.utc)
    default = input_for(client, ids).json()
    latest_response = input_for(client, ids, 'latest_approved')
    assert latest_response.status_code == 200, latest_response.text
    latest = latest_response.json()
    assert latest['schedule_basis'] == 'latest_approved'
    assert 'schedule_basis' not in default and 'schedule_updated_at' not in default
    assert default == input_for(client, ids, 'period_end').json()
    assert default['tasks'][0]['planned_finish'] == '2025-02-21'
    assert latest['tasks'][0]['planned_finish'] == '2025-02-28'
    assert latest['tasks'][0]['completion_confirmed'] is default['tasks'][0]['completion_confirmed'] is False
    for key in ('photos', 'analyses', 'unobserved', 'observation_ids', 'latest_submission', 'submission_history'):
        assert latest['tasks'][0][key] == default['tasks'][0][key]
    for key in ('daily_surface_references', 'daily_site_photos', 'asset_manifest'):
        assert latest[key] == default[key]
    assert default['extension_requests'] == []
    request = latest['extension_requests'][0]
    assert request['request_id'] == request_id
    assert request['status'] == 'accepted' and request['application_status'] == 'applied'
    assert request['original_finish'] == '2025-02-21' and request['current_finish'] == '2025-02-28'
    assert request['decided_at'] == request['applied_at'] == latest['schedule_updated_at'] == '2026-12-03T01:00:00+00:00'
    assert request['decision_timing'] == 'after_reporting_period'
    assert input_for(client, ids).json() == default


def test_latest_schedule_has_stable_digest_and_excludes_unpaired_apply(api):
    client, ids, engine, tables, _ = api
    late_extension(api)
    original = input_for(client, ids, 'latest_approved').json()
    client.app.state.project_service.clock = lambda: datetime(2026, 12, 3, 1, 10, tzinfo=timezone.utc)
    assert input_for(client, ids, 'latest_approved').json() == original
    with engine.begin() as connection:
        connection.execute(insert(tables['task_events']).values(
            id=uuid4(), site_id=ids['site'], schedule_id=ids['schedule'], task_id=ids['task'],
            event_type='schedule_apply', request_id=uuid4(),
            occurred_at=datetime(2026, 12, 3, 1, 5, tzinfo=timezone.utc),
            details={'after_start': '2025-02-18', 'after_finish': '2025-03-31', 'sequence': 100}))
    after = input_for(client, ids, 'latest_approved').json()
    assert after == original


def test_latest_schedule_ignores_unpaired_apply_even_inside_reporting_period(api):
    client, ids, engine, tables, _ = api
    with engine.begin() as connection:
        connection.execute(insert(tables['task_events']).values(
            id=uuid4(), site_id=ids['site'], schedule_id=ids['schedule'], task_id=ids['task'],
            event_type='schedule_apply', request_id=uuid4(),
            occurred_at=datetime(2025, 2, 20, 8, tzinfo=timezone.utc),
            details={'after_start': '2025-02-18', 'after_finish': '2025-03-31'}))
    default = input_for(client, ids).json()
    assert default['tasks'][0]['planned_finish'] == '2025-03-31'
    latest = input_for(client, ids, 'latest_approved').json()
    assert latest['tasks'][0]['planned_finish'] == '2025-02-21'
    assert latest['schedule_updated_at'] is None


def test_latest_schedule_reports_real_update_time_for_period_approval(api):
    client, ids, _, _, _ = api
    opened = change(client, ids)
    assert opened.status_code == 201, opened.text
    accepted = client.post(base(ids) + '/change-requests/' + opened.json()['id'] + '/decision',
                           json={'id': str(uuid4()), 'outcome': 'accept'}, headers=headers('hq'))
    assert accepted.status_code == 200
    latest = input_for(client, ids, 'latest_approved').json()
    assert latest['tasks'][0]['planned_finish'] == '2025-02-24'
    assert latest['schedule_updated_at'] == '2025-02-20T09:00:00+00:00'
    assert 'decision_timing' not in latest['extension_requests'][0]


def test_report_basis_validation_and_site_permissions(api):
    client, ids, _, _, _ = api
    assert input_for(client, ids, 'unbounded').status_code == 422
    payload = {'id': str(uuid4()), 'week_start': '2025-02-17', 'schedule_basis': 'unbounded'}
    assert client.post(base(ids) + '/reports', json=payload, headers=headers('hq')).status_code == 422
    assert client.get(base(ids).replace('/brea/', '/other/') +
                      '/report-input?week_start=2025-02-17&schedule_basis=latest_approved',
                      headers=headers('hq')).status_code == 403


def test_report_freezes_basis_and_replays_only_same_basis(api):
    client, ids, _, _, _ = api
    late_extension(api)
    body = {'id': str(uuid4()), 'week_start': '2025-02-17', 'mode': 'draft',
            'schedule_basis': 'latest_approved'}
    response = client.post(base(ids) + '/reports', json=body, headers=headers('hq'))
    assert response.status_code == 201, response.text
    report = response.json()
    assert report['schedule_basis'] == 'latest_approved'
    assert client.post(base(ids) + '/reports', json=body, headers=headers('hq')).status_code == 200
    assert client.post(base(ids) + '/reports', json={**body, 'schedule_basis': 'period_end'},
                       headers=headers('hq')).status_code == 409
    frozen = client.get('/api/v1/sites/brea/report-jobs/' + report['id'] + '/input',
                        headers=headers('agent')).json()
    assert frozen['schedule_basis'] == 'latest_approved'
    assert frozen['tasks'][0]['planned_finish'] == '2025-02-28'
    default_job = client.post(base(ids) + '/reports', json={
        'id': str(uuid4()), 'week_start': '2025-02-17', 'mode': 'draft'}, headers=headers('hq')).json()
    listed = {r['id']: r for r in client.get(base(ids) + '/reports', headers=headers('hq')).json()['items']}
    assert listed[report['id']]['stale'] is False
    assert listed[default_job['id']]['stale'] is False
    assert listed[default_job['id']].get('schedule_basis', 'period_end') == 'period_end'


def test_latest_report_approval_checks_its_own_basis(api):
    client, ids, _, _, _ = api
    late_extension(api, completed=True)
    created = client.post(base(ids) + '/reports', json={
        'id': str(uuid4()), 'week_start': '2025-02-17', 'mode': 'final',
        'schedule_basis': 'latest_approved'}, headers=headers('hq'))
    assert created.status_code == 201, created.text
    job = created.json()
    claim_id = str(uuid4())
    job_root = '/api/v1/sites/brea/report-jobs/' + job['id']
    assert client.post(job_root + '/claim', json={'id': claim_id}, headers=headers('agent')).status_code == 200
    raw, file_id = b'%PDF-1.4\nfixture latest schedule', str(uuid4())
    assert client.post('/api/v1/sites/brea/files?file_id=' + file_id + '&filename=weekly.pdf&purpose=report',
                       content=raw, headers={**headers('agent'), 'X-Content-SHA256': hashlib.sha256(raw).hexdigest()}).status_code == 201
    assert client.post(job_root + '/result', json={'claim_id': claim_id, 'status': 'validated',
                       'input_digest': job['input_digest'], 'report_file_id': file_id}, headers=headers('agent')).status_code == 200
    reviewed = client.post('/api/v1/sites/brea/reports/' + job['id'] + '/decision',
                           json={'id': str(uuid4()), 'outcome': 'accept'}, headers=headers('hq'))
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()['status'] == 'approved'
