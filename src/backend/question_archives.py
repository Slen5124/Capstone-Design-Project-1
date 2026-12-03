"""Index uploaded question/answer Markdown files by site and question time."""
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePosixPath
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field, model_validator
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from db import engine
from records import Input
from storage import require_file
from weekly_reports import site_row

router = APIRouter(prefix="/sites/{site_code}/questions", tags=["question archives"])


class QuestionInput(Input):
    title: str = Field(min_length=1, max_length=200)
    asked_at: datetime
    archive_file_id: UUID
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_time(self):
        if self.asked_at.tzinfo is None or self.asked_at.utcoffset() is None:
            raise ValueError("asked_at must include a timezone")
        return self


@router.post("", status_code=201)
def create_question(site_code: str, payload: QuestionInput, request: Request):
    tables = request.app.state.tables
    table = tables["question_archives"]
    try:
        with engine.begin() as conn:
            site = site_row(conn, tables, site_code)
            archive = require_file(conn, tables["files"], payload.archive_file_id, "question_md")
            local_day = payload.asked_at.astimezone(ZoneInfo(site["timezone"])).date()
            prefix = f"sites/{site_code}/questions/{local_day.isoformat()}/"
            relative = archive["relative_path"]
            if (not relative.startswith(prefix) or "/" in relative[len(prefix):]
                    or PurePosixPath(relative).suffix.lower() != ".md"):
                raise HTTPException(422, "Archive must be directly under this site's questions/local-date/ as .md")
            row = conn.execute(insert(table).values(
                site_id=site["id"], **payload.model_dump(),
            ).returning(table)).mappings().one()
            return {**dict(row), "archive_relative_path": relative}
    except IntegrityError:
        raise HTTPException(409, "Question archive already registered or reference conflicts") from None
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422, str(error)) from None


@router.get("")
def list_questions(site_code: str, request: Request, on_date: date | None = None,
                   limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    tables = request.app.state.tables
    table, files = tables["question_archives"], tables["files"]
    with engine.connect() as conn:
        site = site_row(conn, tables, site_code)
        query = select(table, files.c.relative_path.label("archive_relative_path")).join(
            files, table.c.archive_file_id == files.c.id).where(table.c.site_id == site["id"])
        if on_date is not None:
            zone = ZoneInfo(site["timezone"])
            start = datetime.combine(on_date, datetime.min.time(), tzinfo=zone)
            end = datetime.combine(on_date + timedelta(days=1), datetime.min.time(), tzinfo=zone)
            query = query.where(table.c.asked_at >= start.astimezone(timezone.utc),
                                table.c.asked_at < end.astimezone(timezone.utc))
        return [dict(row) for row in conn.execute(query.order_by(
            table.c.asked_at.desc(), table.c.id).limit(limit).offset(offset)).mappings()]


@router.get("/{question_id}")
def get_question(site_code: str, question_id: UUID, request: Request):
    tables = request.app.state.tables
    table, files = tables["question_archives"], tables["files"]
    with engine.connect() as conn:
        site = site_row(conn, tables, site_code)
        row = conn.execute(select(table, files.c.relative_path.label("archive_relative_path")).join(
            files, table.c.archive_file_id == files.c.id).where(
            table.c.site_id == site["id"], table.c.id == question_id)).mappings().first()
        if row is None:
            raise HTTPException(404, "Question archive not found")
        return dict(row)
