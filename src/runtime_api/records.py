import json
import os
import shutil
import tempfile
from datetime import date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from db import engine
from storage import ROOT, file_path, inspect_file, register_file, require_file


router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SiteInput(Input):
    code: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=200)
    timezone: str
    address: str | None = None
    description: str | None = None


@router.post("/sites", status_code=201)
def create_site(request: Request, payload: SiteInput):
    try:
        ZoneInfo(payload.timezone)
    except (KeyError, ValueError):
        raise HTTPException(422, "Use a valid IANA timezone") from None
    table = tables(request)["sites"]
    try:
        with engine.begin() as connection:
            return dict(connection.execute(insert(table).values(**payload.model_dump()).returning(table)).mappings().one())
    except IntegrityError:
        raise HTTPException(409, "Site code already exists") from None


def tables(request):
    return request.app.state.tables


@router.post("/files/upload", status_code=201)
async def upload_file(request: Request, relative_path: str, kind: str,
                      sha256: str = Query(pattern=r"^[0-9a-f]{64}$")):
    staging = None
    try:
        from storage import KINDS
        if kind not in KINDS:
            raise ValueError("Unknown file kind")
        target = file_path(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise HTTPException(409, "File path already exists; use a new revision")
        # Leave 5 GiB for PostgreSQL, logs and normal server operation.
        max_bytes = max(0, min(30 * 1024**3, shutil.disk_usage(ROOT).free - 5 * 1024**3))
        length = request.headers.get("content-length")
        if length is not None and int(length) > max_bytes:
            raise HTTPException(413, "Upload exceeds available storage")
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            staging = file_path(str((target.parent / stream.name).relative_to(ROOT)))
            total = 0
            async for chunk in request.stream():
                total += len(chunk)
                if total > max_bytes or shutil.disk_usage(ROOT).free < len(chunk) + 5 * 1024**3:
                    raise HTTPException(413, "Upload exceeds available storage")
                await run_in_threadpool(stream.write, chunk)
        def finalize():
            size, digest = inspect_file(staging, kind)
            if digest != sha256:
                raise HTTPException(422, "Upload checksum mismatch")
            os.link(staging, target)
            with engine.begin() as connection:
                return register_file(connection, tables(request)["files"], relative_path, kind, size, digest)
        result = await run_in_threadpool(finalize)
        return result
    except FileExistsError:
        raise HTTPException(409, "File path already exists") from None
    except IntegrityError:
        raise HTTPException(409, "File registration conflict") from None
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422, str(error)) from None
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


class FileInput(Input):
    relative_path: str
    kind: str


@router.post("/files/register", status_code=201)
def register_existing_file(request: Request, payload: FileInput):
    try:
        size, digest = inspect_file(file_path(payload.relative_path), payload.kind)
        with engine.begin() as connection:
            return register_file(connection, tables(request)["files"], payload.relative_path, payload.kind, size, digest)
    except IntegrityError:
        raise HTTPException(409, "File registration conflict") from None
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422, str(error)) from None


@router.get("/files")
def list_files(request: Request, kind: str | None = None, limit: int = Query(100, ge=1, le=500),
               offset: int = Query(0, ge=0)):
    table = tables(request)["files"]
    query = select(table)
    if kind is not None:
        query = query.where(table.c.kind == kind)
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query.order_by(table.c.created_at, table.c.id)
                                                       .limit(limit).offset(offset)).mappings()]


class GTInput(Input):
    name: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    version: str = Field(pattern=r"^v[0-9]{3,}$")
    archive_file_id: UUID
    manifest_file_id: UUID
    label_schema_version: str = Field(min_length=1)
    preprocessing_tool: str = Field(default="SAM3", min_length=1)
    description: str | None = None


@router.post("/gt-datasets", status_code=201)
def create_gt(request: Request, payload: GTInput):
    ts = tables(request)
    try:
        with engine.begin() as connection:
            archive = require_file(connection, ts["files"], payload.archive_file_id, "gt_archive")
            manifest = require_file(connection, ts["files"], payload.manifest_file_id, "gt_manifest")
            data = json.loads(file_path(manifest["relative_path"]).read_text(encoding="utf-8"))
            if not isinstance(data, dict) or any(data.get(key) != value for key, value in {
                "name": payload.name, "version": payload.version, "label_schema_version": payload.label_schema_version,
                "archive_sha256": archive["sha256"],
            }.items()):
                raise ValueError("Manifest must match name, version, label_schema_version and archive_sha256")
            return dict(connection.execute(insert(ts["gt_datasets"]).values(
                **payload.model_dump(), review_status="draft",
            ).returning(ts["gt_datasets"])).mappings().one())
    except IntegrityError:
        raise HTTPException(409, "GT dataset version already exists or references conflict") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


class ModelInput(Input):
    model_type: Literal["unet", "mask-rcnn", "deeplab-v3"]
    version: str = Field(pattern=r"^v[0-9]{3,}$")
    backbone: Literal["ResNet-50"] = "ResNet-50"
    gt_dataset_id: UUID | None = None
    weights_file_id: UUID
    config_file_id: UUID
    classes_file_id: UUID
    metrics_file_id: UUID | None = None
    trained_at: datetime | None = None
    code_version: str | None = None
    library_versions: dict = Field(default_factory=dict)
    description: str | None = None


class ReviewInput(Input):
    review_status: Literal["reviewed", "approved"]


@router.patch("/gt-datasets/{dataset_id}/review")
def review_gt(dataset_id: UUID, request: Request, payload: ReviewInput):
    from sqlalchemy import update
    ts = tables(request)
    table = ts["gt_datasets"]
    with engine.begin() as connection:
        row = connection.execute(select(table).where(table.c.id == dataset_id).with_for_update()).mappings().first()
        if row is None:
            raise HTTPException(404, "GT dataset not found")
        # shortcut: source ZIP label/split contract is unknown; enable approval after manifest validation exists.
        if payload.review_status == "approved":
            raise HTTPException(409, "GT approval requires ZIP manifest, labels and split-leakage validation; not implemented")
        expected_previous = "draft" if payload.review_status == "reviewed" else "reviewed"
        if row["review_status"] != expected_previous:
            raise HTTPException(409, "Review must advance draft -> reviewed -> approved")
        try:
            require_file(connection, ts["files"], row["archive_file_id"], "gt_archive")
            require_file(connection, ts["files"], row["manifest_file_id"], "gt_manifest")
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        return dict(connection.execute(update(table).where(table.c.id == dataset_id).values(
            review_status=payload.review_status,
        ).returning(table)).mappings().one())


@router.post("/sites/{site_code}/schedules/{version}/tasks/{task_id}/locations/{location_id}", status_code=201)
def link_task_location(site_code: str, version: str, task_id: UUID, location_id: UUID, request: Request):
    ts = tables(request)
    with engine.begin() as connection:
        site = connection.execute(select(ts["sites"]).where(ts["sites"].c.code == site_code)).mappings().first()
        if site is None:
            raise HTTPException(404, "Site not found")
        schedule = connection.execute(select(ts["schedules"]).where(
            ts["schedules"].c.site_id == site["id"], ts["schedules"].c.version == version,
        )).mappings().first()
        if schedule is None or connection.execute(select(ts["schedule_tasks"].c.id).where(
                ts["schedule_tasks"].c.id == task_id, ts["schedule_tasks"].c.schedule_id == schedule["id"])).first() is None:
            raise HTTPException(404, "Task not found in this schedule")
        if connection.execute(select(ts["locations"].c.id).where(ts["locations"].c.id == location_id,
                ts["locations"].c.site_id == site["id"])).first() is None:
            raise HTTPException(404, "Location not found in this site")
        table = ts["schedule_task_locations"]
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        statement = pg_insert(table).values(site_id=site["id"], schedule_id=schedule["id"],
            task_id=task_id, location_id=location_id).on_conflict_do_nothing()
        connection.execute(statement)
    return {"task_id": task_id, "location_id": location_id}


@router.post("/model-versions", status_code=201)
def create_model(request: Request, payload: ModelInput):
    ts = tables(request)
    try:
        with engine.begin() as connection:
            for field, kind in (("weights_file_id", "model_weights"), ("config_file_id", "model_config"),
                                ("classes_file_id", "model_classes"), ("metrics_file_id", "model_metrics")):
                file_id = getattr(payload, field)
                if file_id is not None:
                    require_file(connection, ts["files"], file_id, kind)
            if payload.gt_dataset_id is not None:
                gt = connection.execute(select(ts["gt_datasets"]).where(
                    ts["gt_datasets"].c.id == payload.gt_dataset_id,
                )).mappings().first()
                if gt is None or gt["review_status"] != "approved":
                    raise ValueError("Training dataset must be approved before model registration")
            if payload.trained_at is not None and payload.trained_at.utcoffset() is None:
                raise ValueError("trained_at must include a timezone")
            return dict(connection.execute(insert(ts["model_versions"]).values(
                **payload.model_dump(),
            ).returning(ts["model_versions"])).mappings().one())
    except IntegrityError:
        raise HTTPException(409, "Model version already exists or references conflict") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/gt-datasets")
def list_gt(request: Request, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    table = tables(request)["gt_datasets"]
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(select(table).order_by(table.c.name, table.c.version)
                                                       .limit(limit).offset(offset)).mappings()]


@router.get("/model-versions")
def list_models(request: Request, model_type: str | None = None, limit: int = Query(100, ge=1, le=500),
                offset: int = Query(0, ge=0)):
    table = tables(request)["model_versions"]
    query = select(table)
    if model_type is not None:
        query = query.where(table.c.model_type == model_type)
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query.order_by(table.c.model_type, table.c.version)
                                                       .limit(limit).offset(offset)).mappings()]


class DailyInput(Input):
    location_id: UUID
    observation_date: date
    captured_at: datetime
    photo_file_id: UUID
    model_version_id: UUID
    result_file_id: UUID
    changes_file_id: UUID | None = None
    report_file_id: UUID
    schedule_id: UUID | None = None
    status: Literal["completed"] = "completed"
    description: str | None = None


@router.post("/sites/{site_code}/daily-records", status_code=201)
def create_daily(site_code: str, request: Request, payload: DailyInput):
    ts = tables(request)
    try:
        with engine.begin() as connection:
            site = connection.execute(select(ts["sites"]).where(ts["sites"].c.code == site_code)).mappings().first()
            if site is None:
                raise HTTPException(404, "Site not found")
            location = connection.execute(select(ts["locations"]).where(
                ts["locations"].c.site_id == site["id"], ts["locations"].c.id == payload.location_id,
            ).with_for_update()).mappings().first()
            if location is None:
                raise HTTPException(404, "Location not found in this site")
            if payload.captured_at.utcoffset() is None or payload.captured_at.astimezone(ZoneInfo(site["timezone"])).date() != payload.observation_date:
                raise ValueError("captured_at must include a timezone and match the site's observation_date")
            if payload.status == "completed" and any(getattr(payload, key) is None for key in (
                    "model_version_id", "result_file_id", "report_file_id")):
                raise ValueError("Completed records require model, result JSON and report Markdown")
            for field, kind in (("photo_file_id", "photo"), ("result_file_id", "result_json"),
                                ("changes_file_id", "changes_json"), ("report_file_id", "report_md")):
                if getattr(payload, field) is not None:
                    require_file(connection, ts["files"], getattr(payload, field), kind)
            if payload.model_version_id is not None and connection.execute(select(ts["model_versions"].c.id).where(
                    ts["model_versions"].c.id == payload.model_version_id)).first() is None:
                raise ValueError("Model version not found")
            if payload.schedule_id is not None and connection.execute(select(ts["schedules"].c.id).where(
                    ts["schedules"].c.id == payload.schedule_id, ts["schedules"].c.site_id == site["id"])).first() is None:
                raise ValueError("Schedule does not belong to this site")
            daily = ts["daily_records"]
            if connection.execute(select(daily.c.id).where(daily.c.location_id == payload.location_id,
                    daily.c.observation_date > payload.observation_date)).first() is not None:
                raise ValueError("Backfilling earlier observations would invalidate existing previous-record links")
            previous = connection.execute(select(daily).where(daily.c.location_id == payload.location_id,
                daily.c.observation_date < payload.observation_date, daily.c.status == "completed"
            ).order_by(daily.c.observation_date.desc()).limit(1)).mappings().first()
            if payload.changes_file_id is not None:
                if previous is None or previous["model_version_id"] != payload.model_version_id:
                    raise ValueError("Changes require a previous completed observation with the same model version")
                old = require_file(connection, ts["files"], previous["result_file_id"], "result_json")
                current = require_file(connection, ts["files"], payload.result_file_id, "result_json")
                old_data = json.loads(file_path(old["relative_path"]).read_text(encoding="utf-8"))
                new_data = json.loads(file_path(current["relative_path"]).read_text(encoding="utf-8"))
                if not isinstance(old_data, dict) or not isinstance(new_data, dict) or any(
                        key not in old_data or old_data[key] != new_data.get(key) for key in ("schema_version", "units")):
                    raise ValueError("Compared result JSON must have equal schema_version and units")
                model = connection.execute(select(ts["model_versions"]).where(
                    ts["model_versions"].c.id == payload.model_version_id)).mappings().one()
                classes_file = require_file(connection, ts["files"], model["classes_file_id"], "model_classes")
                classes = json.loads(file_path(classes_file["relative_path"]).read_text(encoding="utf-8"))
                if any(data.get("classes") != classes or "classes" not in data for data in (old_data, new_data)):
                    raise ValueError("Both result JSON classes must equal the registered model_classes JSON")
                changes_file = require_file(connection, ts["files"], payload.changes_file_id, "changes_json")
                changes = json.loads(file_path(changes_file["relative_path"]).read_text(encoding="utf-8"))
                from comparison import compare_json
                expected = {"rule_version": "json-v001", "previous_result_file_id": str(previous["result_file_id"]),
                            "result_file_id": str(payload.result_file_id), "changes": compare_json(old_data, new_data)}
                if json.dumps(changes, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True, allow_nan=False):
                    raise ValueError("changes JSON does not match json-v001 comparison of the referenced results")
            row = payload.model_dump()
            row.update(site_id=site["id"], previous_record_id=previous["id"] if previous else None,
                       comparison_rule_version="json-v001" if payload.changes_file_id is not None else None)
            return dict(connection.execute(insert(daily).values(**row).returning(daily)).mappings().one())
    except IntegrityError:
        raise HTTPException(409, "A daily observation already exists or references conflict") from None
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422, str(error)) from None


@router.get("/sites/{site_code}/daily-records")
def list_daily(site_code: str, request: Request, location_id: UUID | None = None,
               from_date: date | None = None, to_date: date | None = None,
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    ts = tables(request)
    query = select(ts["daily_records"]).join(ts["sites"], ts["daily_records"].c.site_id == ts["sites"].c.id).where(ts["sites"].c.code == site_code)
    if location_id is not None:
        query = query.where(ts["daily_records"].c.location_id == location_id)
    if from_date is not None:
        query = query.where(ts["daily_records"].c.observation_date >= from_date)
    if to_date is not None:
        query = query.where(ts["daily_records"].c.observation_date <= to_date)
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query.order_by(ts["daily_records"].c.observation_date.desc(),
            ts["daily_records"].c.id).limit(limit).offset(offset)).mappings()]
