"""Secure API-only weekly report worker.

The worker consumes the current ``report-jobs`` contract. It never connects to
the database, never calls Qwen, and keeps downloaded assets only in a per-job
temporary directory that is removed before the job returns.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
from pypdf import PdfReader

try:  # Support both ``python -m reporting.report_worker`` and top-level deployment copies.
    from .report_renderer import render_report
except (ImportError, ModuleNotFoundError):  # pragma: no cover - exercised by top-level packaging.
    try:
        from report_renderer import render_report
    except (ImportError, ModuleNotFoundError) as exc:
        _RENDERER_IMPORT_ERROR = exc

        def render_report(*_args, **_kwargs):
            raise RuntimeError('Report renderer dependencies are not installed.') from _RENDERER_IMPORT_ERROR


CONTRACT = 'alo-report-input/2'
TEMPLATE = 'brea-formatted-final-2026-11-12.19'
GENERATOR = 'alo-formatted-worker/20'
SITE_CODE_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
MAX_TOKEN_BYTES = 512
MAX_ASSET_BYTES = 20 * 1024 * 1024
MAX_ASSET_TOTAL_BYTES = 256 * 1024 * 1024
# The report upload endpoint currently caps non-photo attachments at 10 MiB.
# Keep the worker below that server-side limit so a large render cannot enter a
# retry loop with an API rejection.
MAX_REPORT_BYTES = 10 * 1024 * 1024
CLAIM_DEADLINE_SECONDS = 12 * 60
RENDER_TIMEOUT_SECONDS = 12 * 60
LOOPBACK_HOSTS = {'127.0.0.1', '::1'}


class CredentialError(ValueError):
    pass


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


def digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        allow_nan=False).encode('utf-8')).hexdigest()


def read_api_token():
    """Read only the systemd LoadCredential file; never fall back to env vars."""
    if os.environ.get('ALO_PROJECT_AGENT_TOKEN'):
        raise CredentialError('Report API token must be supplied by systemd LoadCredential, not the environment.')
    directory = os.environ.get('CREDENTIALS_DIRECTORY')
    if not directory:
        raise CredentialError('CREDENTIALS_DIRECTORY is required for LoadCredential.')
    path = Path(directory) / 'api-token'
    try:
        info = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise CredentialError('LoadCredential api-token is unavailable.') from exc
    if path.is_symlink() or not path.is_file() or info.st_size <= 0 or info.st_size > MAX_TOKEN_BYTES:
        raise CredentialError('LoadCredential api-token file is invalid.')
    if not _credential_mode_allowed(path, info, directory):
        raise CredentialError('LoadCredential api-token permissions are too broad.')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        descriptor = os.open(path, flags)
        try:
            raw = os.read(descriptor, MAX_TOKEN_BYTES + 1)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise CredentialError('LoadCredential api-token could not be read.') from exc
    if len(raw) > MAX_TOKEN_BYTES:
        raise CredentialError('LoadCredential api-token is too large.')
    try:
        token = raw.decode('utf-8').strip()
    except UnicodeDecodeError as exc:
        raise CredentialError('LoadCredential api-token is not UTF-8.') from exc
    if not 32 <= len(token) <= MAX_TOKEN_BYTES:
        raise CredentialError('LoadCredential api-token length is invalid.')
    return token


def site_codes():
    raw = os.environ.get('ALO_REPORT_SITE_CODES', '')
    values = [item.strip() for item in raw.split(',') if item.strip()]
    if not 1 <= len(values) <= 5 or len(set(values)) != len(values):
        raise ValueError('Configure one to five approved ALO_REPORT_SITE_CODES.')
    if any(not SITE_CODE_RE.fullmatch(value) for value in values):
        raise ValueError('ALO_REPORT_SITE_CODES contains an invalid site code.')
    return values


class ProjectClient:
    def __init__(self, base=None, token=None, transport=None):
        base = base or os.environ.get('ALO_PROJECT_API_BASE', 'http://127.0.0.1:8002')
        parsed = urlsplit(base)
        if (parsed.username or parsed.password or parsed.query or parsed.fragment or
                parsed.path not in ('', '/')):
            raise ValueError('API base must be an origin without credentials or paths.')
        if parsed.hostname not in LOOPBACK_HOSTS or parsed.scheme not in {'http', 'https'}:
            raise ValueError('Report API must use an HTTP(S) loopback origin.')
        self.base_url = base.rstrip('/')
        self.token = token if token is not None else read_api_token()
        if not self.token:
            raise CredentialError('Report API token is required.')
        self.http = httpx.Client(
            base_url=self.base_url,
            headers={'Authorization': 'Bearer ' + self.token},
            timeout=httpx.Timeout(45.0, connect=15.0),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def close(self):
        self.http.close()

    def request(self, method, path, **kwargs):
        if not isinstance(path, str) or not path.startswith('/api/v1/') or path.startswith('//'):
            raise ValueError('Only scoped project API paths are supported.')
        for attempt in range(3):
            try:
                response = self.http.request(method, path, **kwargs)
                if response.status_code >= 500 and attempt < 2:
                    time.sleep(0.5)
                    continue
                response.raise_for_status()
                return response
            except httpx.TransportError:
                if attempt == 2:
                    raise
                time.sleep(0.5)

    def get(self, path):
        return self.request('GET', path).json()

    def post(self, path, body):
        return self.request('POST', path, json=body).json()

    def file(self, site, file_id):
        canonical = str(UUID(file_id))
        return self.request('GET', f'/api/v1/sites/{quote(site, safe="")}/files/{canonical}').content

    def upload(self, site, file_id, data):
        canonical = str(UUID(file_id))
        query = urlencode({'file_id': canonical, 'filename': 'weekly-report.pdf', 'purpose': 'report'})
        return self.request(
            'POST', f'/api/v1/sites/{quote(site, safe="")}/files?{query}',
            content=data,
            headers={
                'Content-Type': 'application/octet-stream',
                'X-Content-SHA256': hashlib.sha256(data).hexdigest(),
            },
        ).json()


def validate_pdf(data, manifest, payload):
    reader = PdfReader(io.BytesIO(data), strict=True)
    pages = manifest['pages']
    if reader.is_encrypted or len(reader.pages) != len(pages) or not pages:
        raise ValueError('PDF page manifest mismatch')
    kinds = {page['kind'] for page in pages}
    if not {'cover', 'overview', 'schedule', 'status', 'daily_photos', 'extension_request'} <= kinds:
        raise ValueError('Required report section missing')
    detailed = {page['task_id'] for page in pages if page['kind'] == 'task_detail'}
    if detailed != {task['task_id'] for task in payload['tasks']}:
        raise ValueError('Task detail coverage mismatch')
    by_id = {task['task_id']: task for task in payload['tasks']}
    for page in pages:
        if page['kind'] in {'overlays', 'observations'} and by_id[page['task_id']]['source'] != 'vision':
            raise ValueError('Manager task leaked into analysis sections')
    if not all(page.extract_text().strip() for page in reader.pages):
        raise ValueError('Empty PDF page')
    return len(reader.pages)


def _validate_input(raw):
    if not isinstance(raw, dict):
        raise ValueError('Report input must be an object')
    payload = dict(raw)
    expected = payload.pop('input_digest', None)
    if not isinstance(expected, str) or not SHA256_RE.fullmatch(expected) or digest(payload) != expected:
        raise ValueError('Frozen input digest mismatch')
    if 'renderer_input_digest' in payload or 'material_digest' in payload:
        raise ValueError('Unsupported report contract or renderer version')
    versions = (payload.get('schema_version'), payload.get('template_version'), payload.get('generator_version'))
    if versions != (CONTRACT, TEMPLATE, GENERATOR):
        raise ValueError('Unsupported report contract or renderer version')
    manifest = payload.get('asset_manifest')
    if not isinstance(manifest, dict):
        raise ValueError('Report asset manifest is required')
    return payload, expected


def _input_digest_for_failure(raw):
    if isinstance(raw, dict):
        expected = raw.get('input_digest')
        if isinstance(expected, str) and SHA256_RE.fullmatch(expected):
            return expected
        return digest(raw)
    return digest({'invalid_input': type(raw).__name__})


def _render_ready_for_final(payload):
    """Respect the API's canonical readiness when no worker mode is supplied."""
    mode = payload.get('generation_mode')
    ready = payload.get('ready_for_final') is True
    if mode is None:
        return ready
    if mode == 'draft':
        return False
    if mode == 'final':
        return ready
    raise ValueError('Unsupported report generation mode')


def _safe_temp_root(temp_root):
    if temp_root is None:
        return None
    candidate = Path(temp_root)
    if candidate.exists() and candidate.is_symlink():
        raise ValueError('Report temp root must be a real directory.')
    root = candidate.resolve(strict=False)
    if root.exists() and not root.is_dir():
        raise ValueError('Report temp root must be a real directory.')
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Report temp root must be a real directory.')
    return root


def _render_in_subprocess(payload, paths, output_path, directory):
    """Run the real ReportLab renderer behind a hard twelve-minute boundary."""
    directory = Path(directory).resolve()
    input_path = directory / 'renderer-input.json'
    manifest_path = directory / 'renderer-manifest.json'
    for path in (input_path, output_path, manifest_path):
        if not Path(path).resolve().is_relative_to(directory):
            raise ValueError('Renderer paths must remain inside the job temp directory.')
    envelope = {'payload': payload, 'assets': {str(file_id): str(Path(path).resolve()) for file_id, path in paths.items()}}
    input_path.write_text(json.dumps(envelope, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    os.chmod(input_path, 0o600)
    command = [sys.executable, str(Path(__file__).with_name('report_renderer.py')),
               '--worker-input', str(input_path), '--worker-output', str(Path(output_path).resolve()),
               '--worker-manifest', str(manifest_path)]
    try:
        subprocess.run(command, cwd=str(Path(__file__).parent), timeout=RENDER_TIMEOUT_SECONDS,
                       check=True, capture_output=True, text=True)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('Report renderer exceeded the twelve-minute timeout.') from exc
    if not Path(output_path).is_file() or not manifest_path.is_file():
        raise ValueError('Report renderer did not produce a PDF and manifest.')
    return json.loads(manifest_path.read_text(encoding='utf-8'))


def _assert_deadline(started, deadline):
    if time.monotonic() - started >= deadline:
        raise TimeoutError('Report job exceeded the claim-safe deadline.')


def run_job(client, site, job, *, temp_root=None, deadline=CLAIM_DEADLINE_SECONDS):
    report_id = str(UUID(str(job['id'])))
    root = f'/api/v1/sites/{quote(site, safe="")}/report-jobs/{report_id}'
    claim_id = str(uuid4())
    client.post(root + '/claim', {'id': claim_id})
    started = time.monotonic()
    raw_input = None
    input_digest = None
    result_post_started = False
    try:
        raw_input = client.get(root + '/input')
        input_digest = _input_digest_for_failure(raw_input)
        payload, input_digest = _validate_input(raw_input)
        temp_root = _safe_temp_root(temp_root)
        with tempfile.TemporaryDirectory(prefix=f'alo-report-{report_id}-', dir=temp_root) as directory:
            directory = Path(directory)
            paths = {}
            total_bytes = 0
            for raw_id, metadata in sorted(payload['asset_manifest'].items()):
                file_id = str(UUID(str(raw_id)))
                if (not isinstance(metadata, dict) or
                        not SHA256_RE.fullmatch(str(metadata.get('sha256', '')))):
                    raise ValueError('Report asset manifest SHA-256 is invalid')
                size = metadata.get('size_bytes')
                if type(size) is not int or not 0 <= size <= MAX_ASSET_BYTES:
                    raise ValueError('Report asset size is invalid')
                total_bytes += size
                if total_bytes > MAX_ASSET_TOTAL_BYTES:
                    raise ValueError('Report asset total exceeds the configured limit')
                data = client.file(site, file_id)
                if len(data) != size or hashlib.sha256(data).hexdigest() != metadata['sha256']:
                    raise ValueError('Report asset integrity mismatch')
                path = directory / file_id
                path.write_bytes(data)
                os.chmod(path, 0o600)
                paths[file_id] = path
                _assert_deadline(started, deadline)
            render_input = {
                **payload,
                'input_digest': input_digest,
                'ready_for_final': _render_ready_for_final(payload),
            }
            output_path = directory / 'report.pdf'
            manifest = _render_in_subprocess(render_input, paths, output_path, directory)
            data = output_path.read_bytes()
            if len(data) > MAX_REPORT_BYTES:
                raise ValueError('Report PDF exceeds the configured size limit')
            page_count = validate_pdf(data, manifest, payload)
            _assert_deadline(started, deadline)
            file_id = str(uuid5(NAMESPACE_URL, 'alo-report:' + report_id + ':' + input_digest))
            uploaded = client.upload(site, file_id, data)
            if str(uploaded.get('id')) != file_id:
                raise ValueError('Uploaded report identity mismatch')
            # The current ReportResult contract intentionally accepts only the
            # result identity. Validation details stay local to this execution;
            # the frozen input digest and uploaded file SHA are server-backed.
            result_post_started = True
            result = client.post(root + '/result', {
                'claim_id': claim_id,
                'status': 'validated',
                'input_digest': input_digest,
                'report_file_id': file_id,
            })
            return {**result, 'page_count': page_count,
                    'pdf_sha256': hashlib.sha256(data).hexdigest()}
    except Exception as exc:
        if not result_post_started and input_digest:
            try:
                client.post(root + '/result', {
                    'claim_id': claim_id,
                    'status': 'failed',
                    'input_digest': input_digest,
                    'error': 'Report generation validation failed: ' + type(exc).__name__,
                })
            except Exception:
                pass
        raise


def tick(client, sites, *, temp_root=None):
    results = []
    for site in sites:
        path = f'/api/v1/sites/{quote(site, safe="")}/report-jobs?limit=20'
        try:
            jobs = client.get(path).get('items', [])
            if not isinstance(jobs, list):
                raise ValueError('Report job list is invalid')
        except Exception as exc:
            results.append({'site': site, 'status': 'worker_error', 'error_type': type(exc).__name__})
            continue
        for job in jobs:
            try:
                if not isinstance(job, dict):
                    raise ValueError('Report job is invalid')
                results.append(run_job(client, site, job, temp_root=temp_root))
            except Exception as exc:
                results.append({'site': site, 'report_id': str(job.get('id', '')) if isinstance(job, dict) else '',
                                'status': 'worker_error', 'error_type': type(exc).__name__})
    return results


def main():
    parser = argparse.ArgumentParser(description='API-only deterministic report worker.')
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    sites = site_codes()
    client = ProjectClient()
    try:
        while True:
            for result in tick(client, sites):
                print(json.dumps(result, ensure_ascii=False), flush=True)
            if args.once:
                break
            time.sleep(float(os.environ.get('ALO_REPORT_POLL_SECONDS', '60')))
    finally:
        client.close()


if __name__ == '__main__':
    main()
