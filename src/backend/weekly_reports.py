"""Register immutable weekly originals and their metadata, using existing files."""
import json
import os
import tempfile
from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field, model_validator
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from db import engine
from records import Input
from storage import file_path, inspect_file, register_file, require_file

router = APIRouter(prefix="/sites/{site_code}/weekly-reports", tags=["weekly reports"])


class WeeklyInput(Input):
    week: str = Field(pattern=r"^w[1-9][0-9]*$")
    report_file_id: UUID
    schedule_id: UUID | None = None
    period_start: date | None = None
    period_finish: date | None = None
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_period(self):
        if (self.period_start is not None and self.period_finish is not None
                and self.period_finish < self.period_start):
            raise ValueError("period_finish must not precede period_start")
        return self


def site_row(conn, tables, code, lock=False):
    query = select(tables["sites"]).where(tables["sites"].c.code == code)
    if lock:
        query = query.with_for_update()
    row = conn.execute(query).mappings().first()
    if row is None:
        raise HTTPException(404, "Site not found")
    return row


@router.post("", status_code=201)
def create_weekly(site_code: str, payload: WeeklyInput, request: Request):
    tables = request.app.state.tables
    table = tables["weekly_reports"]
    try:
        with engine.begin() as conn:
            site = site_row(conn, tables, site_code, lock=True)
            if conn.execute(select(table.c.id).where(
                    table.c.site_id == site["id"], table.c.week == payload.week)).first():
                raise HTTPException(409, "This site's report week already exists; original is preserved")
            if payload.schedule_id is not None and conn.execute(select(tables["schedules"].c.id).where(
                    tables["schedules"].c.id == payload.schedule_id,
                    tables["schedules"].c.site_id == site["id"])).first() is None:
                raise HTTPException(422, "Schedule must belong to the same site")
            report = require_file(conn, tables["files"], payload.report_file_id, "weekly_report")
            prefix = f"sites/{site_code}/report/weekly_report/{payload.week}/"
            relative = report["relative_path"]
            if not relative.startswith(prefix) or "/" in relative[len(prefix):]:
                raise HTTPException(422, "Original must be directly under this site's report/weekly_report/wN/")
            if Path(relative).suffix.lower() != ".pdf":
                raise HTTPException(422, "Original must be a PDF file")
            metadata = {
                "schema_version": "weekly_report/1.0",
                "site_code": site_code,
                **payload.model_dump(mode="json"),
                "report_relative_path": relative,
                "report_size_bytes": report["size_bytes"],
                "report_sha256": report["sha256"],
            }
            metadata_relative = f"sites/{site_code}/report/meta_data/{payload.week}/metadata.json"
            content = json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
            target = file_path(metadata_relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = None
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                    staging = Path(stream.name)
                    stream.write(content)
                try:
                    # Preserve this immutable artifact for retry if DB registration fails.
                    os.link(staging, target)
                except FileExistsError:
                    if target.read_bytes() != content:
                        raise HTTPException(409, "Existing metadata differs; refusing to overwrite") from None
            finally:
                if staging is not None:
                    staging.unlink(missing_ok=True)
            size, digest = inspect_file(target, "weekly_report_metadata")
            meta_file = register_file(conn, tables["files"], metadata_relative,
                                      "weekly_report_metadata", size, digest)
            row = conn.execute(insert(table).values(
                site_id=site["id"],
                metadata_file_id=meta_file["id"],
                **payload.model_dump(),
            ).returning(table)).mappings().one()
            result = {**dict(row), "report_relative_path": relative,
                      "metadata_relative_path": metadata_relative}
        return result
    except IntegrityError:
        raise HTTPException(409, "Weekly report registration conflict; original preserved") from None
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422, str(error)) from None


@router.get("")
def list_weekly(site_code: str, request: Request,
                week: str | None = Query(default=None, pattern=r"^w[1-9][0-9]*$"),
                limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    ts = request.app.state.tables
    table = ts["weekly_reports"]
    original = ts["files"].alias("original")
    metadata = ts["files"].alias("metadata")
    with engine.connect() as conn:
        site = site_row(conn, ts, site_code)
        query = select(table, original.c.relative_path.label("report_relative_path"),
                       metadata.c.relative_path.label("metadata_relative_path")).join(
            original, table.c.report_file_id == original.c.id).join(
            metadata, table.c.metadata_file_id == metadata.c.id).where(table.c.site_id == site["id"])
        if week is not None:
            query = query.where(table.c.week == week)
        return [dict(row) for row in conn.execute(query.order_by(
            func.length(table.c.week), table.c.week, table.c.id).limit(limit).offset(offset)).mappings()]


@router.get("/{week}")
def get_weekly(site_code: str, week: str, request: Request):
    import re
    if re.fullmatch(r"w[1-9][0-9]*", week) is None:
        raise HTTPException(422, "Use original week w1/w2/...")
    rows = list_weekly(site_code, request, week=week, limit=1, offset=0)
    if not rows:
        raise HTTPException(404, "Weekly report not found")
    return rows[0]
