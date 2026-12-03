"""Small authenticated client for the delivered ROI-free Vision service.

The service owns model loading and returns the original JSON contract.  This
client intentionally keeps the response bytes alongside the decoded object so
the backend can store an exact, auditable result rather than a re-serialized
approximation.
"""
from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import stat
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_RESULT_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 10 * 1024 * 1024
MAX_ARTIFACT_TOTAL_BYTES = 20 * 1024 * 1024
MAX_ARTIFACT_COUNT = 16
_INFERENCE_ID_RE = re.compile(r'^[0-9a-f]{32}$')
_ARTIFACT_ALLOWLIST = {
    'preview': 'preview.jpg',
    'semantic_mask': 'semantic_mask.png',
    'state_mask': 'state_mask.png',
    'image_content_mask': 'image_content_mask.png',
    'wall_surface_mask': 'wall_surface_mask.png',
    'ceiling_surface_mask': 'ceiling_surface_mask.png',
    'floor_surface_mask': 'floor_surface_mask.png',
    'wall_installation_overlay': 'wall_installation_overlay.png',
    'ceiling_installation_overlay': 'ceiling_installation_overlay.png',
    'floor_installation_overlay': 'floor_installation_overlay.png',
    'surfaces_overlay': 'surfaces_overlay.png',
    'installation_overlay': 'installation_overlay.png',
}
_ARTIFACT_SKIP = {'result': 'result.json', 'state_confidence': 'state_confidence.npy'}


class RuntimeAPIError(RuntimeError):
    def __init__(self, status: int, message: str = 'Vision runtime request failed', *, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class RuntimeBusyError(RuntimeAPIError):
    pass


class RuntimeArtifactError(ValueError):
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


@dataclass(frozen=True)
class RuntimeInference:
    status: int
    raw_bytes: bytes
    result: dict


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_runtime_api_key(directory: str | os.PathLike[str]) -> str:
    """Read only the model-service key, never the Project API token."""
    path = Path(directory) / 'runtime-api-key'
    try:
        info = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise ValueError('Vision runtime credential is unavailable.') from exc
    if path.is_symlink() or not path.is_file():
        raise ValueError('Vision runtime credential is invalid.')
    if not _credential_mode_allowed(path, info, directory):
        raise ValueError('Vision runtime credential permissions are too broad.')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        descriptor = os.open(path, flags)
        try:
            value = os.read(descriptor, 513).decode('utf-8').strip()
        finally:
            os.close(descriptor)
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError('Vision runtime credential could not be read.') from exc
    if not 24 <= len(value) <= 512:
        raise ValueError('Vision runtime credential length is invalid.')
    return value


class SurfaceRuntimeClient:
    def __init__(self, base_url: str, api_key: str, *, opener=None, timeout: int = 120):
        parts = urlsplit(base_url)
        loopback = parts.hostname in {'127.0.0.1', 'localhost', '::1'}
        if parts.scheme != 'https' and not (parts.scheme == 'http' and loopback):
            raise ValueError('Vision runtime must use loopback HTTP or verified HTTPS.')
        if parts.username or parts.password or parts.query or parts.fragment or not parts.hostname:
            raise ValueError('Vision runtime base URL contains unsupported URL parts.')
        if not isinstance(api_key, str) or not api_key:
            raise ValueError('Vision runtime API key is required.')
        if timeout <= 0:
            raise ValueError('Vision runtime timeout must be positive.')
        self.base_url = base_url.rstrip('/')
        self.origin = (parts.scheme, parts.hostname,
                       parts.port or (443 if parts.scheme == 'https' else 80))
        self.api_key = api_key
        self.timeout = timeout
        self.opener = opener or build_opener(ProxyHandler({}), _NoRedirect())

    def _url(self, path: str) -> str:
        if not isinstance(path, str) or not path.startswith('/') or path.startswith('//'):
            raise ValueError('Vision runtime route must be a local absolute path.')
        return self.base_url + path

    @staticmethod
    def _retry_after(headers):
        try:
            value = int(headers.get('Retry-After', ''))
        except (TypeError, ValueError):
            return None
        return value if value >= 0 else None

    def _read_response(self, response, *, max_bytes=MAX_RESULT_BYTES):
        content_length = response.headers.get('Content-Length')
        try:
            too_large = content_length is not None and int(content_length) > max_bytes
        except (TypeError, ValueError):
            too_large = True
        if too_large:
            raise RuntimeAPIError(413, 'Vision runtime response exceeds the configured size limit.')
        data = response.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise RuntimeAPIError(413, 'Vision runtime response exceeds the configured size limit.')
        return data

    def _request(self, request: Request, *, max_bytes=MAX_RESULT_BYTES):
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return response.status, self._read_response(response, max_bytes=max_bytes)
        except HTTPError as exc:
            retry_after = self._retry_after(exc.headers)
            if exc.code == 429:
                raise RuntimeBusyError(exc.code, 'Vision runtime is busy.', retry_after=retry_after) from None
            raise RuntimeAPIError(exc.code, 'Vision runtime returned an HTTP error.',
                                  retry_after=retry_after) from None
        except URLError as exc:
            raise ConnectionError('Vision runtime network request failed.') from exc

    def _get_json(self, path: str):
        request = Request(self._url(path), method='GET', headers={
            'X-API-Key': self.api_key,
            'Accept': 'application/json',
        })
        status, data = self._request(request)
        if status != 200:
            raise RuntimeAPIError(status)
        try:
            return json.loads(data.decode('utf-8'))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeAPIError(status, 'Vision runtime returned invalid JSON.') from exc

    def healthz(self):
        return self._get_json('/healthz')

    def readyz(self):
        return self._get_json('/readyz')

    def model(self):
        return self._get_json('/v1/model')

    def infer(self, photo_bytes: bytes, *, reference_id: str, filename: str = 'photo.jpg',
              content_type: str | None = None) -> RuntimeInference:
        if not isinstance(photo_bytes, bytes) or not 0 < len(photo_bytes) <= MAX_PHOTO_BYTES:
            raise ValueError('Vision runtime photo bytes are empty or too large.')
        if not isinstance(reference_id, str) or not 1 <= len(reference_id) <= 128:
            raise ValueError('Vision runtime reference_id must be 1 to 128 characters.')
        if not isinstance(filename, str) or not filename:
            filename = 'photo.jpg'
        filename = filename.replace('"', '_').replace('\r', '_').replace('\n', '_')
        filename = filename.replace('\\', '/').split('/')[-1] or 'photo.jpg'
        content_type = content_type or mimetypes.guess_type(filename)[0] or 'application/octet-stream'
        boundary = 'aloha-' + secrets.token_hex(16)
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="reference_id"\r\n\r\n'
            f'{reference_id}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f'Content-Type: {content_type}\r\n\r\n'
        ).encode('utf-8') + photo_bytes + f'\r\n--{boundary}--\r\n'.encode('ascii')
        request = Request(self._url('/v1/infer'), data=body, method='POST', headers={
            'X-API-Key': self.api_key,
            'Accept': 'application/json',
            'Content-Type': f'multipart/form-data; boundary={boundary}',
            'X-Source-SHA256': hashlib.sha256(photo_bytes).hexdigest(),
        })
        status, raw_bytes = self._request(request)
        if status != 200:
            raise RuntimeAPIError(status)
        try:
            result = json.loads(raw_bytes.decode('utf-8'))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeAPIError(status, 'Vision runtime returned invalid JSON.') from exc
        if not isinstance(result, dict):
            raise RuntimeAPIError(status, 'Vision runtime returned a non-object result.')
        return RuntimeInference(status=status, raw_bytes=raw_bytes, result=result)

    @staticmethod
    def _artifact_identity(metadata, inference_id):
        if not isinstance(metadata, dict):
            raise RuntimeArtifactError('artifact_metadata_invalid')
        artifact_key = metadata.get('artifact_key', metadata.get('key'))
        filename = metadata.get('filename')
        if not isinstance(artifact_key, str) or not isinstance(filename, str):
            raise RuntimeArtifactError('artifact_metadata_invalid')
        expected_filename = _ARTIFACT_ALLOWLIST.get(artifact_key) or _ARTIFACT_SKIP.get(artifact_key)
        if expected_filename is None:
            raise RuntimeArtifactError('artifact_key_not_allowed')
        if filename != expected_filename or '/' in filename or '\\' in filename or filename in {'.', '..'}:
            raise RuntimeArtifactError('artifact_filename_not_allowed')
        expected_path = f'/v1/results/{inference_id}/files/{filename}'
        supplied_url = metadata.get('url')
        if supplied_url is not None:
            if not isinstance(supplied_url, str):
                raise RuntimeArtifactError('artifact_url_not_allowed')
            parts = urlsplit(supplied_url)
            if (parts.scheme or parts.netloc or parts.query or parts.fragment
                    or parts.path != expected_path or '\\' in parts.path):
                raise RuntimeArtifactError('artifact_url_not_allowed')
        return artifact_key, filename, expected_filename in _ARTIFACT_SKIP.values()

    def download_artifacts(self, inference_id: str, metadata) -> list[dict]:
        if not isinstance(inference_id, str) or not _INFERENCE_ID_RE.fullmatch(inference_id):
            raise RuntimeArtifactError('inference_id_invalid')
        if not isinstance(metadata, list):
            raise RuntimeArtifactError('artifact_metadata_invalid')
        records = []
        total_bytes = 0
        downloaded_count = 0
        seen = set()
        for item in metadata:
            artifact_key, filename, skip = self._artifact_identity(item, inference_id)
            if skip:
                continue
            if artifact_key in seen or downloaded_count >= MAX_ARTIFACT_COUNT:
                raise RuntimeArtifactError('artifact_count_exceeded')
            seen.add(artifact_key)
            path = f'/v1/results/{inference_id}/files/{filename}'
            request = Request(self._url(path), method='GET', headers={
                'X-API-Key': self.api_key,
                'Accept': 'image/png, image/jpeg, application/octet-stream',
            })
            try:
                status, data = self._request(request, max_bytes=MAX_ARTIFACT_BYTES)
            except RuntimeAPIError as exc:
                if exc.status == 413:
                    raise RuntimeArtifactError('artifact_too_large') from None
                raise
            if status != 200:
                raise RuntimeAPIError(status, 'Vision runtime artifact request failed.')
            if not data:
                raise RuntimeArtifactError('artifact_empty')
            if len(data) > MAX_ARTIFACT_BYTES:
                raise RuntimeArtifactError('artifact_too_large')
            if total_bytes + len(data) > MAX_ARTIFACT_TOTAL_BYTES:
                raise RuntimeArtifactError('artifact_total_too_large')
            total_bytes += len(data)
            downloaded_count += 1
            records.append({
                'artifact_key': artifact_key,
                'filename': filename,
                'size_bytes': len(data),
                'sha256': hashlib.sha256(data).hexdigest(),
                'bytes_base64': base64.b64encode(data).decode('ascii'),
            })
        return records
