"""Queue worker for surface-only jobs using the shared ROI-free runtime."""
from __future__ import annotations

import logging
import os
import socket
import time
from urllib.parse import quote
from uuid import UUID, uuid4

from project_daily_worker import (APIClient, APIError, MAX_SURFACE_REQUEST_BYTES,
                                  _read_token, _site_codes)
from surface_normalization import SurfaceResultError, normalize_surface_result
from surface_runtime_client import (
    RuntimeArtifactError,
    RuntimeAPIError,
    RuntimeBusyError,
    SurfaceRuntimeClient,
    read_runtime_api_key,
)


LOG = logging.getLogger('alo.vision.surface_worker')
EXPECTED_RUNTIME_MODEL_FINGERPRINT = 'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f'
SURFACE_QUEUE_QUERY = 'limit=20&analysis_mode=surface'


def _submit_failure(client, site, candidate_id, claim, error_code):
    body = {
        'claim_id': claim['claim_id'], 'status': 'failed',
        'input_fingerprint': claim['input_fingerprint'], 'error_code': error_code,
    }
    client.post_json(f'/api/v1/sites/{quote(site, safe="")}/vision-jobs/{candidate_id}/result', body)


def _process_site(api, runtime, site, worker_id, expected_model_fingerprint):
    site_path = quote(site, safe='')
    jobs = api.get_json(f'/api/v1/sites/{site_path}/vision-jobs?{SURFACE_QUEUE_QUERY}').get('items', [])
    for item in jobs:
        candidate_id = item.get('candidate_id')
        if not isinstance(candidate_id, str):
            continue
        try:
            if str(UUID(candidate_id)) != candidate_id:
                raise ValueError
        except (TypeError, ValueError):
            LOG.warning('surface_candidate_skipped site=%s reason=invalid_candidate_id', site)
            continue
        claim_id = str(uuid4())
        claim_route = f'/api/v1/sites/{site_path}/vision-jobs/{candidate_id}/claim'
        try:
            _, claim = api.post_json(claim_route, {'id': claim_id, 'worker_id': worker_id})
        except APIError as exc:
            if exc.status == 409:
                continue
            raise
        claim['claim_id'] = claim_id
        try:
            photo = api.get_photo(claim['photo']['download_url'], site)
            filename = claim.get('photo', {}).get('filename') or 'photo.jpg'
            response = runtime.infer(photo, reference_id=candidate_id, filename=filename)
            normalized = normalize_surface_result(
                response.raw_bytes, candidate_id=candidate_id,
                expected_source_sha256=claim.get('source_sha256'),
                expected_model_fingerprint=expected_model_fingerprint,
                photo_bytes=photo,
            )
            artifacts = runtime.download_artifacts(normalized.inference_id, normalized.artifacts)
        except SurfaceResultError as exc:
            _submit_failure(client=api, site=site, candidate_id=candidate_id, claim=claim,
                            error_code='surface_result_' + str(exc))
            LOG.warning('surface_candidate_failed site=%s candidate=%s reason=%s', site, candidate_id, exc)
            continue
        except RuntimeArtifactError as exc:
            _submit_failure(client=api, site=site, candidate_id=candidate_id, claim=claim,
                            error_code='surface_artifact_' + str(exc))
            LOG.warning('surface_candidate_failed site=%s candidate=%s reason=%s', site, candidate_id, exc)
            continue
        except RuntimeBusyError as exc:
            LOG.info('surface_candidate_deferred site=%s candidate=%s status=%s retry_after=%s',
                     site, candidate_id, exc.status, exc.retry_after)
            continue
        except RuntimeAPIError as exc:
            if exc.status in {401, 403}:
                raise
            _submit_failure(api, site, candidate_id, claim, f'runtime_http_{exc.status}')
            LOG.warning('surface_candidate_failed site=%s candidate=%s status=%s', site, candidate_id, exc.status)
            continue
        except (ConnectionError, TimeoutError):
            LOG.info('surface_candidate_deferred site=%s candidate=%s reason=runtime_network', site, candidate_id)
            continue
        payload = {
            'claim_id': claim_id, 'status': 'succeeded',
            'input_fingerprint': claim['input_fingerprint'],
            'surface_result': normalized.as_surface_result(artifacts=artifacts),
        }
        try:
            _, receipt = api.post_json(
                f'/api/v1/sites/{site_path}/vision-jobs/{candidate_id}/result', payload,
                max_request_bytes=MAX_SURFACE_REQUEST_BYTES)
        except APIError as exc:
            if exc.status in {401, 403}:
                raise
            LOG.warning('surface_candidate_result_deferred site=%s candidate=%s status=%s',
                        site, candidate_id, exc.status)
            continue
        LOG.info('surface_candidate_complete site=%s candidate=%s status=%s',
                 site, candidate_id, receipt.get('status'))


def run_once(api, runtime, site_codes, worker_id, expected_model_fingerprint):
    for site in site_codes:
        _process_site(api, runtime, site, worker_id, expected_model_fingerprint)


def main():
    logging.basicConfig(level=os.environ.get('ALO_VISION_LOG_LEVEL', 'INFO').upper(),
                        format='%(asctime)s %(levelname)s %(name)s %(message)s')
    sites = _site_codes()
    project_token = _read_token()
    credentials_directory = os.environ.get('CREDENTIALS_DIRECTORY')
    if not credentials_directory:
        raise ValueError('Systemd credential directory is required for Vision worker credentials.')
    runtime_key = read_runtime_api_key(credentials_directory)
    expected_model = os.environ.get('ALO_VISION_RUNTIME_MODEL_FINGERPRINT',
                                    EXPECTED_RUNTIME_MODEL_FINGERPRINT)
    if expected_model != EXPECTED_RUNTIME_MODEL_FINGERPRINT:
        raise ValueError('Configured runtime model fingerprint differs from the approved delivery.')
    api = APIClient(os.environ.get('ALO_VISION_API_BASE', 'http://127.0.0.1:8002'), project_token)
    runtime = SurfaceRuntimeClient(
        os.environ.get('ALO_VISION_RUNTIME_API_BASE', 'http://127.0.0.1:8004'), runtime_key,
        timeout=int(os.environ.get('ALO_VISION_RUNTIME_TIMEOUT_SECONDS', '120')),
    )
    worker_id = f'{socket.gethostname()}-surface-{os.getpid()}'[:128]
    interval = int(os.environ.get('ALO_VISION_POLL_SECONDS', '60'))
    if not 10 <= interval <= 300:
        raise ValueError('ALO_VISION_POLL_SECONDS must be between 10 and 300.')
    runtime.readyz()
    LOG.info('surface_worker_ready sites=%s runtime=%s model=%s', len(sites), runtime.base_url, expected_model)
    while True:
        started = time.monotonic()
        try:
            run_once(api, runtime, sites, worker_id, expected_model)
        except APIError as exc:
            if exc.status in {401, 403}:
                raise RuntimeError('Vision Project API identity is invalid or out of scope.') from None
            LOG.warning('surface_poll_deferred status=%s', exc.status)
        except RuntimeAPIError as exc:
            if exc.status in {401, 403}:
                raise RuntimeError('Vision runtime identity is invalid.') from None
            LOG.warning('surface_runtime_deferred status=%s', exc.status)
        except Exception:
            LOG.exception('surface_poll_deferred reason=worker_cycle_error')
        time.sleep(max(1, interval - (time.monotonic() - started)))


if __name__ == '__main__':
    main()
