#!/usr/bin/env python3
"""Owner-only WireGuard device registry. Never emits private keys."""
import base64
import copy
import datetime
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path('/etc/alo-device-vpn')
CONFIG = Path('/etc/wireguard/wg-alo.conf')
INTERFACE = 'wg-alo'
NETWORK = ipaddress.ip_network('10.77.42.0/24')


def validate_request(value):
    if not isinstance(value, dict) or value.get('schema_version') != 1:
        raise ValueError('Unsupported registration request')
    label = value.get('device_label', '')
    key = value.get('public_key', '')
    if not isinstance(label, str) or not re.fullmatch(r'[a-z][a-z0-9-]{2,39}', label):
        raise ValueError('Device label must be 3-40 lowercase letters, digits or hyphens')
    if not isinstance(key, str):
        raise ValueError('Public key must be text')
    try:
        raw = base64.b64decode(key, validate=True)
    except Exception:
        raise ValueError('Invalid WireGuard public key') from None
    if len(raw) != 32 or not any(raw) or base64.b64encode(raw).decode() != key:
        raise ValueError('Invalid WireGuard public key')
    return label, key


def approve(registry, value):
    label, key = validate_request(value)
    records = registry['devices']
    for device in records:
        if device['device_label'] == label or device['public_key'] == key:
            if device['device_label'] == label and device['public_key'] == key and device['active']:
                return device
            raise ValueError('Existing or revoked device/key: use a new key and label')
    used = {x['address'] for x in records}
    address = next((str(x) for x in list(NETWORK.hosts())[1:] if str(x) not in used), None)
    if not address:
        raise ValueError('No VPN address available')
    device = {'device_label': label, 'public_key': key, 'address': address,
              'active': True, 'approved_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    records.append(device)
    return device


def disable(registry, label):
    for device in registry['devices']:
        if device['device_label'] == label:
            device['active'] = False
            device.setdefault('revoked_at', datetime.datetime.now(datetime.timezone.utc).isoformat())
            return device
    raise ValueError('Unknown device')


def render_config(registry, private_key):
    lines = ['[Interface]', 'Address = 10.77.42.1/24', 'ListenPort = 51820',
             'PrivateKey = ' + private_key.strip(), '']
    for device in registry['devices']:
        if device['active']:
            address = ipaddress.ip_address(device['address'])
            if address not in NETWORK or str(address) == '10.77.42.1':
                raise ValueError('Invalid device address')
            lines += ['[Peer]', 'PublicKey = ' + device['public_key'],
                      'AllowedIPs = ' + str(address) + '/32', '']
    return '\n'.join(lines)


def atomic(path, value):
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sync_config():
    stripped = subprocess.run(['wg-quick', 'strip', str(CONFIG)], capture_output=True, check=True).stdout
    with tempfile.NamedTemporaryFile(dir='/run', prefix='alo-vpn-sync-') as temporary:
        os.fchmod(temporary.fileno(), 0o600)
        temporary.write(stripped)
        temporary.flush()
        subprocess.run(['wg', 'syncconf', INTERFACE, temporary.name], capture_output=True, check=True)


def main():
    if os.geteuid() != 0:
        raise ValueError('Owner/root access required')
    if len(sys.argv) != 2 or sys.argv[1] not in ('profile', 'list', 'approve', 'disable'):
        raise ValueError('Usage: manage_vpn.py profile|list|approve|disable')
    action = sys.argv[1]
    with (ROOT / 'registry.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        profile = json.loads((ROOT / 'server-profile.json').read_text())
        registry_file = ROOT / 'registry.json'
        registry = json.loads(registry_file.read_text())
        if action == 'profile':
            return profile
        if action == 'list':
            return {'devices': registry['devices']}
        data = sys.stdin.buffer.read(16385)
        if len(data) > 16384:
            raise ValueError('Request too large')
        value = json.loads(data)
        if not isinstance(value, dict):
            raise ValueError('Request must be an object')
        actor = value.get('actor', 'owner-ssh')
        if not isinstance(actor, str) or not re.fullmatch(r'[A-Za-z0-9_.@-]{1,80}', actor):
            raise ValueError('Invalid owner identity')
        candidate = copy.deepcopy(registry)
        device = approve(candidate, value) if action == 'approve' else disable(candidate, value.get('device_label'))
        device.setdefault('approved_by' if action == 'approve' else 'revoked_by', actor)
        private_key = (ROOT / 'server.key').read_text()
        original_config = CONFIG.read_bytes()
        original_registry = registry_file.read_bytes()
        try:
            atomic(CONFIG, render_config(candidate, private_key).encode())
            sync_config()
            atomic(registry_file, json.dumps(candidate, indent=2).encode())
        except Exception:
            atomic(CONFIG, original_config)
            atomic(registry_file, original_registry)
            sync_config()
            raise
        if action == 'disable':
            return {'device_label': device['device_label'], 'active': False}
        return {**profile, 'schema_version': 1, 'device_label': device['device_label'],
                'client_public_key': device['public_key'], 'client_address': device['address'] + '/32'}


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=True))
    except (ValueError, json.JSONDecodeError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        sys.exit(1)
    except Exception:
        print(json.dumps({'error': 'VPN operation failed; inspect owner-only server logs/state'}), file=sys.stderr)
        sys.exit(1)
