"""Connect existing file upload and schedule queries to external-agent extraction."""

import hashlib
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from pypdf.errors import PdfReadError
from pypdfium2 import PdfiumError
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from db import engine
from schedule_ingestion import (ExtractionDraft, Input, PROMPT_VERSION, prepare_pdf,
                                read_pdf, validate_extraction)
from storage import file_path, inspect_file, register_file, require_file

router = APIRouter(prefix="/sites/{site_code}/schedules/{version}/extractions", tags=["schedule ingestion"])
PROMPT = Path(__file__).parent / "prompts/schedule-extraction.md"


class SourceInput(Input):
    source_file_id: UUID


class ExtractionInput(SourceInput):
    draft: ExtractionDraft
    document_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)


def context_source(request, site_code, version, source_file_id):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", site_code) or not re.fullmatch(r"v[0-9]{3,}", version):
        raise ValueError("Invalid site code or schedule version")
    tables = request.app.state.tables
    with engine.connect() as conn:
        site = conn.execute(select(tables["sites"]).where(
            tables["sites"].c.code == site_code)).mappings().first()
        if site is None:
            raise HTTPException(404, "Site not found")
        source = require_file(conn, tables["files"], source_file_id, "schedule_pdf")
    accepted = [f"sites/{site_code}/{folder}/{version}" for folder in ("schedule", "schedules")]
    prefix = next((value for value in accepted if source["relative_path"].startswith(value + "/originals/")), None)
    if prefix is None:
        raise ValueError("PDF must be under this site's schedule version originals/ directory")
    return dict(site), source, prefix


def save_json(relative, data):
    content = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    if len(content) > 32 * 1024 * 1024:
        raise ValueError("Extraction report exceeds 32 MiB")
    target = file_path(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            staging = Path(stream.name)
            stream.write(content)
        try:
            os.link(staging, target)
        except FileExistsError:
            if target.read_bytes() != content:
                raise ValueError("Existing extraction artifact differs; refusing to overwrite") from None
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)
    return target


def audit_artifact(payload, prefix, report):
    data = payload.model_dump(mode="json")
    # Preserve fingerprints for legacy inputs that did not carry a surface tag.
    for task in data["draft"]["tasks"]:
        if task.get("surface_type") is None:
            task.pop("surface_type", None)
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    relative = f"{prefix}/extractions/{fingerprint}/validation.json"
    path = save_json(relative, {"input": data, "validation": report})
    size, digest = inspect_file(path, "source_manifest")
    return relative, size, digest, fingerprint


def validate_payload(payload, source, project_name):
    pages, digest = read_pdf(file_path(source["relative_path"]))
    if digest != source["sha256"]:
        raise ValueError("PDF changed during processing")
    return validate_extraction(payload.draft, pages, digest, project_name=project_name)


@router.post("/prepare")
def prepare(request: Request, site_code: str, version: str, payload: SourceInput):
    try:
        site, source, prefix = context_source(request, site_code, version, payload.source_file_id)
        run_prefix = f"{prefix}/extractions/{uuid4()}"
        directory = file_path(run_prefix)
        directory.parent.mkdir(parents=True, exist_ok=True)
        packet = prepare_pdf(file_path(source["relative_path"]), directory)
        if packet["pdf_sha256"] != source["sha256"]:
            raise ValueError("Prepared PDF checksum differs")
        packet.update(site_code=site_code, version=version, source_file_id=str(payload.source_file_id),
                      expected_project_summary_name=site["name"],
                      prompt=PROMPT.read_text(encoding="utf-8"))
        tables = request.app.state.tables
        with engine.begin() as conn:
            for page in packet["pages"]:
                for image in page["images"]:
                    relative = f"{run_prefix}/{image['path']}"
                    size, digest = inspect_file(file_path(relative), "schedule_page")
                    row = register_file(conn, tables["files"], relative, "schedule_page", size, digest)
                    image.update(file_id=str(row["id"]), download_url=f"/files/{row['id']}/download")
            relative = f"{run_prefix}/packet.json"
            path = save_json(relative, packet)
            size, digest = inspect_file(path, "source_manifest")
            packet_file = register_file(conn, tables["files"], relative, "source_manifest", size, digest)
        return {"packet_file_id": packet_file["id"], "packet": packet,
                "download_url": f"/files/{packet_file['id']}/download"}
    except (ValueError, OSError, PdfReadError, PdfiumError) as error:
        raise HTTPException(422, str(error)) from None


@router.post("/validate")
def validate(request: Request, site_code: str, version: str, payload: ExtractionInput):
    try:
        site, source, prefix = context_source(request, site_code, version, payload.source_file_id)
        report = validate_payload(payload, source, site["name"])
        relative, size, digest, _ = audit_artifact(payload, prefix, report)
        with engine.begin() as conn:
            artifact = register_file(conn, request.app.state.tables["files"], relative,
                                     "source_manifest", size, digest)
        return {"report": report, "report_file_id": artifact["id"],
                "download_url": f"/files/{artifact['id']}/download"}
    except (ValueError, OSError, PdfReadError) as error:
        raise HTTPException(422, str(error)) from None


def register_tasks(conn, tables, site_id, version, payload, fingerprint):
    schedules, sources, tasks = (tables[name] for name in ("schedules", "schedule_sources", "schedule_tasks"))
    # Lock the existing site even for a new version, so competing imports cannot race.
    conn.execute(select(tables["sites"].c.id).where(tables["sites"].c.id == site_id).with_for_update()).one()
    schedule = conn.execute(select(schedules).where(
        schedules.c.site_id == site_id, schedules.c.version == version)).mappings().first()
    marker = f"validated:{PROMPT_VERSION}:{fingerprint}"
    if schedule is not None:
        existing = conn.execute(select(sources).where(
            sources.c.schedule_id == schedule["id"], sources.c.file_id == payload.source_file_id)).mappings().first()
        if existing is not None:
            if existing["description"] != marker:
                raise HTTPException(409, "Source was already imported with different or legacy data; use a new version")
            rows = conn.execute(select(tasks).where(tasks.c.schedule_source_id == existing["id"])
                                .order_by(tasks.c.display_order)).mappings().all()
            ids = {row["source_task_id"]: row["id"] for row in rows}
            if len(rows) != len(payload.draft.tasks):
                raise HTTPException(409, "Stored task list changed after import")
            for row, expected in zip(rows, payload.draft.tasks):
                if (row["source_task_id"], row["week"], row["task_name"], row["start"], row["finish"],
                    row["predecessor_id"], row["successor_id"]) != (
                    expected.source_task_id, expected.week, expected.task_name, expected.start, expected.finish,
                    ids.get(expected.predecessor_source_id), ids.get(expected.successor_source_id)):
                    raise HTTPException(409, "Stored task values changed after import")
            return {"status": "existing", "schedule_id": schedule["id"], "source_id": existing["id"],
                    "tasks": [{"id": row["id"], "source_task_id": row["source_task_id"]} for row in rows]}
        schedule_id = schedule["id"]
        if schedule["document_date"] != payload.document_date:
            raise HTTPException(409, "Additional PDF has a different schedule document date")
    else:
        schedule_id = uuid4()
        conn.execute(insert(schedules).values(id=schedule_id, site_id=site_id, version=version,
                                              document_date=payload.document_date, description=payload.description))
    offset = conn.execute(select(func.coalesce(func.max(tasks.c.display_order), 0)).where(
        tasks.c.schedule_id == schedule_id)).scalar_one()
    source_order = conn.execute(select(func.coalesce(func.max(sources.c.display_order), 0)).where(
        sources.c.schedule_id == schedule_id)).scalar_one() + 1
    source_id = uuid4()
    conn.execute(insert(sources).values(id=source_id, schedule_id=schedule_id,
                                        file_id=payload.source_file_id, display_order=source_order, description=marker))
    ids = {task.source_task_id: uuid4() for task in payload.draft.tasks}
    rows = [{"id": ids[task.source_task_id], "schedule_id": schedule_id, "schedule_source_id": source_id,
             "source_task_id": task.source_task_id, "display_order": offset + task.display_order,
             "week": task.week, "task_name": task.task_name, "surface_type": task.surface_type,
             "start": task.start, "finish": task.finish,
             "predecessor_id": ids.get(task.predecessor_source_id),
             "successor_id": ids.get(task.successor_source_id)} for task in payload.draft.tasks]
    conn.execute(insert(tasks), rows)
    return {"status": "created", "schedule_id": schedule_id, "source_id": source_id,
            "tasks": [{"id": row["id"], "source_task_id": row["source_task_id"]} for row in rows]}


@router.post("/import")
def import_verified(request: Request, site_code: str, version: str, payload: ExtractionInput):
    try:
        site, source, prefix = context_source(request, site_code, version, payload.source_file_id)
        report = validate_payload(payload, source, site["name"])
        if report["status"] != "passed":
            raise HTTPException(422, {"message": "Extraction did not pass; no schedule tasks were inserted", "report": report})
        relative, size, digest, fingerprint = audit_artifact(payload, prefix, report)
        with engine.begin() as conn:
            if getattr(request.app.state, 'schedule_empty_only', False):
                # Queue imports cannot append to a schedule created after the worker's initial check.
                conn.execute(select(request.app.state.tables['sites'].c.id).where(
                    request.app.state.tables['sites'].c.id == site['id']).with_for_update()).one()
                installed = conn.execute(select(request.app.state.tables['schedules'].c.id).where(
                    request.app.state.tables['schedules'].c.site_id == site['id'])).first()
                if installed:
                    raise HTTPException(409, 'Existing schedule requires reconciliation')
            result = register_tasks(conn, request.app.state.tables, site["id"], version, payload, fingerprint)
            artifact = register_file(conn, request.app.state.tables["files"], relative,
                                     "source_manifest", size, digest)
        return {**result, "task_count": len(result["tasks"]), "report_file_id": artifact["id"], "validation": report}
    except IntegrityError:
        raise HTTPException(409, "Schedule registration conflicts; transaction rolled back") from None
    except (ValueError, OSError, PdfReadError) as error:
        raise HTTPException(422, str(error)) from None
