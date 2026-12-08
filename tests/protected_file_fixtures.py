"""Model provisioned file ownership in tests running as an unprivileged CI user."""
import os

import pytest


@pytest.fixture
def protected_files(monkeypatch):
    paths = set()
    real_stat, real_lstat, real_fstat = os.stat, os.lstat, os.fstat

    def owned(info):
        if info.st_uid == 0:
            return info
        values = list(info)
        values[4] = 0
        extras = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        return os.stat_result(values, extras)

    def metadata(path, info):
        if isinstance(path, (str, bytes, os.PathLike)) and os.path.abspath(path) in paths:
            return owned(info)
        return info

    def fstat(descriptor):
        info = real_fstat(descriptor)
        for path in paths:
            try:
                expected = real_lstat(path)
            except OSError:
                continue
            if (info.st_dev, info.st_ino) == (expected.st_dev, expected.st_ino):
                return owned(info)
        return info

    monkeypatch.setattr(os, 'stat', lambda path, *a, **kw: metadata(path, real_stat(path, *a, **kw)))
    monkeypatch.setattr(os, 'lstat', lambda path, *a, **kw: metadata(path, real_lstat(path, *a, **kw)))
    monkeypatch.setattr(os, 'fstat', fstat)
    # Only these exact fixture paths gain a synthetic owner; all other metadata stays real.
    return lambda path: paths.add(os.path.abspath(path))
