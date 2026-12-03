import argparse
import hashlib
import json
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import insert, select, text
from sqlalchemy.exc import SQLAlchemyError

from db import engine, load_tables


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source_task_id: str = Field(min_length=1)
    display_order: int = Field(ge=0)
    week: str = Field(min_length=1)
    task_name: str = Field(min_length=1)
    surface_type: Literal["floor", "ceiling", "wall"] | None = None
    start: date
    finish: date
    predecessor_source_id: str | None = None
    successor_source_id: str | None = None


class ScheduleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site_code: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    site_name: str = Field(min_length=1)
    timezone: str
    version: str = Field(pattern=r"^v[0-9]{3,}$")
    document_date: date
    description: str
    pdf_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    tasks: list[TaskInput] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def validate_tasks(self):
        ZoneInfo(self.timezone)
        tasks = {task.source_task_id: task for task in self.tasks}
        if len(tasks) != len(self.tasks):
            raise ValueError("Duplicate source task ID")
        if len({task.display_order for task in self.tasks}) != len(self.tasks):
            raise ValueError("Duplicate display order")
        for task in self.tasks:
            if task.finish < task.start:
                raise ValueError(f"Invalid dates: {task.source_task_id}")
            for other_id, reciprocal in (
                (task.predecessor_source_id, "successor_source_id"),
                (task.successor_source_id, "predecessor_source_id"),
            ):
                if other_id is not None and (
                    other_id == task.source_task_id
                    or other_id not in tasks
                    or getattr(tasks[other_id], reciprocal) != task.source_task_id
                ):
                    raise ValueError(f"Invalid reciprocal link: {task.source_task_id}")
        completed = set()
        for task in self.tasks:
            chain = set()
            current = task.source_task_id
            while current is not None and current not in completed:
                if current in chain:
                    raise ValueError("Schedule contains a cycle")
                chain.add(current)
                current = tasks[current].successor_source_id
            completed.update(chain)
        return self


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def import_schedule(payload, pdf, storage_root):
    if not pdf.is_file() or pdf.is_symlink():
        raise ValueError("PDF must be a regular file")
    with pdf.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError("Not a PDF file")
    if digest(pdf) != payload.pdf_sha256:
        raise ValueError("PDF checksum differs from the input manifest")
    storage_root.mkdir(parents=True, exist_ok=True)
    root = storage_root.resolve()
    relative = f"sites/{payload.site_code}/schedules/{payload.version}/originals/gantt.pdf"
    target = root / relative
    if not target.parent.resolve().is_relative_to(root):
        raise ValueError("PDF parent escapes the storage root")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.resolve().is_relative_to(root) or target.is_symlink():
        raise ValueError("PDF destination escapes the storage root")
    staging = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as destination:
            staging = Path(destination.name)
            with pdf.open("rb") as source:
                shutil.copyfileobj(source, destination)
        if digest(staging) != payload.pdf_sha256:
            raise ValueError("Copied PDF checksum mismatch; no DB rows were inserted")
        try:
            os.link(staging, target)
        except FileExistsError:
            if not target.is_file() or digest(target) != payload.pdf_sha256:
                raise ValueError("Existing PDF differs; refusing to overwrite") from None
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)
    # File copies outlive failed DB transactions so the same input can be retried.
    with engine.begin() as connection:
        tables = load_tables(connection)
        sites, schedules = tables["sites"], tables["schedules"]
        files, sources, tasks = (tables[name] for name in ("files", "schedule_sources", "schedule_tasks"))
        # Serialize this importer by site, including first-time site creation.
        connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:code, 0))"), {"code": payload.site_code})
        site = connection.execute(select(sites).where(sites.c.code == payload.site_code)).mappings().first()
        if site is None:
            site_id = connection.execute(insert(sites).values(
                code=payload.site_code, name=payload.site_name, timezone=payload.timezone,
            ).returning(sites.c.id)).scalar_one()
        else:
            if site["timezone"] != payload.timezone:
                raise ValueError("Existing site timezone differs")
            site_id = site["id"]
        existing = connection.execute(select(schedules.c.id).where(
            schedules.c.site_id == site_id, schedules.c.version == payload.version,
        )).first()
        if existing:
            raise ValueError("This schedule version already exists; no rows were changed")
        file = connection.execute(select(files).where(files.c.relative_path == relative)).mappings().first()
        if file:
            if (file["kind"], file["status"], file["sha256"], file["size_bytes"]) != (
                "schedule_pdf", "ready", payload.pdf_sha256, target.stat().st_size,
            ):
                raise ValueError("Existing file registration differs")
            file_id = file["id"]
        else:
            file_id = connection.execute(insert(files).values(
                relative_path=relative, kind="schedule_pdf", status="ready",
                size_bytes=target.stat().st_size, sha256=payload.pdf_sha256,
            ).returning(files.c.id)).scalar_one()
        schedule_id = uuid4()
        source_id = uuid4()
        connection.execute(insert(schedules).values(
            id=schedule_id, site_id=site_id, version=payload.version,
            document_date=payload.document_date, description=payload.description,
        ))
        connection.execute(insert(sources).values(
            id=source_id, schedule_id=schedule_id, file_id=file_id, display_order=1,
            description="Original PDF; task values and known links supplied by the user",
        ))
        ids = {task.source_task_id: uuid4() for task in payload.tasks}
        rows = []
        for task in payload.tasks:
            row = task.model_dump(exclude={"predecessor_source_id", "successor_source_id"})
            row.update(
                id=ids[task.source_task_id], schedule_id=schedule_id, schedule_source_id=source_id,
                predecessor_id=ids.get(task.predecessor_source_id),
                successor_id=ids.get(task.successor_source_id),
            )
            rows.append(row)
        connection.execute(insert(tasks), rows)
    return {"schedule_id": str(schedule_id), "site": payload.site_code,
            "version": payload.version, "tasks": len(rows), "pdf": relative}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import a schedule into the existing alo_db")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()
    try:
        payload = ScheduleInput.model_validate_json(args.manifest.read_text(encoding="utf-8"))
        result = import_schedule(payload, args.pdf, Path(os.getenv("ALO_STORAGE_ROOT", "/home/ubuntu/alo-data")))
    except SQLAlchemyError:
        parser.exit(1, "Database import failed; this transaction was rolled back. Check server logs/schema.\n")
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Import stopped: {error}\n")
    else:
        print(json.dumps(result, ensure_ascii=False))
