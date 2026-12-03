import hashlib
import io
import base64
import json
import sys
from pathlib import Path
from uuid import UUID, uuid4

from pypdf import PdfReader
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/reporting'))

import report_worker as worker  # noqa: E402
from test_operating_project_api import api, base, headers, submit  # noqa: E402,F401
from test_surface_daily_api import surface_mapping  # noqa: E402


class WorkerClient:
    """Small worker-side client backed by the real FastAPI TestClient."""

    def __init__(self, client):
        self.client = client
        self.result_bodies = []
        self.uploads = []

    def post(self, path, body):
        response = self.client.post(path, json=body, headers=headers('agent'))
        assert response.status_code == 200, response.text
        if path.endswith('/result'):
            self.result_bodies.append(dict(body))
        return response.json()

    def get(self, path):
        response = self.client.get(path, headers=headers('agent'))
        assert response.status_code == 200, response.text
        return response.json()

    def file(self, site, file_id):
        response = self.client.get(f'/api/v1/sites/{site}/files/{file_id}', headers=headers('agent'))
        assert response.status_code == 200, response.text
        return response.content

    def upload(self, site, file_id, data):
        response = self.client.post(
            f'/api/v1/sites/{site}/files?file_id={file_id}&filename=weekly-report.pdf&purpose=report',
            content=data,
            headers={
                **headers('agent'),
                'Content-Type': 'application/octet-stream',
                'X-Content-SHA256': hashlib.sha256(data).hexdigest(),
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        self.uploads.append((site, file_id, data, body))
        return body


def test_current_api_worker_real_pdf_round_trip(api):
    client, ids, engine, tables, storage_root = api
    submission = submit(client, ids)
    assert submission.status_code == 201, submission.text
    review = client.post(
        base(ids) + '/tasks/' + str(ids['task']) + '/reviews',
        json={'id': str(uuid4()), 'target_event_id': submission.json()['id'], 'outcome': 'complete'},
        headers=headers('hq'),
    )
    assert review.status_code == 201, review.text

    created = client.post(
        base(ids) + '/reports',
        json={'id': str(uuid4()), 'week_start': '2025-02-17'},
        headers=headers('hq'),
    )
    assert created.status_code == 201, created.text
    job = created.json()
    input_contract = client.get(
        f"/api/v1/sites/brea/report-jobs/{job['id']}/input",
        headers=headers('agent'),
    )
    assert input_contract.status_code == 200, input_contract.text
    assert 'renderer_input_digest' not in input_contract.json()
    # The live API shape has no worker-only generation override. The worker
    # must preserve the canonical ready_for_final decision in this case.
    assert 'generation_mode' not in input_contract.json()

    worker_client = WorkerClient(client)
    temp_root = storage_root / 'report-worker-e2e-temp'
    result = worker.run_job(worker_client, 'brea', {'id': job['id']}, temp_root=temp_root)

    assert result['status'] == 'validated'
    assert result['page_count'] >= 1
    assert result['pdf_sha256'] == hashlib.sha256(worker_client.uploads[0][2]).hexdigest()
    assert list(temp_root.iterdir()) == []
    assert len(worker_client.uploads) == 1

    report_file_id = result['report_file_id']
    report_bytes = worker_client.file('brea', report_file_id)
    assert report_bytes.startswith(b'%PDF-')
    reader = PdfReader(io.BytesIO(report_bytes), strict=True)
    text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    assert 'BREA' in text.upper()
    assert 'WEEK 01' in text
    assert len(report_bytes) == worker_client.uploads[0][3]['size_bytes']
    with engine.connect() as connection:
        stored_file = connection.execute(
            select(tables['files']).where(tables['files'].c.id == UUID(report_file_id))
        ).mappings().one()
    assert stored_file['status'] == 'ready'
    assert stored_file['size_bytes'] == len(report_bytes)
    assert stored_file['sha256'] == hashlib.sha256(report_bytes).hexdigest()

    reports = client.get(base(ids) + '/reports', headers=headers('hq'))
    assert reports.status_code == 200, reports.text
    stored = next(item for item in reports.json()['items'] if item['id'] == job['id'])
    assert stored['status'] == 'validated'
    assert stored['report_file_id'] == report_file_id

    # The current result contract is idempotent for the exact same claim/result.
    replay = client.post(
        f"/api/v1/sites/brea/report-jobs/{job['id']}/result",
        json=worker_client.result_bodies[-1],
        headers=headers('agent'),
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()['report_file_id'] == report_file_id


def test_taskless_surface_projection_reaches_real_report_pdf(api):
    client, ids, engine, tables, storage_root = api
    submission = submit(client, ids)
    assert submission.status_code == 201, submission.text
    review = client.post(
        base(ids) + '/tasks/' + str(ids['task']) + '/reviews',
        json={'id': str(uuid4()), 'target_event_id': submission.json()['id'], 'outcome': 'complete'},
        headers=headers('hq'),
    )
    assert review.status_code == 201, review.text

    # This is a genuine taskless surface-only intake: the approved mapping has
    # task_id=None for every surface and finalization creates no task rows.
    surface_mapping(api)
    intake = client.post('/api/v1/sites/brea/daily-records', json={
        'id': str(uuid4()), 'location_id': str(ids['location']), 'photo_file_id': str(ids['photo']),
        'captured_at': '2025-02-19T20:15:00-08:00', 'schedule_id': str(ids['schedule']),
        'view_key': 'front-wall', 'mapping_version': 'mapping-v1',
    }, headers=headers('vision'))
    assert intake.status_code == 201, intake.text
    candidate_id = intake.json()['candidate_id']
    claim_id = str(uuid4())
    claim = client.post(
        f'/api/v1/sites/brea/vision-jobs/{candidate_id}/claim',
        json={'id': claim_id, 'worker_id': 'surface-worker'}, headers=headers('vision'),
    )
    assert claim.status_code == 200, claim.text
    raw = {
        'schema_version': 'aloha-vision-service/1.0', 'status': 'completed', 'roi_required': False,
        'inference_id': 'report-e2e-surface', 'source': {'sha256': claim.json()['source_sha256'], 'reference_id': candidate_id},
        'model': {'checkpoint_sha256': 'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f'},
        'quality': {'review_required': False, 'flags': []}, 'artifacts': {}, 'surfaces': {},
    }
    for surface in ('wall', 'ceiling', 'floor'):
        raw['surfaces'][surface] = {
            'surface': surface, 'detected_surface_pixels': 1000, 'installed_pixels': 475,
            'not_installed_pixels': 475, 'occluded_pixels': 50, 'invalid_prediction_pixels': 0,
            'other_surface_or_non_target_pixels': 0, 'state_classified_fraction_of_detected_surface': .95,
            'mean_state_confidence': .8, 'installed_fraction': .5, 'status': 'estimated', 'reasons': [],
        }
    mask_stream = io.BytesIO()
    from PIL import Image
    Image.new('L', (16, 16), 255).save(mask_stream, format='PNG')
    mask_bytes = mask_stream.getvalue()
    mask_sha = hashlib.sha256(mask_bytes).hexdigest()
    raw['artifacts']['wall_surface_mask'] = {
        'filename': 'wall_surface_mask.png',
        'url': '/v1/results/report-e2e-surface/files/wall_surface_mask.png',
    }
    raw_bytes = json.dumps(raw, indent=2).encode()
    result = client.post(
        f'/api/v1/sites/brea/vision-jobs/{candidate_id}/result',
        json={'claim_id': claim_id, 'status': 'succeeded', 'input_fingerprint': claim.json()['input_fingerprint'],
              'surface_result': {'raw_result': raw, 'raw_result_sha256': hashlib.sha256(raw_bytes).hexdigest(),
                                 'raw_result_bytes_base64': base64.b64encode(raw_bytes).decode(),
                                 'selection_quality': {}, 'artifacts': [{
                                     'artifact_key': 'wall_surface_mask', 'filename': 'wall_surface_mask.png',
                                     'size_bytes': len(mask_bytes), 'sha256': mask_sha,
                                     'bytes_base64': base64.b64encode(mask_bytes).decode(),
                                 }]}},
        headers=headers('vision'),
    )
    assert result.status_code == 200, result.text
    daily_id = intake.json()['daily_record_id']
    detail = client.get(f'/api/v1/sites/brea/daily-records/{daily_id}', headers=headers('hq'))
    assert detail.status_code == 200, detail.text
    finalized = client.post(
        f'/api/v1/sites/brea/daily-records/{daily_id}/finalize',
        json={'id': str(uuid4()), 'expected_selection_version': detail.json()['selection_version'],
              'candidates_digest': detail.json()['candidates_digest']}, headers=headers('vision'),
    )
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()['observations_created'] == 0

    created = client.post(base(ids) + '/reports',
                          json={'id': str(uuid4()), 'week_start': '2025-02-17'}, headers=headers('hq'))
    assert created.status_code == 201, created.text
    job = created.json()
    contract = client.get(f"/api/v1/sites/brea/report-jobs/{job['id']}/input", headers=headers('agent'))
    assert contract.status_code == 200, contract.text
    payload = contract.json()
    refs = payload['daily_surface_references']
    assert refs and refs[0]['is_task_progress'] is False
    assert refs[0]['measurement_scope'] == 'semantic_detected_surface_union'
    assert 'wall' in refs[0]['surfaces']
    assert refs[0]['source_sha256'] and refs[0]['projection_sha256']
    assert refs[0]['surfaces']['wall']['surface_mask_file_id']
    assert refs[0]['artifact_files'][0]['sha256'] == mask_sha

    worker_client = WorkerClient(client)
    result = worker.run_job(worker_client, 'brea', {'id': job['id']}, temp_root=storage_root / 'surface-report-e2e-temp')
    assert result['status'] == 'validated'
    pdf = worker_client.file('brea', result['report_file_id'])
    text = '\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(pdf), strict=True).pages)
    assert 'AI Vision analysis' in text
    assert 'Surface installation estimate' in text
    assert 'not official' not in text.lower()
    assert 'wall' in text.lower()
    assert list((storage_root / 'surface-report-e2e-temp').iterdir()) == []
