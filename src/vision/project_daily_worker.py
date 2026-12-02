"""Single-process, site-scoped CPU worker for the daily Vision intake API."""
from __future__ import annotations

import hashlib
import json
import logging
import multiprocessing
import os
import re
import socket
import stat
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4


LOG = logging.getLogger('alo.vision.worker')
MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_RESULT_BYTES = 2 * 1024 * 1024
MAX_SURFACE_REQUEST_BYTES = 32 * 1024 * 1024
EXPECTED_BUNDLE_SHA256 = 'c660b49f72b31bc07709d628245ade8c5f5721f9f7ad50f08d15d741f091b71a'
SITE_CODE_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')


class APIError(RuntimeError):
    def __init__(self, status, message='API request failed'):
        super().__init__(message)
        self.status = status


class PermanentCandidateError(RuntimeError):
    def __init__(self, error_code):
        super().__init__(error_code)
        self.error_code = error_code


class InferenceTimeout(TimeoutError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class APIClient:
    def __init__(self, base_url, token):
        parts = urlsplit(base_url)
        loopback = parts.hostname in {'127.0.0.1', 'localhost', '::1'}
        if (parts.scheme != 'https' and not (parts.scheme == 'http' and loopback)):
            raise ValueError('Vision API must use loopback HTTP or verified HTTPS.')
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError('Vision API base URL contains unsupported URL parts.')
        self.base_url = base_url.rstrip('/')
        self.origin = (parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))
        self.token = token
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _url(self, path):
        if not isinstance(path, str) or not path.startswith('/') or path.startswith('//'):
            raise ValueError('API route must be a local absolute path.')
        return self.base_url + path

    def _request(self, method, path, *, payload=None, max_bytes=MAX_RESULT_BYTES,
                 max_request_bytes=MAX_RESULT_BYTES):
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
        if body is not None and len(body) > max_request_bytes:
            raise ValueError('Vision request body exceeds the configured API limit.')
        req = Request(self._url(path), data=body, method=method, headers={
            'Authorization': 'Bearer ' + self.token,
            'Accept': 'application/json, application/octet-stream',
            **({'Content-Type': 'application/json'} if body is not None else {}),
        })
        try:
            with self.opener.open(req, timeout=30) as response:
                content_length = response.headers.get('Content-Length')
                if content_length and int(content_length) > max_bytes:
                    raise APIError(413, 'API response exceeds the configured size limit.')
                data = response.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise APIError(413, 'API response exceeds the configured size limit.')
                return response.status, data
        except HTTPError as exc:
            raise APIError(exc.code, 'Vision API returned an HTTP error.') from None
        except URLError as exc:
            raise ConnectionError('Vision API network request failed.') from exc

    def get_json(self, path):
        status, data = self._request('GET', path, max_bytes=MAX_RESULT_BYTES)
        if status != 200:
            raise APIError(status)
        try:
            return json.loads(data.decode('utf-8'))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise APIError(status, 'Vision API returned invalid JSON.') from exc

    def post_json(self, path, payload, *, max_request_bytes=MAX_RESULT_BYTES):
        status, data = self._request('POST', path, payload=payload, max_bytes=MAX_RESULT_BYTES,
                                     max_request_bytes=max_request_bytes)
        try:
            return status, json.loads(data.decode('utf-8')) if data else {}
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise APIError(status, 'Vision API returned invalid JSON.') from exc

    def upload_photo(self, site_code, file_id, filename, data, sha256):
        if (not isinstance(data, bytes) or not 0 < len(data) <= MAX_PHOTO_BYTES or
                hashlib.sha256(data).hexdigest() != sha256):
            raise ValueError('Photo upload bytes or SHA-256 are invalid.')
        if not re.fullmatch(r'[0-9a-f]{64}\.(?:jpg|png|webp)', filename):
            raise ValueError('Photo upload filename must be a canonical SHA-256 filename.')
        query = urlencode({'file_id': file_id, 'filename': filename, 'purpose': 'photo'})
        path = f'/api/v1/sites/{quote(site_code, safe="")}/files?{query}'
        req = Request(self._url(path), data=data, method='POST', headers={
            'Authorization': 'Bearer ' + self.token,
            'Accept': 'application/json',
            'Content-Type': 'application/octet-stream',
            'X-Content-SHA256': sha256,
        })
        try:
            with self.opener.open(req, timeout=45) as response:
                payload = response.read(MAX_RESULT_BYTES + 1)
                if len(payload) > MAX_RESULT_BYTES:
                    raise APIError(413, 'Photo upload receipt exceeds its size limit.')
                if response.status not in {200, 201}:
                    raise APIError(response.status)
                try:
                    return json.loads(payload.decode('utf-8'))
                except (UnicodeError, json.JSONDecodeError) as exc:
                    raise APIError(response.status, 'Photo upload receipt is invalid.') from exc
        except HTTPError as exc:
            raise APIError(exc.code, 'Photo upload returned an HTTP error.') from None
        except URLError as exc:
            raise ConnectionError('Photo upload network request failed.') from exc

    def get_photo(self, download_url, site_code):
        site_path = quote(site_code, safe='')
        prefix = f'/api/v1/sites/{site_path}/files/'
        if not isinstance(download_url, str):
            raise PermanentCandidateError('invalid_photo_download_url')
        parts = urlsplit(download_url)
        if (parts.scheme or parts.netloc or parts.query or parts.fragment or
                parts.path != download_url or not parts.path.startswith(prefix) or
                '\\' in parts.path):
            raise PermanentCandidateError('invalid_photo_download_url')
        file_id = parts.path[len(prefix):]
        try:
            if str(UUID(file_id)) != file_id:
                raise ValueError('file id is not canonical')
        except (ValueError, AttributeError):
            raise PermanentCandidateError('invalid_photo_download_url') from None
        url = self.base_url + parts.path
        parts = urlsplit(url)
        origin = (parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))
        if origin != self.origin:
            raise PermanentCandidateError('photo_download_origin_mismatch')
        req = Request(url, method='GET', headers={
            'Authorization': 'Bearer ' + self.token,
            'Accept': 'application/octet-stream',
        })
        try:
            with self.opener.open(req, timeout=45) as response:
                content_length = response.headers.get('Content-Length')
                if content_length and int(content_length) > MAX_PHOTO_BYTES:
                    raise PermanentCandidateError('photo_too_large')
                data = response.read(MAX_PHOTO_BYTES + 1)
                if len(data) > MAX_PHOTO_BYTES:
                    raise PermanentCandidateError('photo_too_large')
                if response.status != 200 or not data:
                    raise PermanentCandidateError('photo_download_invalid')
                return data
        except HTTPError as exc:
            if exc.code in {401, 403}:
                raise APIError(exc.code, 'Vision worker is not authorized to download this photo.') from None
            if exc.code in {404, 410}:
                raise PermanentCandidateError('photo_file_missing') from None
            raise APIError(exc.code, 'Photo download returned an HTTP error.') from None
        except URLError as exc:
            raise ConnectionError('Photo download network request failed.') from exc


def _credential_mode_allowed(path, info, directory):
    """Allow private files, plus systemd's root-owned 0440 credential mount."""
    if os.name == 'nt':
        return True
    mode = stat.S_IMODE(info.st_mode)
    if mode & 0o077 == 0:
        return True
    if mode != 0o440:
        return False
    try:
        credential_dir = Path(directory).resolve(strict=True)
        actual_dir = Path(os.environ.get('CREDENTIALS_DIRECTORY', '')).resolve(strict=True)
        runtime_root = Path('/run/credentials').resolve(strict=True)
        parent_info = credential_dir.stat(follow_symlinks=False)
    except (OSError, RuntimeError, ValueError):
        return False
    if (credential_dir != actual_dir or path.parent.resolve(strict=True) != actual_dir or
            not credential_dir.is_dir() or credential_dir.is_symlink() or
            not credential_dir.is_relative_to(runtime_root)):
        return False
    return (getattr(info, 'st_uid', None) == 0 and getattr(parent_info, 'st_uid', None) == 0 and
            stat.S_IMODE(parent_info.st_mode) == 0o550)


def _read_token():
    directory = os.environ.get('CREDENTIALS_DIRECTORY')
    if not directory:
        raise ValueError('Systemd credential directory is required for the Vision API token.')
    path = Path(directory) / 'api-token'
    try:
        info = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise ValueError('Vision API credential is unavailable.') from exc
    if path.is_symlink() or not path.is_file():
        raise ValueError('Vision API credential is invalid.')
    if not _credential_mode_allowed(path, info, directory):
        raise ValueError('Vision API credential permissions are too broad.')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        descriptor = os.open(path, flags)
        try:
            token = os.read(descriptor, 513).decode('utf-8').strip()
        finally:
            os.close(descriptor)
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError('Vision API credential could not be read.') from exc
    if len(token) < 32 or len(token) > 512:
        raise ValueError('Vision API credential length is invalid.')
    return token


def _site_codes():
    raw = os.environ.get('ALO_VISION_SITE_CODES', '')
    values = [value.strip() for value in raw.split(',') if value.strip()]
    if not 1 <= len(values) <= 5 or len(set(values)) != len(values):
        raise ValueError('Configure one to five approved ALO_VISION_SITE_CODES.')
    if any(not SITE_CODE_RE.fullmatch(value) for value in values):
        raise ValueError('ALO_VISION_SITE_CODES contains an invalid site code.')
    return values


def _load_engine(model_root):
    os.environ.update({
        'HF_HUB_OFFLINE': '1',
        'HF_HUB_DISABLE_TELEMETRY': '1',
        'TRANSFORMERS_OFFLINE': '1',
        'OMP_NUM_THREADS': '2',
        'MKL_NUM_THREADS': '2',
        'OPENBLAS_NUM_THREADS': '2',
    })
    root = Path(model_root).resolve(strict=True)
    manifest_path = root / 'provenance/model_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    checkpoint_sha = manifest.get('checkpoint_sha256')
    if checkpoint_sha != 'cbb2d84725bea9190209a1ac7cdafa66b5ccc70bd06250b85f9cd1feb3659c8f':
        raise ValueError('Installed model checkpoint does not match the approved delivery.')
    for item in manifest.get('runtime_source_files', []):
        relative = Path(item['path'])
        source = (root / relative).resolve(strict=True)
        if not source.is_relative_to(root) or not re.fullmatch(r'[0-9a-f]{64}', item.get('sha256', '')):
            raise ValueError('Model runtime source manifest is invalid.')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != item['sha256']:
            raise ValueError('Installed model runtime source hash does not match its manifest.')
    sys.path.insert(0, str(root))
    from settings import Settings
    from vision_engine import VisionEngine
    settings = Settings(model_root=root, data_dir=Path('/var/lib/alo-vision/runtime'),
                        device='cpu', threads=2, save_confidence=False)
    return VisionEngine(settings)


def _infer(engine, claim, photo_bytes, expected_model_fingerprint):
    if claim.get('model_fingerprint') != expected_model_fingerprint:
        raise PermanentCandidateError('model_fingerprint_mismatch')
    if hashlib.sha256(photo_bytes).hexdigest() != claim.get('source_sha256'):
        raise PermanentCandidateError('photo_sha256_mismatch')
    try:
        image, _raw_wh, _orientation, _input_luma = engine.decode(photo_bytes)
    except (ValueError, OSError):
        raise PermanentCandidateError('invalid_image') from None
    import numpy as np
    from project_roi_adapter import measure_target, transform_target_rois
    from vision_preprocessing.rasterize import apply_mask

    try:
        _model_rgb, semantic, state, confidence, transform = engine.predictor.predict(image)
        width, height = image.size
        content_mask = apply_mask(np.ones((height, width), dtype=np.uint8), transform, 0).astype(bool)
        rois = transform_target_rois(claim.get('target_map'), image.size, transform, apply_mask)
        original_rgb = np.asarray(image.convert('RGB'), dtype=np.uint8)
        measurements = []
        for target in claim['target_map']:
            original_roi, model_roi = rois[target['target_key']]
            measurements.append(measure_target(
                target, original_roi, model_roi, semantic, state, confidence,
                content_mask, original_rgb))
    except (KeyError, TypeError, ValueError, AssertionError, OSError):
        raise PermanentCandidateError('invalid_model_or_mapping_input') from None
    result = {
        'schema_version': 'vision-result-v2',
        'candidate_id': claim['candidate_id'],
        'source_sha256': claim['source_sha256'],
        'model_fingerprint': claim['model_fingerprint'],
        'roi_fingerprint': claim['roi_fingerprint'],
        'quality_policy_version': claim['quality_policy_version'],
        'targets': measurements,
    }
    payload_size = len(json.dumps(result, sort_keys=True, separators=(',', ':'),
                                  ensure_ascii=False, allow_nan=False).encode('utf-8'))
    if payload_size > MAX_RESULT_BYTES:
        raise PermanentCandidateError('result_too_large')
    return result


def _inference_child(connection, model_root, claim, photo_bytes, expected_model_fingerprint):
    try:
        engine = _load_engine(model_root)
        connection.send(('ok', _infer(engine, claim, photo_bytes, expected_model_fingerprint)))
    except PermanentCandidateError as exc:
        connection.send(('permanent', exc.error_code))
    except Exception as exc:
        connection.send(('error', type(exc).__name__))
    finally:
        connection.close()


def _terminate_child(process):
    if process.is_alive():
        process.terminate()
        process.join(5)
    if process.is_alive():
        process.kill()
        process.join(5)
    if process.is_alive():
        raise RuntimeError('Vision inference child could not be terminated.')


def _run_child_with_timeout(target, args, timeout_seconds):
    if timeout_seconds <= 0:
        raise ValueError('timeout_seconds must be positive')
    context = multiprocessing.get_context('spawn')
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=target, args=(sender, *args), daemon=True)
    try:
        process.start()
        sender.close()
        if not receiver.poll(timeout_seconds):
            _terminate_child(process)
            raise InferenceTimeout('Vision inference exceeded its deadline.')
        try:
            result = receiver.recv()
        except EOFError:
            raise RuntimeError('Vision inference child exited without a result.') from None
        process.join(5)
        if process.is_alive():
            _terminate_child(process)
            raise RuntimeError('Vision inference child did not exit after returning a result.')
        return result
    finally:
        receiver.close()
        if not sender.closed:
            sender.close()
        if process.pid is not None:
            if process.is_alive():
                _terminate_child(process)
            if not process.is_alive():
                process.close()


def _infer_with_deadline(model_root, claim, photo_bytes, expected_model_fingerprint,
                         timeout_seconds=120):
    kind, result = _run_child_with_timeout(
        _inference_child,
        (str(model_root), claim, photo_bytes, expected_model_fingerprint),
        timeout_seconds)
    if kind == 'permanent':
        raise PermanentCandidateError(result)
    if kind != 'ok':
        raise RuntimeError(f'isolated Vision inference failed: {result}')
    return result


def _submit_failure(client, site, candidate_id, claim, error_code):
    body = {'claim_id': claim['claim_id'], 'status': 'failed',
            'input_fingerprint': claim['input_fingerprint'], 'error_code': error_code}
    client.post_json(f'/api/v1/sites/{quote(site, safe="")}/vision-jobs/{candidate_id}/result', body)


def _process_site(client, model_root, site, worker_id, model_fingerprint, inference_timeout):
    site_path = quote(site, safe='')
    route = f'/api/v1/sites/{site_path}/vision-jobs?limit=20'
    jobs = client.get_json(route).get('items', [])
    for item in jobs:
        candidate_id = item.get('candidate_id')
        if not isinstance(candidate_id, str):
            continue
        try:
            UUID(candidate_id)
        except ValueError:
            LOG.warning('candidate_skipped site=%s reason=invalid_candidate_id', site)
            continue
        claim_id = str(uuid4())
        claim_route = f'/api/v1/sites/{site_path}/vision-jobs/{candidate_id}/claim'
        try:
            _, claim = client.post_json(claim_route, {'id': claim_id, 'worker_id': worker_id})
        except APIError as exc:
            if exc.status == 409:
                continue
            raise
        claim['claim_id'] = claim_id
        started = time.monotonic()
        try:
            photo = client.get_photo(claim['photo']['download_url'], site)
            result = _infer_with_deadline(model_root, claim, photo, model_fingerprint,
                                          inference_timeout)
        except InferenceTimeout:
            _submit_failure(client, site, candidate_id, claim, 'inference_timeout')
            LOG.warning('candidate_failed site=%s candidate=%s reason=inference_timeout',
                        site, candidate_id)
            continue
        except PermanentCandidateError as exc:
            _submit_failure(client, site, candidate_id, claim, exc.error_code)
            LOG.warning('candidate_failed site=%s candidate=%s reason=%s', site, candidate_id, exc.error_code)
            continue
        except APIError as exc:
            if exc.status in {401, 403}:
                raise
            LOG.warning('candidate_deferred site=%s candidate=%s api_status=%s', site, candidate_id, exc.status)
            continue
        except Exception:
            _submit_failure(client, site, candidate_id, claim, 'inference_runtime_error')
            LOG.exception('candidate_failed site=%s candidate=%s reason=worker_runtime_error', site, candidate_id)
            continue
        payload = {'claim_id': claim_id, 'status': 'succeeded',
                   'input_fingerprint': claim['input_fingerprint'], 'result': result}
        try:
            _, receipt = client.post_json(
                f'/api/v1/sites/{site_path}/vision-jobs/{candidate_id}/result', payload)
        except APIError as exc:
            if exc.status in {401, 403}:
                raise
            LOG.warning('candidate_result_deferred site=%s candidate=%s api_status=%s',
                        site, candidate_id, exc.status)
            continue
        LOG.info('candidate_complete site=%s candidate=%s status=%s seconds=%.2f',
                 site, candidate_id, receipt.get('status'), time.monotonic() - started)


def run_once(client, model_root, site_codes, worker_id, model_fingerprint,
             inference_timeout=120):
    for site in site_codes:
        _process_site(client, model_root, site, worker_id, model_fingerprint, inference_timeout)


def main():
    logging.basicConfig(level=os.environ.get('ALO_VISION_LOG_LEVEL', 'INFO').upper(),
                        format='%(asctime)s %(levelname)s %(name)s %(message)s')
    sites = _site_codes()
    token = _read_token()
    model_fingerprint = os.environ.get('ALO_VISION_MODEL_FINGERPRINT', EXPECTED_BUNDLE_SHA256)
    if model_fingerprint != EXPECTED_BUNDLE_SHA256:
        raise ValueError('Configured model fingerprint differs from the approved bundle.')
    api = APIClient(os.environ.get('ALO_VISION_API_BASE', 'http://127.0.0.1:8002'), token)
    model_root = str(Path(os.environ.get(
        'ALO_VISION_MODEL_ROOT', '/opt/alo-vision/model/aloha_vision_server_20261126')).resolve(strict=True))
    worker_id = f'{socket.gethostname()}-vision-{os.getpid()}'[:128]
    interval = int(os.environ.get('ALO_VISION_POLL_SECONDS', '60'))
    if not 10 <= interval <= 300:
        raise ValueError('ALO_VISION_POLL_SECONDS must be between 10 and 300.')
    inference_timeout = int(os.environ.get('ALO_VISION_INFERENCE_TIMEOUT_SECONDS', '120'))
    if not 30 <= inference_timeout <= 300:
        raise ValueError('ALO_VISION_INFERENCE_TIMEOUT_SECONDS must be between 30 and 300.')
    LOG.info('worker_ready sites=%s model=%s device=cpu threads=2 timeout_seconds=%s',
             len(sites), model_fingerprint, inference_timeout)
    while True:
        started = time.monotonic()
        try:
            run_once(api, model_root, sites, worker_id, model_fingerprint, inference_timeout)
        except APIError as exc:
            if exc.status in {401, 403}:
                raise RuntimeError('Vision API identity is invalid or out of scope.') from None
            LOG.warning('poll_deferred status=%s', exc.status)
        except Exception:
            LOG.exception('poll_deferred reason=worker_cycle_error')
        time.sleep(max(1, interval - (time.monotonic() - started)))


if __name__ == '__main__':
    main()
