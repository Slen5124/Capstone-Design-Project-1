from uuid import uuid4

from sqlalchemy import Column, ForeignKey, String, Table, UniqueConstraint, Uuid, insert, select

from test_schedule_api import app_data
import storage
import weekly_reports


def test_weekly_report_keeps_required_metadata_file_link(app_data, monkeypatch):
    client, engine, tables, _ = app_data
    reports = Table(
        "weekly_reports", tables["sites"].metadata,
        Column("id", Uuid, primary_key=True, default=uuid4),
        Column("site_id", ForeignKey("sites.id"), nullable=False),
        Column("week", String, nullable=False),
        Column("schedule_id", Uuid),
        Column("period_start", String),
        Column("period_finish", String),
        Column("description", String),
        Column("report_file_id", ForeignKey("files.id"), nullable=False),
        Column("metadata_file_id", ForeignKey("files.id"), nullable=False),
        UniqueConstraint("site_id", "week"),
    )
    reports.create(engine)
    monkeypatch.setattr(weekly_reports, "engine", engine)
    client.app.include_router(weekly_reports.router)

    file_id = uuid4()
    relative = "sites/example/report/weekly_report/w7/original.pdf"
    original = storage.file_path(relative)
    original.parent.mkdir(parents=True)
    original.write_bytes(b"%PDF-1.4\noriginal")
    size, digest = storage.inspect_file(original, "weekly_report")
    with engine.begin() as conn:
        conn.execute(insert(tables["files"]).values(
            id=file_id, relative_path=relative, kind="weekly_report", size_bytes=size,
            sha256=digest, status="ready",
        ))

    url = "/sites/example/weekly-reports"
    created = client.post(url, json={"week": "w7", "report_file_id": str(file_id)})
    assert created.status_code == 201, created.text
    report = created.json()
    with engine.connect() as conn:
        meta = conn.execute(select(tables["files"]).join(
            reports, reports.c.metadata_file_id == tables["files"].c.id,
        )).mappings().one()
    assert report["metadata_file_id"] == str(meta["id"])
    assert meta["kind"] == "weekly_report_metadata"
    assert storage.file_path(meta["relative_path"]).is_file()
    fetched = client.get(f"{url}/w7")
    assert fetched.status_code == 200
    assert fetched.json()["metadata_relative_path"] == meta["relative_path"]
    assert client.post(url, json={"week": "w7", "report_file_id": str(file_id)}).status_code == 409
