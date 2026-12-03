import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/runtime_api'))
sys.path.insert(0, str(ROOT / 'src/vision'))

import project_vision_retention
import project_vision_retention_sweep
import runtime_retention


@pytest.mark.parametrize('flags', [['--execute'], ['--execute', '--allow-delete']])
def test_scheduled_archive_sweep_cannot_enable_deletion(monkeypatch, flags):
    def refuse_database_access(*args, **kwargs):
        raise AssertionError('Deletion flags must be rejected before database access')

    monkeypatch.setattr(project_vision_retention_sweep.runpy, 'run_path', refuse_database_access)
    monkeypatch.setattr(sys, 'argv', ['project_vision_retention_sweep', *flags])
    with pytest.raises(SystemExit) as stopped:
        project_vision_retention_sweep.main()
    assert stopped.value.code == 2


def test_legacy_archive_execute_command_requires_new_manual_opt_in(monkeypatch):
    def refuse_database_access(*args, **kwargs):
        raise AssertionError('Deletion flags must be rejected before database access')

    monkeypatch.setitem(sys.modules, 'db', SimpleNamespace(
        engine=SimpleNamespace(connect=refuse_database_access)))
    monkeypatch.setattr(sys, 'argv', ['project_vision_retention', '--site-code', 'brea',
        '--candidate-id', 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', '--execute'])
    with pytest.raises(SystemExit) as stopped:
        project_vision_retention.main()
    assert stopped.value.code == 2


def test_legacy_runtime_execute_command_requires_new_manual_opt_in(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'argv', ['runtime_retention', '--root', str(tmp_path), '--execute'])
    with pytest.raises(SystemExit) as stopped:
        runtime_retention.main()
    assert stopped.value.code == 2
