"""Root-only one-time provisioner. stdin JSON contains public_key and password.

Run only after inspecting the current server. Never persist or print stdin.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

ROLE = 'alo_db_owner'
HBA = Path('/etc/postgresql/16/main/pg_hba.conf')
SSHD = Path('/etc/ssh/sshd_config')
KEYDIR = Path('/etc/ssh/alo-db-owner')


def run(args, data=None):
    p = subprocess.run(args, input=data, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError('Command failed: ' + args[0])
    return p.stdout


def reload_pg():
    result = run(['sudo', '-u', 'postgres', 'psql', '-XAt', '-d', 'postgres', '-c', 'SELECT pg_reload_conf()'])
    if result.strip() != 't':
        raise RuntimeError('PostgreSQL rejected configuration reload')


def main():
    if os.geteuid() != 0:
        raise SystemExit('Root required')
    payload = json.load(sys.stdin)
    key = payload['public_key'].strip()
    password = payload['password']
    if not re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?', key):
        raise ValueError('Invalid public key')
    if not re.fullmatch(r'[A-Za-z0-9_-]{48,128}', password):
        raise ValueError('Invalid generated password')
    if KEYDIR.exists() or subprocess.run(['id', ROLE], capture_output=True).returncode == 0:
        raise RuntimeError('Owner SSH account already exists; refusing to overwrite')
    exists = run(['sudo', '-u', 'postgres', 'psql', '-XAt', '-d', 'postgres', '-c',
                  "SELECT 1 FROM pg_roles WHERE rolname='alo_db_owner'"])
    if exists.strip():
        raise RuntimeError('Owner database role already exists; refusing to overwrite')
    old_hba, old_sshd = HBA.read_bytes(), SSHD.read_bytes()
    if b'alo_db_owner' in old_hba or b'alo_db_owner' in old_sshd:
        raise RuntimeError('Owner configuration already present')
    backup = Path('/var/backups') / ('alo-db-owner-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(mode=0o700)
    (backup / 'pg_hba.conf').write_bytes(old_hba)
    (backup / 'sshd_config').write_bytes(old_sshd)
    hba_rules = '''# Dedicated owner role: only alo_db on IPv4 loopback
local all alo_db_owner reject
local replication alo_db_owner reject
host alo_db alo_db_owner 127.0.0.1/32 scram-sha-256
host all alo_db_owner 0.0.0.0/0 reject
host all alo_db_owner ::/0 reject
host replication alo_db_owner 0.0.0.0/0 reject
host replication alo_db_owner ::/0 reject
'''
    match = '''
Match User alo_db_owner
    TrustedUserCAKeys none
    PubkeyAcceptedAlgorithms ssh-ed25519
    AuthorizedKeysFile /etc/ssh/alo-db-owner/authorized_keys
    AuthenticationMethods publickey
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:5432
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTTY no
    PermitUserRC no
    PermitTunnel no
    GatewayPorts no
    ForceCommand /bin/false
'''
    created_user = False
    created_role = False
    try:
        run(['useradd', '--create-home', '--shell', '/bin/sh', ROLE])
        created_user = True
        KEYDIR.mkdir(mode=0o755)
        os.chmod(KEYDIR, 0o755)
        (KEYDIR / 'authorized_keys').write_text('restrict,port-forwarding,permitopen="127.0.0.1:5432" ' + key + '\n')
        os.chmod(KEYDIR / 'authorized_keys', 0o644)
        run(['sudo', '-u', ROLE, 'test', '-r', str(KEYDIR / 'authorized_keys')])
        sql = f'''BEGIN;
SET LOCAL password_encryption = 'scram-sha-256';
SET LOCAL log_statement = 'none';
SET LOCAL log_min_duration_statement = -1;
SET LOCAL log_min_error_statement = 'panic';
CREATE ROLE alo_db_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{password}';
GRANT CONNECT ON DATABASE alo_db TO alo_db_owner;
GRANT USAGE ON SCHEMA public, copilot_search TO alo_db_owner;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public, copilot_search TO alo_db_owner;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public, copilot_search TO alo_db_owner;
COMMIT;
'''
        run(['sudo', '-u', 'postgres', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-d', 'alo_db'], sql)
        created_role = True
        HBA.write_bytes(hba_rules.encode() + old_hba)
        SSHD.write_bytes(old_sshd.rstrip() + b'\n' + match.encode())
        run(['sshd', '-t'])
        effective = run(['sshd', '-T', '-C', 'user=alo_db_owner,host=localhost,addr=127.0.0.1'])
        expected = {
            'trustedusercakeys': 'none', 'authorizedkeyscommand': 'none',
            'authorizedkeysfile': '/etc/ssh/alo-db-owner/authorized_keys',
            'authenticationmethods': 'publickey', 'allowtcpforwarding': 'local',
            'pubkeyacceptedalgorithms': 'ssh-ed25519', 'pubkeyauthentication': 'yes',
            'passwordauthentication': 'no', 'kbdinteractiveauthentication': 'no',
            'permitopen': '127.0.0.1:5432', 'forcecommand': '/bin/false',
            'permittty': 'no', 'allowagentforwarding': 'no', 'x11forwarding': 'no',
            'allowstreamlocalforwarding': 'no', 'permituserrc': 'no',
        }
        actual = dict(line.split(' ', 1) for line in effective.splitlines() if ' ' in line)
        if any(actual.get(k) != v for k, v in expected.items()):
            raise RuntimeError('Effective owner SSH policy differs from required policy')
        errors = run(['sudo', '-u', 'postgres', 'psql', '-XAt', '-d', 'postgres', '-c',
                      'SELECT count(*) FROM pg_hba_file_rules WHERE error IS NOT NULL'])
        if errors.strip() != '0':
            raise RuntimeError('HBA parse failed')
        reload_pg()
        run(['systemctl', 'reload', 'ssh'])
    except BaseException:
        failures = []
        def restore(label, fn):
            try:
                fn()
            except Exception:
                failures.append(label)
        restore('restore HBA', lambda: HBA.write_bytes(old_hba))
        restore('restore sshd config', lambda: SSHD.write_bytes(old_sshd))
        restore('reload PostgreSQL', reload_pg)
        restore('reload SSH', lambda: run(['systemctl', 'reload', 'ssh']))
        if created_role:
            restore('drop owner role', lambda: run(['sudo', '-u', 'postgres', 'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-d', 'alo_db'],
                    'DROP OWNED BY alo_db_owner; DROP ROLE alo_db_owner;'))
        if created_user:
            restore('remove owner OS account', lambda: run(['userdel', '-r', ROLE]))
        if KEYDIR.exists() and not failures:
            restore('remove authorized key directory', lambda: shutil.rmtree(KEYDIR))
        if failures:
            print('Rollback incomplete: ' + ', '.join(failures) + '; inspect ' + str(KEYDIR) + ' and ' + str(backup), file=sys.stderr)
        raise
    print('Owner role and SSH configuration installed; backup:', backup)


if __name__ == '__main__':
    main()
