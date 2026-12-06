"""Bounded official OxBlue original collection; never runs Vision inference.

Only safe codes and metadata leave this module. Session headers and signed image
URLs stay in memory; original bytes and real capture timestamps are immutable.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import ctypes
from datetime import date, datetime, time as day_time, timedelta, timezone
import errno
import hashlib
import http.client
from itertools import islice
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import ssl
import stat
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from oxblue_monitor import _PinnedHTTPS, _public_addresses
from project_photo_ingress import ProfileBlocked, _acquire_process_lock, load_config as load_ingress_config, parse_captured_at

MAX_BYTES = 20 * 1024**2
MAX_SPOOL_BYTES = 16 * 1024**3
MAX_PROFILES = 16
API_ROOT = 'https://api.oxblue.com/v1'
CAMERA_RE = re.compile(r'[0-9a-f]{32}')
NAME_RE = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}')
DEFAULT_TIMEZONE = 'America/Los_Angeles'
SITE_TIMEZONES = {DEFAULT_TIMEZONE, 'America/Denver', 'America/Chicago', 'America/New_York'}


class CollectorError(ValueError):
    """A stable code only: callers may safely log str(error)."""


def _error(code):
    raise CollectorError('OXBLUE_' + code) from None


def _credential(value):
    if not isinstance(value, dict) or set(value) != {'schema_version', 'session_token', 'app_id'} or value['schema_version'] != 1:
        _error('AUTH_REQUIRED')
    for key in ('session_token', 'app_id'):
        item = value[key]
        if not isinstance(item, str) or not 1 <= len(item) <= 8192 or any(ord(c) < 33 or ord(c) > 126 for c in item):
            _error('AUTH_REQUIRED')
    return value


def read_credential():
    root = os.environ.get('CREDENTIALS_DIRECTORY')
    if not root:
        _error('AUTH_REQUIRED')
    path = Path(root)/'source-session'
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size < 20_000:
            _error('AUTH_REQUIRED')
        if os.name != 'nt' and (stat.S_IMODE(info.st_mode) & 0o007 or stat.S_IMODE(info.st_mode) & 0o022):
            _error('AUTH_REQUIRED')
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        with os.fdopen(fd, 'rb') as stream:
            actual = os.fstat(stream.fileno())
            if (actual.st_ino, actual.st_dev) != (info.st_ino, info.st_dev):
                _error('AUTH_REQUIRED')
            raw = stream.read(20_000)
        return _credential(json.loads(raw))
    except (OSError, UnicodeError, ValueError, TypeError):
        _error('AUTH_REQUIRED')


def fetch_https(url, headers, *, max_bytes, timeout):
    """Verified public DNS pinned under TLS, no proxies/redirects, wall deadline."""
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {'api.oxblue.com', 'oxblue.com'} or parsed.port not in (None, 443):
        _error('SOURCE_CONFIG_INVALID')
    deadline = time.monotonic() + min(25, timeout)
    connection = _PinnedHTTPS(parsed.hostname, _public_addresses(parsed.hostname, deadline), deadline)
    watchdog = threading.Timer(max(.001, deadline-time.monotonic()), connection.abort)
    watchdog.daemon = True; watchdog.start()
    try:
        connection.request('GET', parsed.path + ('?' + parsed.query if parsed.query else ''), headers=headers)
        connection.transport.settimeout(connection.remaining())
        response = connection.getresponse()
        kind = response.getheader('Content-Type', '').split(';')[0].strip().lower()
        if response.status != 200:
            return response.status, kind, b''
        length = response.getheader('Content-Length')
        if (length is not None and (not length.isdecimal() or int(length) > max_bytes)) or response.getheader('Content-Encoding', 'identity').lower() != 'identity':
            _error('RESPONSE_INVALID')
        chunks, size = [], 0
        while True:
            connection.transport.settimeout(connection.remaining())
            chunk = response.read1(min(65536, max_bytes+1-size))
            if not chunk: break
            size += len(chunk)
            if size > max_bytes: _error('RESPONSE_INVALID')
            chunks.append(chunk)
        connection.remaining()
        return 200, kind, b''.join(chunks)
    finally:
        watchdog.cancel(); connection.close()


def _request(fetch, url, headers, limit):
    try:
        status, kind, body = fetch(url, headers, max_bytes=limit, timeout=20)
        if status != 200:
            _error({401:'AUTH_REQUIRED', 403:'FORBIDDEN'}.get(status,
                'REDIRECT' if 300 <= status < 400 else 'HTTP_ERROR'))
        if not isinstance(body, bytes) or not 0 < len(body) <= limit:
            _error('RESPONSE_INVALID')
        return kind, body
    except CollectorError: raise
    except (TimeoutError, socket.timeout): _error('TIMEOUT')
    except socket.gaierror: _error('DNS_ERROR')
    except ssl.SSLError: _error('TLS_ERROR')
    except (OSError, http.client.HTTPException): _error('CONNECTION_ERROR')


class OxBlueClient:
    def __init__(self, credential, *, fetch=fetch_https):
        value = _credential(credential)
        self.headers = {'Authorization':'Bearer ' + value['session_token'], 'X-APP-ID':value['app_id'],
            'Accept':'application/json', 'User-Agent':'Mozilla/5.0', 'Referer':'https://app.oxblue.com/'}
        self.fetch = fetch

    def _json(self, route):
        kind, raw = _request(self.fetch, API_ROOT + '/' + route, self.headers, 1024**2)
        try:
            if kind != 'application/json': _error('SOURCE_METADATA_INVALID')
            value = json.loads(raw)
            if not isinstance(value, dict): _error('SOURCE_METADATA_INVALID')
            return value
        except (ValueError, UnicodeError, RecursionError): _error('SOURCE_METADATA_INVALID')

    def camera(self, camera_id):
        if not CAMERA_RE.fullmatch(str(camera_id)): _error('SOURCE_CONFIG_INVALID')
        rows = self._json('cameras').get('cameras')
        if not isinstance(rows, list) or len(rows) > 10000: _error('SOURCE_METADATA_INVALID')
        matches = [row for row in rows if isinstance(row, dict) and row.get('id') == camera_id]
        if len(matches) != 1: _error('CAMERA_NOT_AVAILABLE')
        row = matches[0]
        if (type(row.get('isOnline')) is not bool or type(row.get('isArchiving')) is not bool
                or type(row.get('status')) is not int or row['status'] not in (0,1)):
            _error('SOURCE_METADATA_INVALID')
        return row

    def dates(self, camera_id):
        if not CAMERA_RE.fullmatch(str(camera_id)): _error('SOURCE_CONFIG_INVALID')
        values = self._json('cameras/' + camera_id + '/dates').get('dates')
        if not isinstance(values, list) or len(values) > 10000: _error('SOURCE_METADATA_INVALID')
        for value in values:
            try:
                if not re.fullmatch(r'\d{8}', str(value)): raise ValueError
                datetime.strptime(value, '%Y%m%d')
            except (ValueError, TypeError): _error('SOURCE_METADATA_INVALID')
        return set(values)

    def images(self, camera_id, day, capture=None):
        if not CAMERA_RE.fullmatch(str(camera_id)) or not re.fullmatch(r'\d{8}', str(day)):
            _error('SOURCE_CONFIG_INVALID')
        query = {'date':day}
        if capture is not None:
            if not re.fullmatch(r'\d{6}', str(capture)): _error('CAPTURE_TIME_INVALID')
            query['time'] = capture
        return self._json('cameras/' + camera_id + '/images?' + urlencode(query))

    def original(self, profile, day, capture, metadata):
        url = validate_original_metadata(profile, day, capture, metadata)
        kind, raw = _request(self.fetch, url, {'Accept':'image/jpeg', 'User-Agent':'Mozilla/5.0',
            'Referer':'https://app.oxblue.com/'}, MAX_BYTES)
        if kind != 'image/jpeg' or not raw.startswith(b'\xff\xd8\xff'):
            _error('NOT_IMAGE')
        return raw


def capture_instant(day, capture, zone):
    try:
        result = parse_captured_at(day+capture, {'capture_pattern':r'^(?P<captured_at>\d{14})$',
            'capture_format':'%Y%m%d%H%M%S', 'timezone':zone})
        return datetime.fromisoformat(result)
    except (ValueError, KeyError, TypeError): _error('CAPTURE_TIME_INVALID')


def validate_original_metadata(profile, day, capture, metadata):
    try:
        if (metadata.get('date') != day or metadata.get('time') != capture or
                metadata.get('dateTime') != day+capture): _error('CAPTURE_MISMATCH')
        capture_instant(day, capture, profile['timezone'])
        url = metadata['paths']['savePath']
        if not isinstance(url, str) or len(url) > 8192 or any(ord(c) < 33 or ord(c) > 126 for c in url):
            _error('SOURCE_URL_INVALID')
        parsed = urlsplit(url)
        pattern = '/pro/save_jpg/' + day + '/' + capture + '/' + profile['camera_id'] + r'/[a-f0-9]{20,64}/0\.jpg'
        query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        if (parsed.scheme != 'https' or parsed.hostname != 'oxblue.com' or parsed.port not in (None,443)
                or parsed.username is not None or parsed.password is not None or parsed.fragment
                or not re.fullmatch(pattern, parsed.path) or len(query) != 1 or query[0][0] != 'tkn'
                or not query[0][1] or len(query[0][1]) > 4096): _error('SOURCE_URL_INVALID')
        return url
    except CollectorError: raise
    except (KeyError, TypeError, ValueError, AttributeError): _error('SOURCE_URL_INVALID')


def _historical_bounds(zone, reference, range_start=None):
    last = datetime.combine(reference+timedelta(days=1), day_time.min, zone)
    if range_start is not None:
        first = datetime.combine(range_start, day_time.min, zone)
    else:
        first = (last.astimezone(timezone.utc)-timedelta(hours=24)).astimezone(zone)
    return first, last


def collection_window(*, as_of=None, start=None, end=None, now=None, timezone_name=DEFAULT_TIMEZONE):
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None: _error('CAPTURE_TIME_INVALID')
    zone = ZoneInfo(timezone_name); local = now.astimezone(zone)
    if (start is None) != (end is None): _error('RANGE_INVALID')
    if start is not None:
        if start > end or (end-start).days >= 31 or (as_of and end > as_of) or end >= local.date():
            _error('RANGE_INVALID')
        first, last = _historical_bounds(zone,end,start)
    elif as_of:
        if as_of >= local.date(): _error('RANGE_INVALID')
        first, last = _historical_bounds(zone,as_of)
    else:
        last = local.replace(minute=0, second=0, microsecond=0)
        if local.minute < 10: last = (last.astimezone(timezone.utc)-timedelta(hours=1)).astimezone(zone)
        first = (last.astimezone(timezone.utc)-timedelta(hours=24)).astimezone(zone)
    return {'mode':'historical_test' if as_of or start else 'live', 'start':first, 'end':last,
        'as_of':(end or as_of).isoformat() if as_of or end else None, 'range_start':start}


def _profile(profile):
    if not isinstance(profile, dict): _error('SOURCE_CONFIG_INVALID')
    for key, pattern in (('site_code',NAME_RE),('view_key',NAME_RE),('camera_id',CAMERA_RE)):
        value = profile.get(key)
        if not isinstance(value,str) or not pattern.fullmatch(value): _error('SOURCE_CONFIG_INVALID')
    zone = profile.get('timezone')
    if not isinstance(zone,str) or zone not in SITE_TIMEZONES or type(profile.get('enabled')) is not bool:
        _error('SOURCE_CONFIG_INVALID')
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError:
        _error('SOURCE_CONFIG_INVALID')
    prefix = profile.get('filename_prefix')
    if not isinstance(prefix, str) or not re.fullmatch(r'[A-Za-z0-9_,# -]{1,120}', prefix):
        _error('SOURCE_CONFIG_INVALID')
    return profile


def _validate_profiles(profiles):
    try:
        profiles = list(islice(profiles, MAX_PROFILES+1))
    except TypeError:
        _error('SOURCE_CONFIG_INVALID')
    if not 1 <= len(profiles) <= MAX_PROFILES: _error('SOURCE_CONFIG_INVALID')
    validated = [_profile(profile) for profile in profiles]
    enabled = [profile for profile in validated if profile['enabled']]
    for key in ('site_code','camera_id','filename_prefix'):
        if len({profile[key].casefold() for profile in enabled}) != len(enabled): _error('SOURCE_CONFIG_INVALID')
    return validated


def load_profiles(path):
    path = Path(path)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 64*1024: _error('SOURCE_CONFIG_INVALID')
        if os.name != 'nt' and (info.st_uid != 0 or info.st_mode & 0o022): _error('SOURCE_CONFIG_INVALID')
        data = json.loads(path.read_text(encoding='utf8'))
        profiles = data.get('profiles')
        if data.get('schema_version') != 1 or not isinstance(profiles, list):
            _error('SOURCE_CONFIG_INVALID')
        return _validate_profiles(profiles)
    except CollectorError: raise
    except (OSError, ValueError, TypeError, AttributeError): _error('SOURCE_CONFIG_INVALID')


def _directory(path):
    path = Path(path)
    if any(parent.is_symlink() for parent in (path, *path.parents)): _error('STORAGE_UNSAFE')
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.is_dir(): _error('STORAGE_UNSAFE')
    return path


def _rename_noreplace(source, target):
    if os.name == 'nt':
        os.rename(source,target)
        return
    if sys.platform != 'linux': _error('STORAGE_UNSAFE')
    try:
        rename = ctypes.CDLL(None,use_errno=True).renameat2
    except (AttributeError,OSError):
        _error('STORAGE_UNSAFE')
    rename.argtypes = (ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    rename.restype = ctypes.c_int
    at_fdcwd, rename_noreplace_flag = -100, 1  # Linux AT_FDCWD and RENAME_NOREPLACE
    if rename(at_fdcwd,os.fsencode(source),at_fdcwd,os.fsencode(target),rename_noreplace_flag) != 0:
        error = ctypes.get_errno()
        if error in (errno.ENOSYS,errno.EINVAL,errno.EOPNOTSUPP): _error('STORAGE_UNSAFE')
        raise OSError(error,os.strerror(error),target)


def _atomic(path, raw, *, immutable=False):
    if path.is_symlink(): _error('STORAGE_UNSAFE')
    if immutable and path.exists():
        _assert_same_bytes(path,raw)
        return
    fd, name = tempfile.mkstemp(prefix='.collector-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            os.chmod(name, 0o600); stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        if immutable:
            try:
                _rename_noreplace(name,path)
            except FileExistsError:
                _assert_same_bytes(path,raw)
        else:
            os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def _assert_same_bytes(path, raw):
    if path.is_symlink(): _error('STORAGE_UNSAFE')
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != len(raw) or path.read_bytes() != raw:
        _error('ORIGINAL_CONFLICT')


def inspect_original(raw):
    from photo_guard import process_photo_bytes
    if not os.environ.get('ALO_PHOTO_GUARD_SOCKET'): _error('GUARD_UNAVAILABLE')
    return process_photo_bytes(raw, expected_format='JPEG')


def _validate_receipt(metadata, profile, captured):
    try:
        sha = metadata['source_sha256']; stamp = captured.isoformat()
        if not re.fullmatch('[0-9a-f]{64}',str(sha)): _error('RECEIPT_INVALID')
        capture_name = captured.strftime('%Y%m%d-%H%M%S')
        filename = profile['filename_prefix']+capture_name+'.jpg'
        legacy = 'originals/'+profile['site_code']+'/'+profile['view_key']+'/'+capture_name+'_'+sha+'.jpg'
        if metadata['relative_path'] not in ('photos/'+filename,legacy): _error('RECEIPT_INVALID')
        expected = {'schema_version':1, 'site_code':profile['site_code'], 'camera_id':profile['camera_id'],
            'view_key':profile['view_key'], 'timezone':profile['timezone'], 'captured_at':stamp,
            'guard_validated':True, 'source':'official_oxblue_api', 'original_variant':'savePath/0.jpg',
            'registration_status':'not_registered',
            'receipt_id':str(uuid5(NAMESPACE_URL,'alo-oxblue-original:'+profile['site_code']+':'+profile['camera_id']+':'+stamp+':'+sha)),
            'relative_path':metadata['relative_path'], 'source_filename':filename}
        if any(metadata.get(key) != value for key,value in expected.items()): _error('RECEIPT_INVALID')
        if metadata['guard_validated'] is not True or type(metadata['schema_version']) is not int: _error('RECEIPT_INVALID')
        if (type(metadata['size_bytes']) is not int or not 0 < metadata['size_bytes'] <= MAX_BYTES
                or type(metadata['width']) is not int or type(metadata['height']) is not int
                or min(metadata['width'],metadata['height']) <= 0
                or metadata['width']*metadata['height'] > 25_000_000): _error('RECEIPT_INVALID')
        if set(metadata) != set(expected)|{'source_sha256','size_bytes','width','height','retrieved_at'}: _error('RECEIPT_INVALID')
        if datetime.fromisoformat(metadata['retrieved_at']).utcoffset() is None: _error('RECEIPT_INVALID')
    except CollectorError: raise
    except (ValueError, KeyError, TypeError, AttributeError): _error('RECEIPT_INVALID')
    return metadata


def _verify_stored_original(root, metadata):
    original = root/metadata['relative_path']
    if (any(path.is_symlink() for path in (original,*original.parents)) or not original.is_file()
            or original.stat().st_nlink != 1 or original.stat().st_size != metadata['size_bytes']
            or hashlib.sha256(original.read_bytes()).hexdigest() != metadata['source_sha256']): _error('ORIGINAL_CONFLICT')


def _receipt(connection, root, profile, captured, raw=None, *, inspect=inspect_original, min_free_bytes=1024**3):
    stamp = captured.isoformat(); camera = profile['camera_id']; site = profile['site_code']
    row = connection.execute('SELECT * FROM receipts WHERE site_code=? AND camera_id=? AND captured_at=?',
        (site,camera,stamp)).fetchone()
    if row:
        metadata = _validate_receipt(json.loads(row['metadata']),profile,captured)
        _verify_stored_original(root,metadata)
    else:
        if raw is None: return None
        try: guard = inspect(raw)
        except Exception as exc:
            _error('GUARD_UNAVAILABLE' if type(exc).__name__ in {'GuardUnavailable','RuntimeError'} else 'NOT_IMAGE')
        sha = hashlib.sha256(raw).hexdigest()
        if guard.get('format') != 'JPEG' or guard.get('sha256') != sha: _error('NOT_IMAGE')
        if shutil.disk_usage(root).free < min_free_bytes+len(raw): _error('STORAGE_FULL')
        filename = profile['filename_prefix']+captured.strftime('%Y%m%d-%H%M%S')+'.jpg'
        metadata = {'schema_version':1, 'receipt_id':str(uuid5(NAMESPACE_URL,'alo-oxblue-original:'+site+':'+camera+':'+stamp+':'+sha)),
            'site_code':site, 'camera_id':camera, 'view_key':profile['view_key'], 'timezone':profile['timezone'],
            'captured_at':stamp, 'source_sha256':sha, 'size_bytes':len(raw), 'width':guard['width'], 'height':guard['height'],
            'guard_validated':True, 'source':'official_oxblue_api', 'original_variant':'savePath/0.jpg',
            'relative_path':'photos/'+filename, 'source_filename':filename,
            'retrieved_at':datetime.now(timezone.utc).isoformat(), 'registration_status':'not_registered'}
        _validate_receipt(metadata,profile,captured)
        receipt_path = root/'receipts'/(metadata['receipt_id']+'.json')
        if receipt_path.exists() or receipt_path.is_symlink():
            if (receipt_path.is_symlink() or not receipt_path.is_file() or receipt_path.stat().st_size > 16384
                    or receipt_path.stat().st_nlink != 1): _error('RECEIPT_INVALID')
            previous = _validate_receipt(json.loads(receipt_path.read_text(encoding='utf8')),profile,captured)
            if any(previous[key] != value for key,value in metadata.items() if key not in {'retrieved_at','relative_path'}):
                _error('ORIGINAL_CONFLICT')
            _verify_stored_original(root,previous)
            metadata = previous
        else:
            _atomic(_directory(root/'photos')/filename,raw,immutable=True)
    safe = json.dumps(metadata, sort_keys=True, separators=(',',':')).encode()
    _atomic(root/'receipts'/(metadata['receipt_id']+'.json'), safe, immutable=True)
    connection.execute('INSERT OR IGNORE INTO receipts(site_code,camera_id,captured_at,metadata) VALUES (?,?,?,?)',
        (site,camera,stamp,safe.decode()))
    connection.commit()
    return metadata


def _require_live_route(ingress_profiles, profile, filename, captured):
    matches = []
    for route in ingress_profiles:
        if not route.get('enabled'): continue
        try:
            parsed = parse_captured_at(filename,route)
        except (KeyError,TypeError,ValueError):
            continue
        matches.append((route,parsed))
    if not matches: _error('VISION_PROFILE_NOT_CONFIGURED')
    if len(matches) != 1: _error('SOURCE_CONFIG_INVALID')
    route,parsed = matches[0]
    if (any(route.get(key) != profile[key] for key in ('site_code','view_key','timezone'))
            or any(route.get(key) is not True for key in ('enabled','time_source_confirmed','view_confirmed'))
            or parsed != captured.isoformat()): _error('SOURCE_CONFIG_INVALID')


def _publish_live(inbox_root, profile, filename, raw):
    inbox = _directory(inbox_root)
    routed = inbox/profile['site_code']/profile['view_key']/filename
    if any(path.is_symlink() for path in (routed,*routed.parents)): _error('STORAGE_UNSAFE')
    drop = inbox/filename
    if routed.exists():
        _assert_same_bytes(routed,raw)
        if drop.exists() or drop.is_symlink(): _assert_same_bytes(drop,raw)
    else:
        _atomic(drop,raw,immutable=True)


def collect_once(profiles, client, *, state_root, window, inspect=inspect_original,
                 min_free_bytes=1024**3, inbox_root=None, ingress_profiles=None, max_seconds=600):
    profiles = _validate_profiles(profiles)
    publish_live = inbox_root and window['mode'] == 'live'
    routes = tuple(ingress_profiles or ()) if publish_live else ()
    root = _directory(state_root); _directory(root/'receipts')
    if (root/'collector.lock').is_symlink() or (root/'receipts.sqlite3').is_symlink(): _error('STORAGE_UNSAFE')
    with _acquire_process_lock(root/'collector.lock'), closing(sqlite3.connect(root/'receipts.sqlite3',timeout=2)) as connection:
        os.chmod(root/'receipts.sqlite3', 0o600)
        connection.row_factory = sqlite3.Row
        connection.execute('CREATE TABLE IF NOT EXISTS receipts(site_code TEXT,camera_id TEXT,captured_at TEXT,metadata TEXT NOT NULL,PRIMARY KEY(site_code,camera_id,captured_at))')
        connection.commit()
        deadline = time.monotonic()+min(3600,max_seconds)
        checked = datetime.now(timezone.utc).isoformat()
        state = {'schema_version':1, 'checked_at':checked, 'sites':{}}
        total = sum(path.stat().st_size for path in root.rglob('*') if path.is_file() and not path.is_symlink())
        for profile in profiles:
            if not profile['enabled']: continue
            site = profile['site_code']; zone = ZoneInfo(profile['timezone'])
            if window['mode'] == 'historical_test':
                start,end = _historical_bounds(zone,date.fromisoformat(window['as_of']),window.get('range_start'))
            else:
                start,end = window['start'],window['end']
            start,end = start.astimezone(timezone.utc),end.astimezone(timezone.utc)
            item = {key:profile[key] for key in ('site_code','camera_id','view_key','timezone')}
            item.update(mode=window['mode'], guard_validated=False, source_hours=[], codes=[],
                source_connection={'state':'error','code':'OXBLUE_SOURCE_NOT_CONFIGURED','checked_at':checked})
            if window['as_of']: item['historical_as_of'] = window['as_of']
            state['sites'][site] = item
            successful = []
            try:
                camera = client.camera(profile['camera_id']); dates = client.dates(profile['camera_id'])
                item['source_connection'].update(is_online=camera['isOnline'],is_archiving=camera['isArchiving'],source_status=camera['status'])
                first_hash = {}
                for row in connection.execute('SELECT captured_at,metadata FROM receipts WHERE site_code=? AND camera_id=? ORDER BY captured_at',
                        (site,profile['camera_id'])):
                    old = _validate_receipt(json.loads(row['metadata']),profile,datetime.fromisoformat(row['captured_at']))
                    first_hash.setdefault(old['source_sha256'], datetime.fromisoformat(row['captured_at']))
                cursor = start.astimezone(zone).date()
                last = (end-timedelta(microseconds=1)).astimezone(zone).date()
                while cursor <= last:
                    if time.monotonic() >= deadline: _error('COLLECTION_DEADLINE')
                    day = cursor.strftime('%Y%m%d'); cursor += timedelta(days=1)
                    if day not in dates: continue
                    response = client.images(profile['camera_id'],day)
                    times = response.get('times')
                    if not isinstance(times, list) or len(times) > 8640: _error('SOURCE_METADATA_INVALID')
                    selected = {}
                    for value in times:
                        try:
                            captured = capture_instant(day,value,profile['timezone'])
                        except CollectorError as exc:
                            item['codes'].append(str(exc))
                            continue
                        instant = captured.astimezone(timezone.utc)
                        if start <= instant < end:
                            hour = instant.replace(minute=0,second=0,microsecond=0)
                            if hour not in selected or captured > selected[hour]: selected[hour] = captured
                    for captured in sorted(selected.values()):
                        if time.monotonic() >= deadline: _error('COLLECTION_DEADLINE')
                        try:
                            metadata = _receipt(connection,root,profile,captured)
                            if metadata is None:
                                response = client.images(profile['camera_id'],day,captured.strftime('%H%M%S'))
                                raw = client.original(profile,day,captured.strftime('%H%M%S'),response)
                                if total+len(raw) > MAX_SPOOL_BYTES: _error('STORAGE_FULL')
                                metadata = _receipt(connection,root,profile,captured,raw,inspect=inspect,min_free_bytes=min_free_bytes)
                                total += len(raw)
                            sha = metadata['source_sha256']
                            if sha in first_hash and first_hash[sha] < captured:
                                if first_hash[sha].replace(minute=0,second=0,microsecond=0) != captured.replace(minute=0,second=0,microsecond=0):
                                    item['codes'].append('OXBLUE_REPEATED_IMAGE')
                                    continue
                            first_hash[sha] = min(first_hash.get(sha,captured), captured)
                            successful.append(captured)
                            if publish_live:
                                filename = metadata['source_filename']
                                _require_live_route(routes,profile,filename,captured)
                                _publish_live(inbox_root,profile,filename,(root/metadata['relative_path']).read_bytes())
                        except CollectorError as exc:
                            item['codes'].append(str(exc))
                            if str(exc) in {'OXBLUE_AUTH_REQUIRED','OXBLUE_FORBIDDEN','OXBLUE_GUARD_UNAVAILABLE',
                                    'OXBLUE_STORAGE_FULL','OXBLUE_COLLECTION_DEADLINE'}:
                                raise
                errors = [code for code in item['codes'] if code not in {'OXBLUE_MISSING_HOURLY_PHOTO','OXBLUE_REPEATED_IMAGE'}]
                if errors:
                    item['source_connection'].update(state='error',code=errors[0])
                elif window['mode']=='historical_test':
                    item['source_connection'].update(state='historical_test',code='OXBLUE_HISTORICAL_TEST')
                elif not camera['isArchiving']:
                    item['source_connection'].update(state='error',code='OXBLUE_ARCHIVE_NOT_SUPPORTED')
                elif not camera['isOnline'] or camera['status'] != 1:
                    item['source_connection'].update(state='error',code='OXBLUE_SOURCE_OFFLINE')
                elif not successful or max(successful).astimezone(timezone.utc) < end-timedelta(hours=1):
                    item['source_connection'].update(state='error',code='OXBLUE_STALE_CAPTURE')
                else:
                    item['source_connection'].update(state='image_access_ok',code='OXBLUE_IMAGE_ACCESS_OK')
            except Exception as exc:
                code = str(exc) if isinstance(exc,CollectorError) else 'OXBLUE_COLLECTION_FAILED'
                item['source_connection'].update(state='error',code=code)
            recent_start = end-timedelta(hours=24)
            item['source_hours'] = sorted({value.replace(minute=0,second=0,microsecond=0).isoformat()
                for value in successful if value.astimezone(timezone.utc) >= recent_start})
            item['guard_validated'] = bool(successful)
            if successful: item['source_connection']['captured_at'] = max(successful).isoformat()
            if len(item['source_hours']) < 24: item['codes'].append('OXBLUE_MISSING_HOURLY_PHOTO')
            if item['source_connection']['state']=='error': item['codes'].append(item['source_connection']['code'])
            item['codes'] = list(dict.fromkeys(item['codes']))
        _atomic(root/'health.json',json.dumps(state,sort_keys=True).encode())
        return state


def main():
    parser = argparse.ArgumentParser(description='One bounded official OxBlue original collection; no inference.')
    parser.add_argument('--config',default='/etc/alo-vision/oxblue-collector.json')
    parser.add_argument('--state-root',default='/var/lib/alo-vision/collector')
    parser.add_argument('--inbox-root',help='Live mode only: publish verified original at the flat ingress inbox root')
    parser.add_argument('--ingress-config',default='/etc/alo-vision/ingress.json',help='Approved routing profiles for the live inbox')
    parser.add_argument('--as-of',type=date.fromisoformat)
    parser.add_argument('--start',type=date.fromisoformat)
    parser.add_argument('--end',type=date.fromisoformat)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        profiles = load_profiles(args.config)
        window = collection_window(as_of=args.as_of,start=args.start,end=args.end)
        ingress_profiles = None
        if args.inbox_root and window['mode'] == 'live':
            try:
                ingress_profiles = load_ingress_config(args.ingress_config)
            except (OSError,ProfileBlocked):
                _error('SOURCE_CONFIG_INVALID')
        state = collect_once(profiles,OxBlueClient(read_credential()),state_root=args.state_root,
            window=window,inbox_root=args.inbox_root,ingress_profiles=ingress_profiles)
        failed = any(row['source_connection']['state']=='error' for row in state['sites'].values())
        partial = not state['sites'] or any(row['codes'] for row in state['sites'].values())
        print(json.dumps({'code':'OXBLUE_COLLECTION_FAILED' if failed else 'OXBLUE_COLLECTION_PARTIAL' if partial else 'OXBLUE_COLLECTION_COMPLETE',
            'mode':window['mode'],'sites':len(state['sites'])}))
        return 1 if failed else 2 if partial else 0
    except Exception as exc:
        print(json.dumps({'code':str(exc) if isinstance(exc,CollectorError) else 'OXBLUE_COLLECTION_FAILED'}))
        return 1


if __name__=='__main__':
    raise SystemExit(main())
