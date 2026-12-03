import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src/vision"))

from runtime_retention import purge_runtime_results  # noqa: E402


NOW = datetime(2025, 2, 20, 12, tzinfo=timezone.utc)
INFERENCE_ID = "a" * 32


def _write_bundle(root, *, inference_id=INFERENCE_ID, age_days=15, original_saved=False,
                  result_name="result.json", extra=None, nested=False):
    folder = root / inference_id
    folder.mkdir(parents=True)
    payload = {
        "schema_version": "aloha-vision-service/1.0",
        "status": "completed",
        "inference_id": inference_id,
        "generated_utc": (NOW - timedelta(days=age_days)).isoformat(),
        "source": {"original_file_saved": original_saved},
    }
    (folder / result_name).write_text(json.dumps(payload), encoding="utf-8")
    (folder / "preview.jpg").write_bytes(b"generated-preview")
    if extra:
        for name, data in extra.items():
            (folder / name).write_bytes(data)
    if nested:
        (folder / "nested").mkdir()
    return folder


def test_expired_verified_bundle_is_dry_run_then_deleted(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    folder = _write_bundle(root)

    preview = purge_runtime_results(root, now=NOW)
    assert preview == {"scanned": 1, "eligible": 1, "deleted": 0, "skipped": 0,
                       "limit_reached": False, "dry_run": True}
    assert folder.is_dir()

    deleted = purge_runtime_results(root, now=NOW, execute=True, allow_delete=True,
                                    inference_ids=[INFERENCE_ID])
    assert deleted["deleted"] == 1
    assert deleted["dry_run"] is False
    assert not folder.exists()


def test_execute_without_manual_delete_opt_in_preserves_expired_bundle(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    folder = _write_bundle(root)
    before = {child.name: child.read_bytes() for child in folder.iterdir()}

    with pytest.raises(ValueError, match="allow_delete"):
        purge_runtime_results(root, now=NOW, execute=True)

    assert {child.name: child.read_bytes() for child in folder.iterdir()} == before


def test_manual_delete_requires_specific_runtime_inference_ids(tmp_path):
    root = tmp_path / 'results'
    root.mkdir()
    folder = _write_bundle(root)

    with pytest.raises(ValueError, match='inference_ids'):
        purge_runtime_results(root, now=NOW, execute=True, allow_delete=True)

    assert folder.is_dir()


def test_manual_delete_only_targets_named_runtime_bundle(tmp_path):
    root = tmp_path / 'results'
    root.mkdir()
    selected = _write_bundle(root)
    other = _write_bundle(root, inference_id='b' * 32)
    other_before = {child.name: child.read_bytes() for child in other.iterdir()}

    report = purge_runtime_results(root, now=NOW, execute=True, allow_delete=True,
                                   inference_ids=[INFERENCE_ID])

    assert report['deleted'] == 1
    assert not selected.exists()
    assert {child.name: child.read_bytes() for child in other.iterdir()} == other_before


def test_young_malformed_and_missing_result_bundles_are_preserved(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    _write_bundle(root, inference_id="b" * 32, age_days=13)
    malformed = root / ("c" * 32)
    malformed.mkdir()
    (malformed / "result.json").write_text("not json", encoding="utf-8")
    missing = root / ("d" * 32)
    missing.mkdir()
    (missing / "preview.jpg").write_bytes(b"preview")

    report = purge_runtime_results(root, now=NOW, execute=True, allow_delete=True,
                                   inference_ids=['b' * 32, 'c' * 32, 'd' * 32])
    assert report["deleted"] == 0
    assert report["skipped"] == 3
    assert all(path.is_dir() for path in (malformed, missing))


def test_original_saved_true_mismatch_unknown_and_nested_are_preserved(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    original = _write_bundle(root, inference_id="e" * 32, original_saved=True)
    mismatch = _write_bundle(root, inference_id="f" * 32)
    mismatch.joinpath("result.json").write_text(
        json.dumps({
            "schema_version": "aloha-vision-service/1.0", "status": "completed",
            "inference_id": "0" * 32, "generated_utc": (NOW - timedelta(days=15)).isoformat(),
            "source": {"original_file_saved": False},
        }), encoding="utf-8")
    unknown = _write_bundle(root, inference_id="1" * 32, extra={"unknown.bin": b"x"})
    nested = _write_bundle(root, inference_id="2" * 32, nested=True)

    report = purge_runtime_results(root, now=NOW, execute=True, allow_delete=True,
                                   inference_ids=['e' * 32, 'f' * 32, '1' * 32, '2' * 32])
    assert report["deleted"] == 0
    assert report["skipped"] == 4
    assert all(path.is_dir() for path in (original, mismatch, unknown, nested))


def test_root_and_child_symlinks_are_never_followed(tmp_path):
    root = tmp_path / "results"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    _write_bundle(outside, inference_id="3" * 32)
    link = root / ("3" * 32)
    try:
        link.symlink_to(outside / ("3" * 32), target_is_directory=True)
        root_link = tmp_path / "root-link"
        root_link.symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is unavailable")

    report = purge_runtime_results(root, now=NOW, execute=True, allow_delete=True,
                                   inference_ids=['3' * 32])
    assert report["deleted"] == 0
    assert link.is_symlink()
    assert purge_runtime_results(root_link, now=NOW, execute=True, allow_delete=True,
                                 inference_ids=['3' * 32])["deleted"] == 0
    assert root_link.is_symlink()


def test_folder_scan_bound_cannot_exceed_one_thousand(tmp_path):
    with pytest.raises(ValueError):
        purge_runtime_results(tmp_path, max_folders=1001)
