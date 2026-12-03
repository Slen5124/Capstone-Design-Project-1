import importlib.util
from pathlib import Path
import pytest
import sys
import socket

spec = importlib.util.spec_from_file_location('owner_access', Path(__file__).resolve().parents[2] / 'deploy/db-owner-access/owner_access.py')
owner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(owner)

def test_tunnel_is_local_only_and_pins_server(tmp_path):
    cfg = {'host': 'example.test', 'port': 22, 'known_hosts': str(tmp_path / 'known_hosts')}
    command = owner.tunnel_command(cfg, tmp_path / 'key', 15432)
    assert '127.0.0.1:15432:127.0.0.1:5432' in command
    assert 'StrictHostKeyChecking=yes' in command
    assert 'ExitOnForwardFailure=yes' in command
    assert 'IdentitiesOnly=yes' in command
    assert 'alo_db_owner@example.test' in command

@pytest.mark.parametrize('port', [0, 65536, -1])
def test_invalid_local_port_rejected(port, tmp_path):
    with pytest.raises(ValueError):
        owner.tunnel_command({'host': 'example.test', 'port': 22, 'known_hosts': 'k'}, tmp_path / 'key', port)

def test_missing_known_hosts_rejected(tmp_path):
    with pytest.raises(FileNotFoundError):
        owner.validate_config({'host': 'example.test', 'port': 22, 'known_hosts': str(tmp_path / 'missing')})

def test_rejects_option_injection(tmp_path):
    with pytest.raises(ValueError):
        owner.validate_config({'host': '-bad', 'port': 22, 'known_hosts': str(tmp_path)})

def test_failed_tunnel_never_returns_a_process():
    with pytest.raises(RuntimeError, match='SSH tunnel failed'):
        owner.start_tunnel([sys.executable, '-c', 'raise SystemExit(2)'], 15432, timeout=3)

def test_process_without_forward_confirmation_is_rejected():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        with pytest.raises(RuntimeError, match='SSH tunnel failed'):
            owner.start_tunnel([sys.executable, '-c', 'import time; time.sleep(2)'], listener.getsockname()[1], timeout=.3)
