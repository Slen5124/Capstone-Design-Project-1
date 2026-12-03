import hashlib
import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import (Column, Date, Integer, MetaData, String, Table, Uuid, create_engine,
                        event, insert, select, update)
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/runtime_api"))
os.environ.setdefault("DB_PASSWORD", "local-test-not-a-server-password")
import schedule_api
import storage
from test_schedule_ingestion import pages, sample


@pytest.fixture
def app_data(tmp_path, monkeypatch):
    metadata = MetaData()
    files = Table("files", metadata, Column("id", Uuid, primary_key=True, default=uuid4),
                  Column("relative_path", String, unique=True), Column("kind", String),
                  Column("size_bytes", Integer), Column("sha256", String), Column("status", String))
    sites = Table("sites", metadata, Column("id", Uuid, primary_key=True), Column("code", String),
                  Column("name", String), Column("timezone", String))
    schedules = Table("schedules", metadata, Column("id", Uuid, primary_key=True),
                      Column("site_id", Uuid), Column("version", String),
                      Column("document_date", Date), Column("description", String))
    sources = Table("schedule_sources", metadata, Column("id", Uuid, primary_key=True),
                    Column("schedule_id", Uuid), Column("file_id", Uuid),
                    Column("display_order", Integer), Column("description", String))
    tasks = Table("schedule_tasks", metadata, Column("id", Uuid, primary_key=True),
                  Column("schedule_id", Uuid), Column("schedule_source_id", Uuid),
                  Column("source_task_id", String), Column("display_order", Integer),
                  Column("week", String), Column("task_name", String), Column("surface_type", String), Column("start", Date),
                  Column("finish", Date), Column("predecessor_id", Uuid), Column("successor_id", Uuid))
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    metadata.create_all(engine)
    site_id, file_id = uuid4(), uuid4()
    relative = "sites/example/schedules/v001/originals/gantt.pdf"
    pdf = tmp_path / relative
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.4\ncontrolled PDF bytes\n")
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    with engine.begin() as conn:
        conn.execute(insert(sites).values(id=site_id, code="example", name="Example Project", timezone="UTC"))
        conn.execute(insert(files).values(id=file_id, relative_path=relative, kind="schedule_pdf",
                                          size_bytes=pdf.stat().st_size, sha256=digest, status="ready"))
    monkeypatch.setattr(schedule_api, "engine", engine)
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    # PDF parser has its own real-PDF test; only replace external document content here.
    monkeypatch.setattr(schedule_api, "read_pdf", lambda path: (pages(), digest))
    app = FastAPI()
    app.state.tables = metadata.tables
    app.include_router(schedule_api.router)
    data = sample()
    data["pdf_sha256"] = digest
    body = {"source_file_id": str(file_id), "draft": data, "document_date": "2025-02-01"}
    with TestClient(app) as client:
        yield client, engine, metadata.tables, body
    engine.dispose()


BASE = "/sites/example/schedules/v001/extractions"


def test_import_stores_uuid_links_and_repeated_input_is_idempotent(app_data):
    client, engine, tables, body = app_data
    first = client.post(BASE + "/import", json=body)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "created"
    again = client.post(BASE + "/import", json=body)
    assert again.status_code == 200, again.text
    assert again.json()["schedule_id"] == first.json()["schedule_id"]
    assert again.json()["status"] == "existing"
    with engine.connect() as conn:
        rows = conn.execute(select(tables["schedule_tasks"]).order_by(
            tables["schedule_tasks"].c.display_order)).mappings().all()
    assert len(rows) == 2
    assert rows[0]["successor_id"] == rows[1]["id"]
    assert rows[1]["predecessor_id"] == rows[0]["id"]
    assert str(rows[0]["schedule_id"]) == first.json()["schedule_id"]


def test_unknown_relationship_is_reported_and_blocks_import(app_data):
    client, engine, tables, body = app_data
    body["draft"]["tasks"][0]["predecessor_status"] = "unknown"
    checked = client.post(BASE + "/validate", json=body)
    assert checked.status_code == 200, checked.text
    assert checked.json()["report"]["status"] == "needs_review"
    blocked = client.post(BASE + "/import", json=body)
    assert blocked.status_code == 422
    with engine.connect() as conn:
        assert conn.execute(select(tables["schedules"])).first() is None
        assert conn.execute(select(tables["schedule_tasks"])).first() is None


def test_file_from_other_site_is_rejected(app_data):
    client, _, _, body = app_data
    assert client.post("/sites/other/schedules/v001/extractions/import", json=body).status_code == 404


def test_changed_manifest_does_not_overwrite_existing_schedule(app_data):
    client, engine, tables, body = app_data
    assert client.post(BASE + "/import", json=body).status_code == 200
    body["description"] = "Changed registration"
    conflict = client.post(BASE + "/import", json=body)
    assert conflict.status_code == 409
    with engine.connect() as conn:
        assert len(conn.execute(select(tables["schedule_tasks"])).all()) == 2


def test_database_failure_rolls_back_parent_and_all_tasks(app_data):
    client, engine, tables, body = app_data

    def fail_on_tasks(conn, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO schedule_tasks"):
            raise RuntimeError("controlled write failure")

    event.listen(engine, "before_cursor_execute", fail_on_tasks)
    try:
        with pytest.raises(RuntimeError, match="controlled write failure"):
            client.post(BASE + "/import", json=body)
    finally:
        event.remove(engine, "before_cursor_execute", fail_on_tasks)
    with engine.connect() as conn:
        assert conn.execute(select(tables["schedules"])).first() is None
        assert conn.execute(select(tables["schedule_sources"])).first() is None
        assert conn.execute(select(tables["schedule_tasks"])).first() is None


def test_second_pdf_appends_tasks_without_changing_existing_ids(app_data):
    client, engine, tables, body = app_data
    first = client.post(BASE + "/import", json=body).json()
    source_id = uuid4()
    with engine.begin() as conn:
        original = dict(conn.execute(select(tables["files"]).where(
            tables["files"].c.id == UUID(body["source_file_id"]))).mappings().one())
        original.update(id=source_id, relative_path="sites/example/schedules/v001/originals/supplement.pdf")
        source_path = storage.file_path(original["relative_path"])
        source_path.write_bytes(b"%PDF-1.4\ncontrolled PDF bytes\n")
        conn.execute(insert(tables["files"]).values(**original))
    body["source_file_id"] = str(source_id)
    second = client.post(BASE + "/import", json=body)
    assert second.status_code == 200, second.text
    assert second.json()["schedule_id"] == first["schedule_id"]
    with engine.connect() as conn:
        rows = conn.execute(select(tables["schedule_tasks"]).order_by(
            tables["schedule_tasks"].c.display_order)).mappings().all()
    assert [row["display_order"] for row in rows] == [1, 2, 3, 4]
    assert str(rows[0]["id"]) == first["tasks"][0]["id"]
    assert rows[2]["successor_id"] == rows[3]["id"]


def test_source_in_wrong_version_directory_is_rejected(app_data):
    client, _, _, body = app_data
    assert client.post("/sites/example/schedules/v002/extractions/import", json=body).status_code == 422


def test_prepare_creates_downloadable_page_packet(app_data):
    from pypdf import PdfWriter
    client, engine, tables, body = app_data
    pdf = storage.file_path("sites/example/schedules/v001/originals/gantt.pdf")
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    writer.write(pdf)
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    with engine.begin() as conn:
        conn.execute(update(tables["files"]).where(tables["files"].c.id == UUID(body["source_file_id"]))
                     .values(sha256=digest, size_bytes=pdf.stat().st_size))
    response = client.post(BASE + "/prepare", json={"source_file_id": body["source_file_id"]})
    assert response.status_code == 200, response.text
    packet = response.json()["packet"]
    assert packet["page_count"] == 1
    assert packet["output_schema"]["title"] == "ExtractionDraft"
    assert len(packet["pages"][0]["images"]) == 4
    with engine.connect() as conn:
        image_rows = conn.execute(select(tables["files"]).where(
            tables["files"].c.kind == "schedule_page")).mappings().all()
    assert len(image_rows) == 4
    assert all(row["status"] == "ready" and storage.file_path(row["relative_path"]).is_file()
               for row in image_rows)


def test_malformed_pdf_is_a_validation_response(app_data, monkeypatch):
    from schedule_ingestion import read_pdf
    client, _, _, body = app_data
    monkeypatch.setattr(schedule_api, "read_pdf", read_pdf)
    response = client.post(BASE + "/validate", json=body)
    assert response.status_code == 422


def test_existing_query_api_returns_new_tasks_and_date_filter(app_data, monkeypatch):
    import main
    client, engine, tables, body = app_data
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main.app.state, "tables", tables, raising=False)
    client.app.add_api_route("/sites/{site_code}/schedules/{version}/tasks", main.list_tasks, methods=["GET"])
    created = client.post(BASE + "/import", json=body)
    assert created.status_code == 200
    listed = client.get("/sites/example/schedules/v001/tasks?on_date=2025-02-19")
    assert listed.status_code == 200, listed.text
    assert [row["source_task_id"] for row in listed.json()] == ["45"]
    assert listed.json()[0]["predecessor_source_id"] == "38"
