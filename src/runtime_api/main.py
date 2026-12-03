import logging
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path, PurePosixPath
from uuid import UUID
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import insert, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from db import engine, load_tables
from records import router as records_router
from drive import recover_interrupted, router as drive_router
from schedule_api import router as schedule_router
from schedule_tags import router as tags_router
from weekly_reports import router as weekly_router
from question_archives import router as questions_router


@asynccontextmanager
async def lifespan(app):
    with engine.connect() as connection:
        app.state.tables = load_tables(connection)
    with engine.begin() as connection:
        recover_interrupted(connection, app.state.tables["files"])
    yield
    engine.dispose()


# shortcut: no authentication while bound to loopback; add auth and HTTPS before public access.
app = FastAPI(title="Alo Backend", version="0.1.0", lifespan=lifespan)
app.include_router(records_router)
app.include_router(drive_router)
app.include_router(schedule_router)
app.include_router(tags_router)
app.include_router(weekly_router)
app.include_router(questions_router)
storage_root = Path(os.getenv("ALO_STORAGE_ROOT", "/home/ubuntu/alo-data")).resolve()


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, error: SQLAlchemyError):
    logging.error("Database request failed (%s)", type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database request failed"})


def get_site(connection, code):
    table = app.state.tables["sites"]
    row = connection.execute(select(table).where(table.c.code == code)).mappings().first()
    if row is None:
        raise HTTPException(404, "Site not found")
    return row


def get_schedule(connection, code, version):
    site = get_site(connection, code)
    table = app.state.tables["schedules"]
    row = connection.execute(select(table).where(
        table.c.site_id == site["id"], table.c.version == version,
    )).mappings().first()
    if row is None:
        raise HTTPException(404, "Schedule not found")
    return row


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.get("/sites")
def list_sites(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    table = app.state.tables["sites"]
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(
            select(table).order_by(table.c.code).limit(limit).offset(offset),
        ).mappings()]


@app.get("/sites/{site_code}/schedules")
def list_schedules(site_code: str, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    table = app.state.tables["schedules"]
    with engine.connect() as connection:
        site = get_site(connection, site_code)
        return [dict(row) for row in connection.execute(select(table).where(
            table.c.site_id == site["id"],
        ).order_by(table.c.version).limit(limit).offset(offset)).mappings()]


@app.get("/sites/{site_code}/schedules/{version}/tasks")
def list_tasks(site_code: str, version: str, on_date: date | None = None, week: str | None = None,
               surface_type: Literal["floor", "ceiling", "wall", "null"] | None = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    tasks = app.state.tables["schedule_tasks"]
    predecessor, successor = tasks.alias("predecessor"), tasks.alias("successor")
    with engine.connect() as connection:
        schedule = get_schedule(connection, site_code, version)
        query = select(tasks, predecessor.c.source_task_id.label("predecessor_source_id"),
                       successor.c.source_task_id.label("successor_source_id")).select_from(
            tasks.outerjoin(predecessor, tasks.c.predecessor_id == predecessor.c.id)
            .outerjoin(successor, tasks.c.successor_id == successor.c.id)
        ).where(tasks.c.schedule_id == schedule["id"])
        if on_date is not None:
            query = query.where(tasks.c.start <= on_date, tasks.c.finish >= on_date)
        if week is not None:
            query = query.where(tasks.c.week == week)
        if surface_type == "null":
            query = query.where(tasks.c.surface_type.is_(None))
        elif surface_type is not None:
            query = query.where(tasks.c.surface_type == surface_type)
        return [dict(row) for row in connection.execute(
            query.order_by(tasks.c.display_order, tasks.c.id).limit(limit).offset(offset),
        ).mappings()]


@app.get("/sites/{site_code}/schedules/{version}/sources")
def list_sources(site_code: str, version: str):
    sources, files = (app.state.tables[name] for name in ("schedule_sources", "files"))
    with engine.connect() as connection:
        schedule = get_schedule(connection, site_code, version)
        query = select(sources, files.c.relative_path, files.c.sha256, files.c.size_bytes,
                       files.c.status).join(files, sources.c.file_id == files.c.id).where(
            sources.c.schedule_id == schedule["id"],
        ).order_by(sources.c.display_order, sources.c.id)
        return [dict(row) for row in connection.execute(query).mappings()]


@app.get("/files/{file_id}/download")
def download_file(file_id: UUID):
    files = app.state.tables["files"]
    with engine.connect() as connection:
        file = connection.execute(select(files).where(files.c.id == file_id)).mappings().first()
    if file is None:
        raise HTTPException(404, "File not found")
    if file["status"] != "ready":
        raise HTTPException(409, "File is not ready")
    relative = PurePosixPath(file["relative_path"])
    if relative.is_absolute() or ".." in relative.parts or "\\" in str(relative):
        raise HTTPException(409, "Invalid stored file path")
    path = (storage_root / str(relative)).resolve()
    if not path.is_relative_to(storage_root) or not path.is_file():
        raise HTTPException(404, "Stored file is unavailable")
    if path.stat().st_size != file["size_bytes"]:
        raise HTTPException(409, "Stored file size differs")
    return FileResponse(path, filename=path.name, media_type="application/octet-stream")


class LocationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


@app.get("/sites/{site_code}/locations")
def list_locations(site_code: str, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    table = app.state.tables["locations"]
    with engine.connect() as connection:
        site = get_site(connection, site_code)
        return [dict(row) for row in connection.execute(select(table).where(
            table.c.site_id == site["id"],
        ).order_by(table.c.code).limit(limit).offset(offset)).mappings()]


@app.post("/sites/{site_code}/locations", status_code=201)
def create_location(site_code: str, payload: LocationInput):
    table = app.state.tables["locations"]
    try:
        with engine.begin() as connection:
            site = get_site(connection, site_code)
            row = connection.execute(insert(table).values(
                site_id=site["id"], **payload.model_dump(),
            ).returning(table)).mappings().one()
        return dict(row)
    except IntegrityError:
        raise HTTPException(409, "Location conflicts with existing data") from None
