"""No Pillow imports here: raw bytes cross a Unix socket to the isolated guard.

POST /inspect?expected_format=JPEG&normalize=1 or mode=preview; raw bounded
bytes in, metadata JSON out (jpeg_base64 only for normalize/preview). A decoder
child is allowed without the service ONLY with ALO_PHOTO_GUARD_DEV_CHILD=1.
mode=quality returns the existing surface selection metrics under 'quality'.
"""
import base64
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlencode

MAX_BYTES = 20 * 1024**2
CHILD_TIMEOUT_SECONDS = 6
SOCKET_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 28 * 1024**2 + 4096


class PhotoRejected(ValueError):
    pass


class GuardUnavailable(RuntimeError):
    pass


def _read_output(path, limit):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError('invalid output file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as stream:
        actual = os.fstat(stream.fileno())
        if (not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1 or
                actual.st_ino != before.st_ino or actual.st_dev != before.st_dev or
                not 0 < actual.st_size <= limit):
            raise ValueError('invalid output file')
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('oversize output')
    return data


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost', timeout=SOCKET_TIMEOUT_SECONDS)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        try:
            self.sock.connect(self.path)
        except BaseException:
            self.sock.close()
            raise


def run_child(source, expected_format=None, mode='inspect', job_root=None):
    """Guard-service adapter; only trusted, private job paths reach the worker."""
    with tempfile.TemporaryDirectory(dir=job_root, prefix='decode-') as job:
        job = Path(job)
        incoming, metadata, jpeg = job / 'input', job / 'result.json', job / 'clean.jpg'
        incoming.write_bytes(source)
        env = {'LANG': 'C.UTF-8', 'TZ': 'UTC'}
        if os.environ.get('ALO_PHOTO_GUARD_DEV_CHILD') == '1':
            env['ALO_PHOTO_GUARD_DEV_CHILD'] = '1'
        if sys.platform == 'win32':
            env['SystemRoot'] = os.environ.get('SystemRoot', r'C:\Windows')
        try:
            completed = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('photo_guard_worker.py')),
                str(incoming), str(metadata), str(jpeg), expected_format or '', mode],
                cwd=job, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=CHILD_TIMEOUT_SECONDS,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        except (subprocess.TimeoutExpired, OSError) as exc:
            raise GuardUnavailable('Photo inspection did not complete.') from exc
        if completed.returncode == 2:
            raise PhotoRejected('Unsupported, damaged, oversized or multi-frame photo.')
        if completed.returncode != 0:
            raise GuardUnavailable('Photo inspection worker failed.')
        try:
            result = json.loads(_read_output(metadata, 4096))
            if mode in {'normalize', 'preview'}:
                result['jpeg_bytes'] = _read_output(jpeg, MAX_BYTES)
            return _validate_result(result, source, mode)
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            raise GuardUnavailable('Invalid photo inspection result.') from exc


def _validate_result(result, source, mode):
    if (result['format'] not in {'JPEG', 'PNG', 'WEBP'} or
            type(result['width']) is not int or type(result['height']) is not int or
            result['width'] <= 0 or result['height'] <= 0 or
            result['width'] * result['height'] > 25_000_000 or
            type(result['elapsed_ms']) not in {int, float} or
            not math.isfinite(result['elapsed_ms']) or result['elapsed_ms'] < 0 or
            result['sha256'] != hashlib.sha256(source).hexdigest()):
        raise ValueError('invalid metadata')
    if mode in {'normalize', 'preview'} and not result['jpeg_bytes'].startswith(b'\xff\xd8'):
        raise ValueError('invalid JPEG result')
    keys = ['format', 'width', 'height', 'elapsed_ms', 'sha256']
    if mode in {'normalize', 'preview'}:
        keys.append('jpeg_bytes')
    if mode == 'quality':
        quality = result['quality']
        for key, minimum, maximum in [('mean_input_luma', 0, 255),
                ('sharpness_score', 0, 1040400), ('extreme_luma_fraction', 0, 1)]:
            value = quality[key]
            if type(value) not in {float, int} or not math.isfinite(value) or not minimum <= value <= maximum:
                raise ValueError('invalid quality result')
        if (quality['algorithm'] != 'grayscale_laplacian_variance_v1' or
                quality['sample_max_side'] != 512 or quality['sharpness_threshold'] != 100.0 or
                quality['mean_luma_threshold'] != [40.0, 220.0] or
                quality['extreme_luma_cutoffs'] != [16, 245] or
                quality['extreme_luma_max_fraction'] != 0.20 or quality['reasons'] != []):
            raise ValueError('invalid quality policy')
        keys.append('quality')
    return {key: result[key] for key in keys}


def _inspect(path, expected_format=None, mode='inspect'):
    try:
        with Path(path).open('rb') as stream:
            source = stream.read(MAX_BYTES + 1)
    except OSError as exc:
        raise PhotoRejected('Photo could not be read.') from exc
    return _inspect_source(source, expected_format, mode)


def _inspect_source(source, expected_format=None, mode='inspect'):
    if expected_format not in {None, 'JPEG', 'PNG', 'WEBP'}:
        raise PhotoRejected('Unsupported expected image format.')
    if not isinstance(source, bytes) or not 0 < len(source) <= MAX_BYTES:
        raise PhotoRejected('Photo must be nonempty and at most 20 MiB.')
    endpoint = os.environ.get('ALO_PHOTO_GUARD_SOCKET')
    if endpoint:
        connection = None
        try:
            connection = _UnixConnection(endpoint)
            query = urlencode(dict(expected_format=expected_format or '', mode=mode))
            connection.request('POST', '/inspect?' + query, source,
                {'Content-Type': 'application/octet-stream'})
            response = connection.getresponse()
            if response.status == 422:
                raise PhotoRejected('Unsupported, damaged, oversized or multi-frame photo.')
            if response.status != 200:
                raise GuardUnavailable('Photo inspection service unavailable.')
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError('oversize response')
            result = json.loads(raw)
            if mode in {'normalize', 'preview'}:
                result['jpeg_bytes'] = base64.b64decode(result.pop('jpeg_base64'), validate=True)
                if len(result['jpeg_bytes']) > MAX_BYTES:
                    raise ValueError('oversize JPEG')
            result = _validate_result(result, source, mode)
            if expected_format and result['format'] != expected_format:
                raise ValueError('format mismatch')
            return result
        except PhotoRejected:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, http.client.HTTPException) as exc:
            raise GuardUnavailable('Photo inspection service unavailable.') from exc
        finally:
            if connection:
                connection.close()
    if (os.environ.get('ALO_PHOTO_GUARD_REQUIRED') != '1' and
            os.environ.get('ALO_PHOTO_GUARD_DEV_CHILD') == '1'):
        return run_child(source, expected_format, mode)
    raise GuardUnavailable('Photo inspection service is required.')


def process_photo(path, expected_format=None, normalize=False):
    return _inspect(path, expected_format, 'normalize' if normalize else 'inspect')


def preview_photo(path):
    return _inspect(path, mode='preview')['jpeg_bytes']


def process_photo_bytes(source, expected_format=None, quality=False):
    return _inspect_source(source, expected_format, 'quality' if quality else 'inspect')
