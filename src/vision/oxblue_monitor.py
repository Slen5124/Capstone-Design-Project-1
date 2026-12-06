"""Read-only OxBlue diagnostics; neither an inbox watcher nor a source collector.

Root-owned ingress profiles bind registration receipts to a camera mapping.
Approved collector profiles also report source coverage for cameras without an
ingress mapping. Source URLs/credentials and raw ledger details stay private.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import http.client
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import socket
import sqlite3
import ssl
import stat
import tempfile
import threading
import time
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

MAX_BYTES = 20 * 1024 * 1024
PROBE_TIMEOUT = 5
COLLECTOR_MAX_AGE_SECONDS = 5400  # hourly collector plus its 600-second runtime and closing grace
MAX_ROWS = 10000
DEFAULT_STATE = '/var/lib/alo-vision/health/oxblue.json'
SOURCE_CODES = frozenset('OXBLUE_' + name for name in (
    'AUTH_REQUIRED', 'FORBIDDEN', 'HTTP_ERROR', 'NOT_IMAGE', 'REDIRECT', 'TIMEOUT',
    'DNS_ERROR', 'TLS_ERROR', 'CONNECTION_ERROR', 'GUARD_UNAVAILABLE',
    'IMAGE_ACCESS_OK', 'SOURCE_ARCHIVED', 'ARCHIVE_NOT_SUPPORTED', 'SOURCE_OFFLINE', 'HISTORICAL_TEST',
    'SOURCE_NOT_CONFIGURED', 'SOURCE_CONFIG_INVALID', 'STALE_CAPTURE',
    'RESPONSE_INVALID', 'SOURCE_METADATA_INVALID', 'CAMERA_NOT_AVAILABLE',
    'CAPTURE_TIME_INVALID', 'CAPTURE_MISMATCH', 'SOURCE_URL_INVALID', 'RANGE_INVALID',
    'STORAGE_UNSAFE', 'ORIGINAL_CONFLICT', 'STORAGE_FULL', 'COLLECTION_DEADLINE',
    'COLLECTION_FAILED', 'MISSING_HOURLY_PHOTO', 'REPEATED_IMAGE',
    'RECEIPT_INVALID', 'CAPTURE_NOT_AVAILABLE', 'VISION_PROFILE_NOT_CONFIGURED'))


class ProbeError(ValueError):
    """Only the stable code, never an underlying exception, crosses this boundary."""


def _date(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError('timezone_required')
    return parsed.astimezone(timezone.utc)


def completed_hours(now, zone_name):
    """24 elapsed hours, closing each local hour only after ten minutes' grace."""
    zone = ZoneInfo(zone_name)
    local = now.astimezone(zone)
    boundary = local.replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    if local.minute < 10:
        boundary -= timedelta(hours=1)
    return [(boundary - timedelta(hours=i)).astimezone(zone) for i in range(24, 0, -1)]


def _target(source):
    url = source.get('url')
    if not isinstance(url, str) or len(url) > 8192 or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise ProbeError('OXBLUE_SOURCE_CONFIG_INVALID')
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        allowed = source.get('allowed_hosts')
        if (parsed.scheme != 'https' or not host or parsed.port not in (None, 443) or
                parsed.username is not None or parsed.password is not None or parsed.fragment or
                not isinstance(allowed, list) or not allowed or len(allowed) > 8 or
                any(not isinstance(item, str) for item in allowed) or host not in allowed or
                not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?', host) or
                '.' not in host or '..' in host):
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
    except (TypeError, ValueError):
        raise ProbeError('OXBLUE_SOURCE_CONFIG_INVALID') from None
    return parsed


def _authorization(source):
    name = source.get('credential')
    if name is None:
        return None
    root = os.environ.get('CREDENTIALS_DIRECTORY')
    if not root or not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', name):
        raise ProbeError('OXBLUE_AUTH_REQUIRED')
    path = Path(root) / name
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            raise ValueError
        value = path.read_text(encoding='utf-8').rstrip('\n')
        if not value or '\r' in value or '\n' in value or any(ord(c) < 32 or ord(c) > 126 for c in value):
            raise ValueError
    except (OSError, ValueError, UnicodeError):
        raise ProbeError('OXBLUE_AUTH_REQUIRED') from None
    return value


def _public_addresses(host, deadline):
    # getaddrinfo has no portable timeout; a daemon cannot hold the oneshot open.
    answers = queue.Queue(maxsize=1)
    def resolve():
        try:
            answers.put(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except Exception:
            answers.put(socket.gaierror())
    threading.Thread(target=resolve, daemon=True).start()
    try:
        result = answers.get(timeout=max(0.001, deadline-time.monotonic()))
    except queue.Empty:
        raise TimeoutError from None
    if isinstance(result, Exception):
        raise socket.gaierror from None
    if not result:
        raise socket.gaierror
    for family, kind, proto, _, address in result:
        try:
            ip = ipaddress.ip_address(address[0])
            if (family not in {socket.AF_INET, socket.AF_INET6} or not ip.is_global or
                    ip.is_multicast or ip.is_unspecified or ip.is_reserved or
                    getattr(ip, 'ipv4_mapped', None) is not None or
                    getattr(ip, 'sixtofour', None) is not None or
                    getattr(ip, 'teredo', None) is not None or
                    ip in ipaddress.ip_network('64:ff9b::/96') or
                    ip in ipaddress.ip_network('64:ff9b:1::/48')):
                raise ValueError
        except ValueError:
            raise socket.gaierror from None
    return result


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, addresses, deadline):
        super().__init__(host, 443, timeout=PROBE_TIMEOUT, context=ssl.create_default_context())
        self.addresses, self.deadline = addresses, deadline
        self.transport = None

    def remaining(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        return remaining

    def connect(self):
        family, kind, proto, _, address = self.addresses[0]
        raw = socket.socket(family, kind, proto)
        self.transport = raw
        try:
            raw.settimeout(self.remaining())
            raw.connect(address)  # numeric address: no second DNS lookup/rebinding
            raw.settimeout(self.remaining())
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
            self.transport = self.sock
        except BaseException:
            raw.close()
            raise


    def abort(self):
        try:
            if self.transport is not None:
                self.transport.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def fetch_snapshot(source):
    """One cert-verified HTTPS GET; no proxy, redirect, retry or unbounded read."""
    parsed = _target(source)
    authorization = _authorization(source)
    deadline = time.monotonic() + PROBE_TIMEOUT
    addresses = _public_addresses(parsed.hostname, deadline)
    connection = _PinnedHTTPS(parsed.hostname, addresses, deadline)
    watchdog = threading.Timer(max(0.001, deadline-time.monotonic()), connection.abort)
    watchdog.daemon = True
    watchdog.start()
    try:
        headers = {'Accept': 'image/jpeg, image/png, image/webp'}
        if authorization:
            headers['Authorization'] = authorization
        target = parsed.path or '/'
        if parsed.query:
            target += '?' + parsed.query
        connection.request('GET', target, headers=headers)
        connection.sock.settimeout(connection.remaining())
        response = connection.getresponse()
        content_type = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
        if response.status != 200:
            return response.status, content_type, b''
        length = response.getheader('Content-Length')
        if length is not None and (not length.isdecimal() or int(length) > MAX_BYTES):
            raise ProbeError('OXBLUE_NOT_IMAGE')
        if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
            raise ProbeError('OXBLUE_NOT_IMAGE')
        chunks, size = [], 0
        while True:
            # read1 does at most one raw read: a slow drip cannot renew the deadline.
            connection.transport.settimeout(connection.remaining())
            chunk = response.read1(min(65536, MAX_BYTES+1-size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > MAX_BYTES:
                raise ProbeError('OXBLUE_NOT_IMAGE')
        connection.remaining()
        return response.status, content_type, b''.join(chunks)
    except (OSError, http.client.HTTPException):
        if time.monotonic() >= deadline:
            raise TimeoutError from None
        raise
    finally:
        watchdog.cancel()
        connection.close()


def inspect_snapshot(data):
    # Required socket mode prevents the monitor from decoding in its own process.
    if not os.environ.get('ALO_PHOTO_GUARD_SOCKET'):
        raise ProbeError('OXBLUE_GUARD_UNAVAILABLE')
    try:
        from photo_guard import process_photo_bytes
    except ImportError:
        raise ProbeError('OXBLUE_GUARD_UNAVAILABLE') from None
    return process_photo_bytes(data)


def probe_source(source, *, now=None, fetch=fetch_snapshot, inspect=inspect_snapshot):
    checked = (now or datetime.now(timezone.utc)).isoformat()
    result = {'state': 'error', 'code': 'OXBLUE_SOURCE_NOT_CONFIGURED', 'checked_at': checked}
    if not source or source.get('url') is None:
        return result
    try:
        _target(source)
        status, content_type, data = fetch(source)
        result['http_status'] = status
        if status != 200:
            code = {401: 'AUTH_REQUIRED', 403: 'FORBIDDEN'}.get(status)
            code = code or ('REDIRECT' if 300 <= status < 400 else 'HTTP_ERROR')
            raise ProbeError('OXBLUE_' + code)
        if content_type not in {'image/jpeg', 'image/png', 'image/webp'} or not 0 < len(data) <= MAX_BYTES:
            raise ProbeError('OXBLUE_NOT_IMAGE')
        metadata = inspect(data)
        if metadata.get('format') not in {'JPEG', 'PNG', 'WEBP'}:
            raise ProbeError('OXBLUE_NOT_IMAGE')
        result.update(state='image_access_ok', code='OXBLUE_IMAGE_ACCESS_OK')
    except ProbeError as exc:
        result['code'] = str(exc)
    except (TimeoutError, socket.timeout):
        result['code'] = 'OXBLUE_TIMEOUT'
    except socket.gaierror:
        result['code'] = 'OXBLUE_DNS_ERROR'
    except ssl.SSLError:
        result['code'] = 'OXBLUE_TLS_ERROR'
    except ValueError:
        result['code'] = 'OXBLUE_NOT_IMAGE'
    except Exception as exc:
        # The guard's exception messages and all network details stay private.
        result['code'] = ('OXBLUE_GUARD_UNAVAILABLE' if type(exc).__name__ == 'GuardUnavailable'
                          else 'OXBLUE_CONNECTION_ERROR')
    return result


def _rows(path, site):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise sqlite3.OperationalError
    connection = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=1)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA query_only=ON')
        rows = connection.execute('''SELECT receipt_id,site_code,captured_at,source_sha256,
            status,updated_at,source_path,file_uploaded,candidate_id,request_id,daily_record_id
            FROM receipts WHERE site_code=? ORDER BY updated_at DESC LIMIT ?''', (site,MAX_ROWS+1)).fetchall()
        if len(rows) > MAX_ROWS:
            raise sqlite3.OperationalError
        return rows
    finally:
        connection.close()


def _bound_receipt(row, profile):
    sha = row['source_sha256']
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha):
        return False
    identity = ':'.join(str(profile[k]) for k in ('site_code','location_id','schedule_id','view_key','mapping_version'))
    expected = str(uuid5(NAMESPACE_URL, f'aloha-photo-receipt:{identity}:{row["captured_at"]}:{sha}'))
    return row['receipt_id'] == expected


def _collector_document(path):
    path = Path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                         getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(descriptor, 'rb') as stream:
        actual = os.fstat(stream.fileno())
        if (not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1 or
                actual.st_ino != before.st_ino or actual.st_dev != before.st_dev or
                not 0 < actual.st_size <= 1024 * 1024):
            raise ValueError
        if os.name != 'nt':
            import pwd
            owners = {0}
            try:
                owners.add(pwd.getpwnam('alo-vision').pw_uid)
            except KeyError:
                pass
            if actual.st_uid not in owners or actual.st_mode & 0o022:
                raise ValueError
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError
    return json.loads(raw)


def collector_source(source, profile, *, now, slots):
    """Trust only a fresh, camera-bound diagnostic from the approved collector."""
    connection = {'state': 'error', 'code': 'OXBLUE_COLLECTOR_STATE_INVALID', 'checked_at': now.isoformat()}
    try:
        document = _collector_document(source['collector_state_path'])
        if type(document.get('schema_version')) is not int or document['schema_version'] != 1:
            raise ValueError
        collector_checked = _date(document['checked_at'])
        age = (now - collector_checked).total_seconds()
        if age < -300:
            raise ValueError
        if age > COLLECTOR_MAX_AGE_SECONDS:
            connection['code'] = 'OXBLUE_COLLECTOR_STALE'
            return connection, None
        if not isinstance(document.get('sites'), dict):
            raise ValueError
        if profile['site_code'] not in document['sites']:
            connection['code'] = 'OXBLUE_SOURCE_NOT_CONFIGURED'
            return connection, None
        site = document['sites'][profile['site_code']]
        if (any(site.get(key) != profile[key] for key in ('site_code', 'view_key', 'timezone')) or
                not isinstance(source.get('camera_id'), str) or not source['camera_id'] or
                site.get('camera_id') != source['camera_id'] or source.get('view_key') != profile['view_key'] or
                site.get('mode') not in {'live', 'historical_test'}):
            raise ValueError
        mode = site['mode']
        original = site['source_connection']
        if (original.get('state') not in {'image_access_ok', 'error', 'historical_test'} or
                original.get('code') not in SOURCE_CODES):
            raise ValueError
        if ((original['state'] == 'image_access_ok' and original['code'] != 'OXBLUE_IMAGE_ACCESS_OK') or
                (original['state'] == 'historical_test' and original['code'] != 'OXBLUE_HISTORICAL_TEST')):
            raise ValueError
        source_age = (now - _date(original['checked_at'])).total_seconds()
        if source_age < -300 or source_age > COLLECTOR_MAX_AGE_SECONDS:
            connection['code'] = 'OXBLUE_COLLECTOR_STALE'
            return connection, None
        if type(site.get('guard_validated')) is not bool:
            raise ValueError
        connection = {key: original[key] for key in ('state', 'code', 'checked_at')}
        for key in ('is_online', 'is_archiving'):
            if key in original:
                if type(original[key]) is not bool:
                    raise ValueError
                connection[key] = original[key]
        if 'source_status' in original:
            if type(original['source_status']) is not int or original['source_status'] not in (0, 1):
                raise ValueError
            connection['source_status'] = original['source_status']
        if 'http_status' in original:
            if type(original['http_status']) is not int or not 100 <= original['http_status'] <= 599:
                raise ValueError
            connection['http_status'] = original['http_status']
        captured = _date(original['captured_at']) if original.get('captured_at') else None
        if captured:
            if captured > now + timedelta(minutes=5):
                raise ValueError
            connection['captured_at'] = captured.isoformat()
        source_slots = slots
        original_slots = completed_hours(collector_checked, profile['timezone'])
        if mode == 'historical_test':
            as_of = site.get('historical_as_of')
            if not isinstance(as_of, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', as_of):
                raise ValueError
            reference = datetime.fromisoformat(as_of).replace(tzinfo=ZoneInfo(profile['timezone']))
            if reference > now:
                raise ValueError
            source_slots = completed_hours(reference + timedelta(days=1, minutes=10), profile['timezone'])
            original_slots = source_slots
        source_keys = {hour.astimezone(timezone.utc) for hour in source_slots}
        original_keys = {hour.astimezone(timezone.utc) for hour in original_slots}
        hours = site.get('source_hours')
        if (not isinstance(hours, list) or len(hours) > 24 or
                (site['guard_validated'] is False and (hours or captured or original['state'] == 'image_access_ok'))):
            raise ValueError
        actual = {_date(hour) for hour in hours}
        if len(actual) != len(hours) or not actual <= original_keys:
            raise ValueError
        actual &= source_keys
        coverage = {'mode': mode, 'checked_at': _date(document['checked_at']).isoformat(),
                    'expected_hours': 24, 'received_hours': len(actual),
                    'missing_hours': [hour.isoformat() for hour in source_slots if hour.astimezone(timezone.utc) not in actual]}
        if mode == 'historical_test':
            coverage['historical_as_of'] = as_of
            if connection['state'] != 'error':
                connection.update(state='error', code='OXBLUE_HISTORICAL_TEST' if site['guard_validated'] else 'OXBLUE_CAPTURE_NOT_AVAILABLE')
        elif connection['state'] == 'historical_test':
            raise ValueError
        elif connection['state'] == 'image_access_ok':
            if connection.get('is_archiving') is not True:
                connection.update(state='error', code='OXBLUE_ARCHIVE_NOT_SUPPORTED')
            elif connection.get('is_online') is not True or connection.get('source_status') != 1:
                connection.update(state='error', code='OXBLUE_SOURCE_OFFLINE')
            elif captured and captured < max(hour.astimezone(timezone.utc) for hour in slots):
                connection.update(state='error', code='OXBLUE_STALE_CAPTURE')
        return connection, coverage
    except FileNotFoundError:
        return {'state': 'error', 'code': 'OXBLUE_COLLECTOR_NOT_READY', 'checked_at': now.isoformat()}, None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {'state': 'error', 'code': 'OXBLUE_COLLECTOR_STATE_INVALID', 'checked_at': now.isoformat()}, None


def build_state(profiles, ledger_path, *, probe_config=None, collector_profiles=None, now=None, probe=None):
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError('timezone_required')
    sources = (probe_config or {}).get('sources', {})
    probe = probe or probe_source
    result = {'schema_version': 1, 'checked_at': now.isoformat(), 'sites': {}}
    profiles = list(profiles)
    ingress_sites = {profile['site_code'] for profile in profiles if profile['enabled']}
    profiles.extend(profile for profile in collector_profiles or ()
                    if profile['enabled'] and profile['site_code'] not in ingress_sites)
    for profile in profiles:
        site, view = profile['site_code'], profile['view_key']
        checked = now.isoformat()
        item = {'site_code': site, 'view_key': view, 'status': 'disabled', 'timezone': profile['timezone'],
                'source_connection': {'state': 'disabled', 'code': 'OXBLUE_DISABLED', 'checked_at': checked},
                'missing_hours': [], 'codes': [], 'expected_hours': 24, 'received_hours': 0}
        # Ingress allows historical disabled profiles. Prefer the active profile.
        if site in result['sites'] and not profile['enabled']:
            continue
        result['sites'][site] = item
        if not profile['enabled']:
            continue
        source_only = site not in ingress_sites
        source = sources.get(site)
        slots = completed_hours(now, profile['timezone'])
        coverage = None
        binding_mismatch = source and (
            (source.get('url') and source.get('view_key') != view) or
            (source_only and (not source.get('collector_state_path') or
                              source.get('camera_id') != profile['camera_id'] or
                              source.get('view_key') != view)))
        if (probe_config or {}).get('invalid') or binding_mismatch:
            connection = {'state': 'error','code':'OXBLUE_SOURCE_CONFIG_INVALID','checked_at':checked}
        elif source and source.get('collector_state_path'):
            connection, coverage = collector_source(source, profile, now=now, slots=slots)
        elif source_only:
            connection = {'state': 'error', 'code': 'OXBLUE_SOURCE_NOT_CONFIGURED', 'checked_at': checked}
        else:
            connection = probe(source, now=now)
        item['source_connection'] = connection
        codes = [] if connection['state'] == 'image_access_ok' else [connection['code']]
        item['collector_state'] = 'not_configured' if not source or not (source.get('url') or source.get('collector_state_path')) else 'unverified'
        if coverage is not None:
            item['source_hourly_coverage'] = coverage
            if coverage['mode'] == 'live' and coverage['missing_hours']:
                codes.append('OXBLUE_MISSING_HOURLY_PHOTO')
        if source_only:
            codes.append('OXBLUE_VISION_PROFILE_NOT_CONFIGURED')
            item.update(status='error', codes=sorted(set(codes)), missing_hours=[hour.isoformat() for hour in slots])
            continue
        slot_keys = {hour.astimezone(timezone.utc) for hour in slots}
        covered, hashes, latest = set(), set(), None
        lower = min(slot_keys)
        try:
            rows = _rows(ledger_path, site)
            valid = []
            for row in rows:
                try:
                    captured = _date(row['captured_at'])
                except (ValueError, TypeError):
                    captured = None
                if not _bound_receipt(row, profile):
                    # Rejections may predate timestamp extraction; bind by inbox folder.
                    parent = Path(row['source_path']).parent
                    if (row['status'] in {'blocked','rejected'} and parent.name == view and
                            parent.parent.name == site):
                        try:
                            if lower <= _date(row['updated_at']) <= now:
                                codes.append('OXBLUE_INGRESS_REJECTED')
                        except (ValueError, TypeError):
                            pass
                    continue
                if captured is None or captured > now:
                    continue
                if lower <= captured and row['status'] in {'blocked', 'rejected'}:
                    codes.append('OXBLUE_INGRESS_REJECTED')
                if row['status'] != 'enqueued':
                    if captured >= lower and row['status'] not in {'blocked', 'rejected'}:
                        codes.append('OXBLUE_REGISTRATION_PENDING')
                    continue
                expected_request = str(uuid5(NAMESPACE_URL, f'aloha-photo-intake:{row["receipt_id"]}'))
                if (row['file_uploaded'] != 1 or not row['daily_record_id'] or
                        row['candidate_id'] != expected_request or row['request_id'] != expected_request):
                    if captured >= lower:
                        codes.append('OXBLUE_REGISTRATION_PENDING')
                    continue
                valid.append((captured, row['source_sha256']))
            # Count repeated bytes at most once, at their first observed capture.
            for captured, sha in sorted(valid):
                if sha in hashes:
                    continue
                hashes.add(sha)
                latest = max(latest, captured) if latest else captured
                local = captured.astimezone(ZoneInfo(profile['timezone']))
                key = local.replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)
                if key in slot_keys:
                    covered.add(key)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            codes.append('OXBLUE_RECEIPT_LEDGER_UNAVAILABLE')
        if latest:
            item['latest_captured_at'] = latest.astimezone(ZoneInfo(profile['timezone'])).isoformat()
        if latest is None or latest < max(slot_keys):
            codes.append('OXBLUE_STALE_CAPTURE')
        item['missing_hours'] = [hour.isoformat() for hour in slots if hour.astimezone(timezone.utc) not in covered][:48]
        item['received_hours'] = len(covered)
        if item['missing_hours']:
            codes.append('OXBLUE_MISSING_HOURLY_PHOTO')
        item['codes'] = sorted(set(codes))
        item['status'] = 'error' if codes else 'ok'
    return result


def load_probe_config(path):
    path = Path(path)
    if not path.exists():
        return {'sources': {}}
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_size > 65536 or
                (os.name != 'nt' and (info.st_uid != 0 or info.st_mode & 0o027))):
            raise ValueError
        config = json.loads(path.read_text(encoding='utf-8'))
        if config.get('schema_version') != 1 or not isinstance(config.get('sources'), dict):
            raise ValueError
        for site, source in config['sources'].items():
            if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', site) or not isinstance(source, dict):
                raise ValueError
            if source.get('url') is not None:
                _target(source)
            if source.get('collector_state_path') is not None:
                collector_path = source['collector_state_path']
                if (not isinstance(collector_path, str) or len(collector_path) > 4096 or
                        not Path(collector_path).is_absolute() or
                        not isinstance(source.get('camera_id'), str) or
                        not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', source['camera_id']) or
                        not isinstance(source.get('view_key'), str) or
                        not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', source['view_key'])):
                    raise ValueError
        return config
    except (OSError, ValueError, TypeError, AttributeError):
        return {'sources': {}, 'invalid': True}


def state_is_stale(value, *, now=None, max_age_seconds=1800):
    try:
        delta = ((now or datetime.now(timezone.utc)) - _date(value['checked_at'])).total_seconds()
        return delta < -300 or delta > max_age_seconds
    except (KeyError, ValueError, TypeError):
        return True


def write_state(path, value):
    path = Path(path)
    # The root deployer creates the destination directory with alo-api read access.
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('unsafe_state_destination')
    descriptor, temporary = tempfile.mkstemp(prefix='.oxblue-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            os.chmod(temporary, 0o640)
            json.dump(value, stream, ensure_ascii=True, separators=(',', ':'))
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ingress-config', default='/etc/alo-vision/ingress.json')
    parser.add_argument('--probe-config', default='/etc/alo-vision/oxblue-monitor.json')
    parser.add_argument('--collector-config', help='Root-owned official collector profile configuration')
    parser.add_argument('--ledger', default='/var/lib/alo-vision/ingress/receipts.sqlite3')
    parser.add_argument('--state', default=DEFAULT_STATE)
    args = parser.parse_args(argv)
    try:
        from project_photo_ingress import load_config
        profiles = load_config(args.ingress_config)
        collector_profiles = None
        if args.collector_config is not None:
            from oxblue_collector import load_profiles
            collector_profiles = load_profiles(args.collector_config)
        value = build_state(profiles, args.ledger, probe_config=load_probe_config(args.probe_config),
                            collector_profiles=collector_profiles)
        write_state(args.state, value)
    except Exception:
        # Do not log exception strings: they can contain URLs, headers or private paths.
        print('OXBLUE_MONITOR_FAILED')
        return 1
    print('OXBLUE_MONITOR_UPDATED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
