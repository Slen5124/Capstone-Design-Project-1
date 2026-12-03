import hashlib
import json
import os
from pathlib import Path, PurePosixPath

from sqlalchemy import insert, select


ROOT = Path(os.getenv("ALO_STORAGE_ROOT", "/home/ubuntu/alo-data")).resolve()
KINDS = {"photo", "result_json", "changes_json", "report_md", "gt_archive", "gt_manifest",
         "model_weights", "model_config", "model_classes", "model_metrics", "schedule_pdf", "schedule_page", "operations_md", "source_manifest", "weekly_report", "weekly_report_metadata", "question_md"}


def reject_constant(value):
    raise ValueError(f"Non-finite JSON number: {value}")


def file_path(relative):
    value = PurePosixPath(relative)
    if (not relative or value.is_absolute() or str(value) != relative or ".." in value.parts
            or ":" in relative or "\\" in relative or value.parts[0] not in {"sites", "gt", "models"}):
        raise ValueError("Use a canonical relative path under sites/, gt/ or models/")
    path = ROOT / relative
    if not path.resolve().is_relative_to(ROOT) or path.is_symlink():
        raise ValueError("File path escapes storage or is a symlink")
    return path


def inspect_file(path, kind):
    if kind not in KINDS or not path.is_file():
        raise ValueError("Invalid file kind or missing file")
    if path.stat().st_size == 0:
        raise ValueError("Empty files cannot be marked ready")
    if kind in {"photo", "schedule_page"}:
        with path.open("rb") as stream:
            header = stream.read(12)
        if not (header.startswith(b"\xff\xd8\xff") or header.startswith(b"\x89PNG\r\n\x1a\n")
                or (header[:4] == b"RIFF" and header[8:12] == b"WEBP")):
            raise ValueError("Photos must have JPEG, PNG or WebP headers")
    if kind in {"schedule_pdf", "weekly_report"}:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Document must be PDF")
    if kind.endswith("_json") or kind in {"gt_manifest", "model_config", "model_classes", "model_metrics", "source_manifest", "weekly_report_metadata"}:
        if path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("JSON exceeds 32 MiB")
        with path.open(encoding="utf-8") as stream:
            data = json.load(stream, parse_constant=reject_constant)
        if not isinstance(data, (dict, list)):
            raise ValueError("JSON must contain an object or array")
    if kind == "gt_archive":
        import zipfile
        if not zipfile.is_zipfile(path):
            raise ValueError("GT archive must be ZIP; it will not be extracted here")
    if kind in {"report_md", "operations_md", "question_md"}:
        if path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Markdown exceeds 4 MiB")
        path.read_text(encoding="utf-8")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return path.stat().st_size, digest


def register_file(connection, table, relative, kind, size, digest):
    existing = connection.execute(select(table).where(table.c.relative_path == relative)).mappings().first()
    if existing:
        if (existing["kind"], existing["size_bytes"], existing["sha256"], existing["status"]) != (kind, size, digest, "ready"):
            raise ValueError("Existing file registration differs")
        return dict(existing)
    return dict(connection.execute(insert(table).values(
        relative_path=relative, kind=kind, size_bytes=size, sha256=digest, status="ready",
    ).returning(table)).mappings().one())


def require_file(connection, table, file_id, kind):
    file = connection.execute(select(table).where(table.c.id == file_id)).mappings().first()
    if file is None or file["kind"] != kind or file["status"] != "ready":
        raise ValueError(f"A ready {kind} file is required")
    path = file_path(file["relative_path"])
    size, digest = inspect_file(path, kind)
    if (size, digest) != (file["size_bytes"], file["sha256"]):
        raise ValueError("Stored bytes differ from the registered checksum")
    return file
