"""Root-only metadata/revocation bridge for the owner's loopback admin UI."""
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timezone
import argparse
import io
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path('/etc/alo-device-auth')


@contextmanager
def registry_lock():
    import fcntl
    with (ROOT / '.lock').open('a+b') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def revoke_certificate(sha256):
    # This root-owned directory is deliberately restored to the isolated import path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from manage_device import update_registry
    output = io.StringIO()
    with redirect_stdout(output):
        update_registry(argparse.Namespace(action='disable', sha256=sha256))
    return json.loads(output.getvalue())


def manage(action, data):
    if action not in ('list', 'disable') or not isinstance(data, dict):
        raise ValueError('Invalid certificate operation')
    if action == 'list' and data:
        raise ValueError('Invalid list request')
    if action == 'disable':
        if (set(data) != {'sha256', 'confirm_label'}
                or not isinstance(data['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', data['sha256'])
                or not isinstance(data['confirm_label'], str) or not re.fullmatch('[A-Za-z0-9_-]{1,40}', data['confirm_label'])):
            raise ValueError('Invalid certificate identity')
    with registry_lock():
        devices = json.loads((ROOT / 'registry.json').read_text())['devices']
        if action == 'list':
            result = []
            now = datetime.now(timezone.utc)
            for row in devices:
                expires = datetime.fromisoformat(row['expires'])
                if expires.tzinfo is None:
                    raise ValueError('Invalid certificate expiry')
                status = 'revoked' if not row['enabled'] else ('expired' if expires <= now else 'active')
                result.append({**{k: row[k] for k in ('label', 'sha256', 'enabled', 'expires', 'registered_at', 'disabled_at') if k in row}, 'status': status})
            return {'devices': result, 'scope': 'website-client-certificate'}
        row = next((item for item in devices if item['sha256'] == data['sha256']), None)
        if row is None or row['label'] != data['confirm_label']:
            raise ValueError('Certificate name does not match')
        if not row['enabled']:
            return {'label': row['label'], 'sha256': row['sha256'], 'enabled': False}
        return revoke_certificate(row['sha256'])


def main():
    if os.geteuid() != 0:
        raise SystemExit('Owner root access required')
    if ROOT.is_symlink() or ROOT.stat().st_uid != 0:
        raise SystemExit('Invalid certificate registry')
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['list', 'disable'])
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(16385)
        if len(raw) > 16384:
            raise ValueError('Request too large')
        result = manage(args.action, json.loads(raw or b'{}'))
        print(json.dumps(result))
    except (ValueError, KeyError):
        print(json.dumps({'error': 'Invalid certificate request or confirmation'}), file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
