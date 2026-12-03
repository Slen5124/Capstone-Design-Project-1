"""Safely remove expired generated Vision runtime result bundles.

Only the runtime's immediate, generated result folders are considered. Deletion
requires a separate manual opt-in and explicit inference IDs after a dry run.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


DEFAULT_RESULTS_ROOT = Path("/var/lib/alo-vision/runtime/results")
RETENTION = timedelta(days=14)
MAX_FOLDERS = 1000
INFERENCE_ID = re.compile(r"^[0-9a-f]{32}$")
KNOWN_ARTIFACTS = frozenset({
    "result.json",
    "state_confidence.npy",
    "preview.jpg",
    "semantic_mask.png",
    "state_mask.png",
    "image_content_mask.png",
    "wall_surface_mask.png",
    "ceiling_surface_mask.png",
    "floor_surface_mask.png",
    "wall_installation_overlay.png",
    "ceiling_installation_overlay.png",
    "floor_installation_overlay.png",
    "surfaces_overlay.png",
    "installation_overlay.png",
})


def _empty(dry_run: bool) -> dict[str, Any]:
    return {
        "scanned": 0,
        "eligible": 0,
        "deleted": 0,
        "skipped": 0,
        "limit_reached": False,
        "dry_run": dry_run,
    }


def _aware_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _verified_bundle(folder: Path, now: datetime) -> list[Path] | None:
    """Return verified children, or None when the folder is unsafe/ineligible."""
    if folder.is_symlink() or not folder.is_dir() or not INFERENCE_ID.fullmatch(folder.name):
        return None

    children = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return None
    for child in entries:
        if child.is_symlink() or not child.is_file() or child.name not in KNOWN_ARTIFACTS:
            return None
        children.append(child)
    result = folder / "result.json"
    if result not in children:
        return None

    try:
        payload = json.loads(result.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("schema_version") != "aloha-vision-service/1.0":
        return None
    if payload.get("status") != "completed" or payload.get("inference_id") != folder.name:
        return None
    generated = _aware_timestamp(payload.get("generated_utc"))
    if generated is None or generated >= now.astimezone(timezone.utc) - RETENTION:
        return None
    source = payload.get("source")
    if not isinstance(source, dict) or source.get("original_file_saved") is not False:
        return None
    return children


def purge_runtime_results(root: str | Path = DEFAULT_RESULTS_ROOT, *, now: datetime | None = None,
                          execute: bool = False, max_folders: int = MAX_FOLDERS,
                          allow_delete: bool = False,
                          inference_ids: list[str] | None = None) -> dict[str, Any]:
    """Report or delete expired, fully verified generated result folders.

    The scan is limited to immediate 32-hex inference folders and at most 1000
    such folders.  No recursive delete is used; every child and the folder are
    rechecked immediately before removal.
    """
    if not 1 <= max_folders <= MAX_FOLDERS:
        raise ValueError(f"max_folders must be between 1 and {MAX_FOLDERS}")
    if execute and allow_delete is not True:
        raise ValueError('deletion requires allow_delete=True after a reviewed dry run')
    if execute and not inference_ids:
        raise ValueError('execute mode requires explicit inference_ids')
    requested = set(inference_ids) if inference_ids else None
    if requested is not None and any(not isinstance(value, str) or not INFERENCE_ID.fullmatch(value)
                                     for value in requested):
        raise ValueError('inference_ids must contain only 32-character lowercase hexadecimal IDs')
    dry_run = not execute
    report = _empty(dry_run)
    root_path = Path(root)
    if root_path.is_symlink() or not root_path.is_dir():
        report["skipped"] = 1
        return report
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    folder_count = 0
    try:
        entries = sorted(root_path.iterdir(), key=lambda item: item.name)
    except OSError:
        report["skipped"] = 1
        return report
    for folder in entries:
        if requested is not None and folder.name not in requested:
            continue
        if not folder.is_dir() and not folder.is_symlink():
            continue
        folder_count += 1
        if folder_count > max_folders:
            report["limit_reached"] = True
            break
        report["scanned"] += 1
        children = _verified_bundle(folder, current)
        if children is None:
            report["skipped"] += 1
            continue
        report["eligible"] += 1
        if dry_run:
            continue
        try:
            # unlink only the exact, previously validated regular children.
            for child in children:
                if child.is_symlink() or not child.is_file() or child.parent != folder:
                    raise OSError("runtime result child changed during validation")
                child.unlink()
            folder.rmdir()
        except OSError:
            report["skipped"] += 1
            continue
        report["deleted"] += 1
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_RESULTS_ROOT)
    parser.add_argument("--execute", action="store_true", help="delete verified expired bundles")
    parser.add_argument("--allow-delete", action="store_true", help="opt into manual deletion after review")
    parser.add_argument("--inference-id", action="append", default=[], help="a reviewed bundle ID to inspect or delete")
    args = parser.parse_args()
    if args.execute and (not args.allow_delete or not args.inference_id):
        parser.error('--execute requires --allow-delete and one or more reviewed --inference-id values')
    report = purge_runtime_results(args.root, execute=args.execute, allow_delete=args.allow_delete,
                                   inference_ids=args.inference_id or None)
    print(" ".join(f"{key}={value}" for key, value in report.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
