from uuid import uuid4
from test_operating_project_api import api, base, headers


def test_explicit_draft_contract_and_final_readiness(api):
    client, ids, *_ = api
    body = {'id': str(uuid4()), 'week_start': '2025-02-17', 'mode': 'draft'}
    created = client.post(base(ids) + '/reports', json=body, headers=headers('hq'))
    assert created.status_code == 201, created.text
    row = created.json()
    assert row['mode'] == 'draft'
    assert row['generation_state'] == 'queued'
    assert 'claim' not in row
    rows = client.get(base(ids) + '/reports', headers=headers('hq')).json()['items']
    assert rows[0]['mode'] == 'draft'
    assert rows[0]['stale'] is False
    assert client.post(base(ids) + '/reports', json={**body, 'mode': 'final'}, headers=headers('hq')).status_code == 409
    assert client.post(base(ids) + '/reports', json={**body, 'id': str(uuid4()), 'mode': 'final'}, headers=headers('hq')).status_code == 409
    claim = client.post('/api/v1/sites/brea/report-jobs/' + row['id'] + '/claim',
        json={'id': str(uuid4())}, headers=headers('agent'))
    assert claim.status_code == 200, claim.text
    rows = client.get(base(ids) + '/reports', headers=headers('hq')).json()['items']
    assert rows[0]['generation_state'] == 'processing'


def test_explicit_draft_worker_creates_registered_pdf(api):
    from test_report_api_worker_e2e import WorkerClient, worker
    client, ids, _, _, storage_root = api
    response = client.post(base(ids) + '/reports', json={
        'id': str(uuid4()), 'week_start': '2025-02-17', 'mode': 'draft'}, headers=headers('hq'))
    assert response.status_code == 201, response.text
    job = response.json()
    input_data = client.get('/api/v1/sites/brea/report-jobs/' + job['id'] + '/input', headers=headers('agent')).json()
    assert input_data['generation_mode'] == 'draft'
    assert worker._render_ready_for_final(input_data) is False
    result = worker.run_job(WorkerClient(client), 'brea', job, temp_root=storage_root / 'draft-pdf-test')
    assert result['status'] == 'validated'
    rows = client.get(base(ids) + '/reports', headers=headers('hq')).json()['items']
    assert rows[0]['mode'] == 'draft'
    assert rows[0]['generation_state'] == 'ready'
    assert rows[0]['stale'] is False
