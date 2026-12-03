import hashlib
import json
import logging
import os
import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import credentials, service_account
from sqlalchemy import insert, select, text, update

from db import engine
from storage import ROOT, file_path


router = APIRouter(prefix="/drive", tags=["Google Drive"])
SCOPE = "https://www.googleapis.com/auth/drive.readonly"


def credential_path(name):
    directory = os.getenv("CREDENTIALS_DIRECTORY")
    return Path(directory) / name if directory else None


def sources():
    path = credential_path("drive_sources")
    if path is None or not path.is_file():
        raise ValueError("Drive source allowlist is not configured")
    data = json.loads(path.read_text(encoding="utf-8"))
    return data


def session():
    path = credential_path("drive_credentials")
    if path is None or not path.is_file():
        raise ValueError("Server Google credentials are required; the chat connection is separate")
    info = json.loads(path.read_text(encoding="utf-8"))
    if info.get("token_uri", "https://oauth2.googleapis.com/token") not in {
            "https://oauth2.googleapis.com/token", "https://accounts.google.com/o/oauth2/token"}:
        raise ValueError("Unexpected Google token endpoint")
    if info.get("type") == "service_account":
        auth = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    elif info.get("type") == "authorized_user":
        auth = credentials.Credentials.from_authorized_user_info(info, scopes=[SCOPE])
    else:
        raise ValueError("Use Google service_account or authorized_user credentials")
    return AuthorizedSession(auth)


def metadata(client, source, folder_id):
    response = client.get(f"https://www.googleapis.com/drive/v3/files/{source['id']}", params={
        "fields": "id,name,size,md5Checksum,sha256Checksum,parents,modifiedTime,capabilities(canDownload)",
        "supportsAllDrives": "true",
    }, timeout=30)
    if response.status_code != 200:
        raise ValueError(f"Google Drive metadata request failed (HTTP {response.status_code})")
    data = response.json()
    # Direct file sharing may hide parents; the explicit file ID allowlist remains authoritative.
    if (data.get("id") != source["id"] or ("parents" in data and folder_id not in data["parents"])
            or not data.get("capabilities", {}).get("canDownload")
            or not data.get("name", "").lower().endswith(".zip")):
        raise ValueError("Source must match the allowed file ID, be a downloadable ZIP, and match its folder when visible")
    if int(data.get("size", 0)) != int(source["size_bytes"]):
        raise ValueError("Source size changed; refresh and review the allowlist before transfer")
    if not data.get("md5Checksum"):
        raise ValueError("Google Drive checksum is required")
    return data


@router.get("/status")
def status():
    try:
        config = sources()
        path = credential_path("drive_credentials")
        configured = path is not None and path.is_file()
        return {"state": "credentials_present_not_yet_verified" if configured else "needs_server_credentials",
                "source_count": len(config["sources"]), "automatic_download": False,
                "free_bytes": shutil.disk_usage(ROOT).free}
    except ValueError as error:
        raise HTTPException(503, str(error)) from None


@router.get("/sources")
def list_sources():
    try:
        return sources()["sources"]
    except ValueError as error:
        raise HTTPException(503, str(error)) from None


@router.get("/connection")
def check_connection():
    try:
        config = sources()
        with session() as client:
            rows = [metadata(client, source, config["folder_id"]) for source in config["sources"]]
        return {"state": "connected", "verified_sources": len(rows),
                "access_mode": "explicit_file_allowlist",
                "folder_metadata_visible": all("parents" in row for row in rows)}
    except Exception as error:
        if isinstance(error, ValueError):
            message = str(error)
        else:
            message = "Google Drive authentication or metadata request failed"
        raise HTTPException(503, message) from None


@router.get("/transfers")
def list_transfers(request: Request):
    config = sources()
    table = request.app.state.tables["files"]
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(select(table).where(
            table.c.relative_path.in_([source["relative_path"] for source in config["sources"]]),
        ).order_by(table.c.created_at)).mappings()]


def recover_interrupted(connection, table):
    try:
        config = sources()
    except ValueError:
        return
    paths = [source["relative_path"] for source in config["sources"]]
    rows = connection.execute(select(table).where(table.c.relative_path.in_(paths),
        table.c.status.in_(["pending", "failed"]))).mappings()
    for row in rows:
        target = file_path(row["relative_path"])
        (target.parent / f".drive-{row['id']}.part").unlink(missing_ok=True)
    connection.execute(update(table).where(table.c.relative_path.in_(paths), table.c.status == "pending")
                       .values(status="failed"))


def download(source, before, file_id, table):
    staging = None
    try:
        target = file_path(source["relative_path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValueError("Destination already exists; manual registration/recovery is required")
        md5 = hashlib.md5(usedforsecurity=False)
        sha = hashlib.sha256()
        count = 0
        with session() as client, client.get(
                f"https://www.googleapis.com/drive/v3/files/{source['id']}",
                params={"alt": "media", "supportsAllDrives": "true"}, stream=True, timeout=(30, 120)) as response:
            if response.status_code != 200:
                raise ValueError(f"Google Drive download failed (HTTP {response.status_code})")
            staging = target.parent / f".drive-{file_id}.part"
            with staging.open("xb") as stream:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    count += len(chunk)
                    if count > int(before["size"]) or shutil.disk_usage(ROOT).free < len(chunk) + 5 * 1024**3:
                        raise ValueError("Insufficient storage or unexpected download size")
                    stream.write(chunk)
                    md5.update(chunk)
                    sha.update(chunk)
            after = metadata(client, source, sources()["folder_id"])
        if (count != int(before["size"]) or md5.hexdigest() != before["md5Checksum"]
                or before["md5Checksum"] != after["md5Checksum"]):
            raise ValueError("Drive checksum mismatch or source changed during download")
        # ZIP is identified without extracting its members on Lightsail.
        import zipfile
        if not zipfile.is_zipfile(staging):
            raise ValueError("Downloaded content is not a ZIP")
        os.link(staging, target)
        with engine.begin() as connection:
            connection.execute(update(table).where(table.c.id == file_id).values(
                status="ready", size_bytes=count, sha256=sha.hexdigest(),
            ))
        logging.info("Drive transfer completed: %s", source["id"])
    except Exception as error:
        with engine.begin() as connection:
            connection.execute(update(table).where(table.c.id == file_id).values(status="failed"))
        logging.error("Drive transfer failed: %s (%s)", source["id"], type(error).__name__)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


@router.post("/transfers/{source_id}", status_code=202)
def start_transfer(source_id: str, request: Request, background_tasks: BackgroundTasks):
    try:
        config = sources()
        source = next((row for row in config["sources"] if row["id"] == source_id), None)
        if source is None:
            raise HTTPException(404, "Source is not in the five-file allowlist")
        with session() as client:
            info = metadata(client, source, config["folder_id"])
        table = request.app.state.tables["files"]
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('alo-drive-transfer', 0))"))
            existing = connection.execute(select(table).where(
                table.c.relative_path == source["relative_path"],
            ).with_for_update()).mappings().first()
            if existing and existing["status"] == "ready":
                return {"state": "already_ready", "file_id": existing["id"]}
            busy = connection.execute(select(table.c.id).where(
                table.c.relative_path.in_([row["relative_path"] for row in config["sources"]]),
                table.c.status == "pending",
            )).first()
            if busy:
                raise HTTPException(409, "Another Drive transfer is running; retry after it finishes")
            target = file_path(source["relative_path"])
            if target.exists():
                if not existing or existing["status"] != "failed" or existing["kind"] != "gt_archive":
                    raise HTTPException(409, "Destination already exists; do not overwrite")
                from storage import inspect_file
                size, digest = inspect_file(target, "gt_archive")
                with target.open("rb") as stream:
                    checksum = hashlib.file_digest(stream, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
                if size != int(info["size"]) or checksum != info["md5Checksum"]:
                    raise HTTPException(409, "Existing target differs from Drive; recovery refused")
                connection.execute(update(table).where(table.c.id == existing["id"]).values(
                    status="ready", size_bytes=size, sha256=digest))
                return {"state": "recovered", "file_id": existing["id"]}
            if shutil.disk_usage(ROOT).free < int(info["size"]) + 5 * 1024**3:
                raise HTTPException(413, "Insufficient space; 5 GiB must remain free")
            if existing:
                file_id = existing["id"]
                connection.execute(update(table).where(table.c.id == file_id).values(status="pending"))
            else:
                file_id = connection.execute(insert(table).values(relative_path=source["relative_path"],
                    kind="gt_archive", size_bytes=int(info["size"]), status="pending").returning(table.c.id)).scalar_one()
        background_tasks.add_task(download, source, info, file_id, table)
        return {"state": "pending", "file_id": file_id, "status_url": "/drive/transfers"}
    except ValueError as error:
        raise HTTPException(503, str(error)) from None
