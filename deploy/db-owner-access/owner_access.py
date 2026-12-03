"""Local-only SSH tunnel and SQL runner for the owner's dedicated DB role."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import secrets
import queue
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get('LOCALAPPDATA', '')) / 'AloYoga' / 'db-owner'
CONFIG = ROOT / 'aws' / 'connection.local.json'


def validate_config(cfg):
    host = cfg['host']
    if not isinstance(host, str) or not host or host.startswith('-') or any(c.isspace() for c in host) or '@' in host:
        raise ValueError('Invalid SSH host')
    if not 1 <= int(cfg['port']) <= 65535:
        raise ValueError('Invalid SSH port')
    if not Path(cfg['known_hosts']).is_file():
        raise FileNotFoundError('Pinned known_hosts file is missing')


def tunnel_command(cfg, key, local_port):
    if not 1 <= local_port <= 65535:
        raise ValueError('Invalid local port')
    return ['ssh', '-N', '-T', '-i', str(key), '-p', str(cfg['port']), '-o', 'BatchMode=yes',
            '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
            '-o', 'UserKnownHostsFile=' + str(cfg['known_hosts']), '-o', 'ExitOnForwardFailure=yes',
            '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
            '-L', f'127.0.0.1:{local_port}:127.0.0.1:5432', 'alo_db_owner@' + cfg['host']]


def start_tunnel(command, port, timeout=15):
    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    lines = queue.Queue()
    def drain():
        for line in proc.stderr:
            lines.put(line)
    threading.Thread(target=drain, daemon=True).start()
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError('SSH tunnel failed; check key, host pin, server access and local port')
            try:
                line = lines.get(timeout=.1)
            except queue.Empty:
                continue
            if f'Local forwarding listening on 127.0.0.1 port {port}.' in line:
                return proc
        raise RuntimeError('SSH tunnel failed to become ready')
    except BaseException:
        proc.terminate()
        proc.wait()
        raise


def protect(data, decrypt=False):
    # CurrentUser DPAPI binds the secret to the signed-in Windows account.
    action = 'Unprotect' if decrypt else 'Protect'
    script = ("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; "
              "$b=[Convert]::FromBase64String([Console]::In.ReadToEnd()); "
              f"$r=[Security.Cryptography.ProtectedData]::{action}($b,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); "
              "[Console]::Out.Write([Convert]::ToBase64String($r))")
    import base64
    p = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                       input=base64.b64encode(data), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return base64.b64decode(p.stdout, validate=True)


def init():
    if os.name != 'nt' or not os.environ.get('LOCALAPPDATA'):
        raise RuntimeError('Windows CurrentUser and LOCALAPPDATA are required')
    if LOCAL.exists():
        raise FileExistsError('Local owner credentials already exist; refusing to overwrite')
    LOCAL.mkdir(parents=True)
    sid_rows = list(csv.reader(io.StringIO(subprocess.check_output(['whoami', '/user', '/fo', 'csv', '/nh'], text=True))))
    sid = sid_rows[0][1]
    if not sid.startswith('S-1-5-'):
        raise RuntimeError('Cannot identify current Windows user SID')
    subprocess.run(['icacls', str(LOCAL), '/inheritance:r', '/grant:r', f'*{sid}:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F'], check=True, stdout=subprocess.DEVNULL)
    key = LOCAL / 'id_ed25519'
    subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
    # Windows OpenSSH sets an explicit Administrators ACE on generated keys.
    subprocess.run(['icacls', str(key), '/inheritance:r', '/remove', '*S-1-5-32-544',
                    '/grant:r', f'*{sid}:F', '*S-1-5-18:F'], check=True, stdout=subprocess.DEVNULL)
    (LOCAL / 'password.dpapi').write_bytes(protect(secrets.token_urlsafe(48).encode('ascii')))
    print('Public key:', (LOCAL / 'id_ed25519.pub').read_text().strip())
    print('Protected credentials created for this Windows user.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'tunnel', 'sql'])
    parser.add_argument('file', nargs='?', help='SQL file for sql command')
    parser.add_argument('--port', type=int, default=15432)
    args = parser.parse_args()
    if args.command == 'init':
        init(); return
    if args.command == 'tunnel':
        cfg = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
        validate_config(cfg)
        print('Tunnel on 127.0.0.1:%d; press Ctrl+C to stop.' % args.port, flush=True)
        subprocess.run(tunnel_command(cfg, LOCAL / 'id_ed25519', args.port), check=True)
        return
    if not args.file:
        parser.error('sql requires an SQL file')
    try:
        import psycopg
    except ImportError:
        raise SystemExit('Install psycopg[binary] in an isolated environment before using sql.')
    cfg = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    validate_config(cfg)
    command = tunnel_command(cfg, LOCAL / 'id_ed25519', args.port)
    command.insert(1, '-v')
    tunnel = start_tunnel(command, args.port)
    try:
        password = protect((LOCAL / 'password.dpapi').read_bytes(), decrypt=True).decode('ascii')
        with psycopg.connect(host='127.0.0.1', port=args.port, dbname='alo_db', user='alo_db_owner', password=password, connect_timeout=10) as conn:
            with conn.cursor() as cur:
                cur.execute(Path(args.file).read_text(encoding='utf-8'))
                if cur.description:
                    for row in cur:
                        print(row)
    finally:
        tunnel.terminate()
        tunnel.wait()


if __name__ == '__main__':
    main()
