"""Preview or apply a reviewed task-surface file to one existing schedule."""
import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import MetaData, Table, select, update


def run(artifact_path, source_path, apply=False):
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    if apply and artifact.get("status") != "approved":
        raise ValueError("Classification is not approved; review it before --apply")
    source_bytes = source_path.read_bytes()
    source = json.loads(source_bytes.decode("utf-8"))
    if artifact["source_sha256"] != hashlib.sha256(source_bytes).hexdigest():
        raise ValueError("Source manifest checksum differs")
    if (artifact["site_code"], artifact["schedule_version"]) != (source["site_code"], source["version"]):
        raise ValueError("Artifact site/version differs from source")
    rows = artifact["tasks"]
    by_id = {row["source_task_id"]: row for row in rows}
    originals = {row["source_task_id"]: row for row in source["tasks"]}
    if len(by_id) != len(rows) or len(originals) != len(source["tasks"]) or set(by_id) != set(originals):
        raise ValueError("Classified tasks must match the exact original task set")
    for task_id, row in by_id.items():
        if row.get("surface_type") not in {"floor", "ceiling", "wall", None}:
            raise ValueError("surface_type must be floor/ceiling/wall or JSON null")
        if any(row.get(key) != value for key, value in originals[task_id].items()):
            raise ValueError("Original task fields changed in the classification file")
    from db import engine
    metadata = MetaData()
    with engine.begin() as conn:
        sites, schedules, tasks = [Table(name, metadata, autoload_with=conn, resolve_fks=False)
                                  for name in ("sites", "schedules", "schedule_tasks")]
        schedule = conn.execute(select(schedules).join(sites, schedules.c.site_id == sites.c.id).where(
            sites.c.code == artifact["site_code"], schedules.c.version == artifact["schedule_version"],
        ).with_for_update()).mappings().one()
        current = conn.execute(select(tasks).where(
            tasks.c.schedule_id == schedule["id"]).order_by(tasks.c.display_order).with_for_update()).mappings().all()
        if {row["source_task_id"] for row in current} != set(by_id) or len(current) != len(rows):
            raise ValueError("Database task set differs; no tags applied")
        ids = {row["source_task_id"]: row["id"] for row in current}
        changed = 0
        for row in current:
            expected = by_id[row["source_task_id"]]
            for key in ("task_name", "display_order", "week", "start", "finish"):
                actual = row[key]
                if hasattr(actual, "isoformat"):
                    actual = actual.isoformat()
                if actual != expected[key]:
                    raise ValueError("Database original task fields differ; no tags applied")
            for field, source_field in (("predecessor_id", "predecessor_source_id"),
                                        ("successor_id", "successor_source_id")):
                if row[field] != ids.get(expected.get(source_field)):
                    raise ValueError("Database task links differ; no tags applied")
            old = row.get("surface_type")
            tag = expected["surface_type"]
            if old is not None and old != tag:
                raise ValueError("An existing non-null tag differs; refusing to overwrite")
            if old != tag:
                changed += 1
                if apply:
                    if "surface_type" not in tasks.c:
                        raise ValueError("Apply migration 002 before writing tags")
                    conn.execute(update(tasks).where(tasks.c.id == row["id"]).values(surface_type=tag))
        return {"site_code": artifact["site_code"], "schedule_version": artifact["schedule_version"],
                "tasks": len(rows), "changed": changed, "applied": apply,
                "vision_imported": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Write tags; omit to preview only")
    args = parser.parse_args()
    print(json.dumps(run(args.artifact, args.source_manifest, args.apply), ensure_ascii=False))
