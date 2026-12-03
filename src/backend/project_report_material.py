"""Canonical, deterministic material for the approved report renderer.

The adapter deliberately stays downstream of the current project API.  It does
not invent task progress from a surface aggregate, and it never turns a held
or FE-rejected daily record into effective report evidence.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import literal, select

from project_service import fail, monday

try:
    from project_daily_review import daily_review_projection
except ImportError:  # Standalone material fixtures may not ship the API helper.
    daily_review_projection = None


CONTRACT_VERSION = "alo-report-input/2"
TEMPLATE_VERSION = "brea-formatted-final-2026-11-12.19"
GENERATOR_VERSION = "alo-formatted-worker/20"
PROFILE_FIELDS = {
    "display_site_name", "report_site_name", "brand_name", "store_title",
    "site_address", "cover_caption", "primary_location_code",
    "camera_available_start", "camera_available_finish",
}


def day(value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))


def instant(value: Any) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _event_details(row: dict) -> dict:
    value = row.get("details")
    return value if isinstance(value, dict) else {}


def _review_state(review: Any) -> tuple[str | None, str | None]:
    if not isinstance(review, dict):
        return None, None
    details = _event_details(review)
    state = (details.get("review_state") or review.get("review_state") or
             details.get("status") or review.get("status"))
    reason = (details.get("reason") or details.get("body") or
              review.get("reason") or review.get("body"))
    return (str(state) if state is not None else None,
            str(reason) if reason is not None else None)


def _daily_review_state(service, connection, site_id, daily_id, *, as_of=None):
    """Call the root-owned daily review helper when it is available."""
    helper = getattr(service, "daily_review_state", None)
    if helper is not None:
        try:
            return helper(connection, site_id, daily_id, as_of=as_of)
        except TypeError:
            return helper(connection, site_id, daily_id)
    try:
        from project_daily_review import daily_review_state
    except ImportError:
        return None
    try:
        return daily_review_state(service, connection, site_id, daily_id, as_of=as_of)
    except TypeError:
        return daily_review_state(service, connection, site_id, daily_id)


def _daily_rejected(service, connection, site_id, daily_row, *, as_of=None) -> tuple[bool, str | None]:
    review = _daily_review_state(service, connection, site_id, daily_row["id"], as_of=as_of)
    state, reason = _review_state(review)
    selection_state = daily_row.get("selection_state")
    if state in {"rejected", "reject"}:
        return True, reason or "Daily evidence was rejected."
    if selection_state in {"held", "rejected"}:
        return True, reason or f"Daily selection is {selection_state}."
    return False, None


def _surface_projection_at_snapshot(quality, review, official):
    """Mirror the API projection shape while honoring the report snapshot."""
    quality = quality if isinstance(quality, dict) else {}
    measurements = []
    for original in quality.get("surface_measurements", []):
        if not isinstance(original, dict):
            continue
        item = dict(original)
        surface_quality = (quality.get("surfaces") or {}).get(item.get("surface"), {})
        item["raw_status"] = original.get("status")
        item["raw_held"] = original.get("held")
        item["raw_reasons"] = list(original.get("reasons") or [])
        item["held"] = bool(review or quality.get("eligible") is not True or
                             original.get("status") != "estimated" or surface_quality.get("held", True))
        reasons = [*item["raw_reasons"], *(surface_quality.get("reasons") or [])]
        if quality.get("eligible") is not True:
            reasons.extend(quality.get("global_reasons") or ["selection_thresholds_not_met"])
        if review:
            reasons.append("daily_evidence_rejected")
        item["reasons"] = list(dict.fromkeys(reasons))
        item["effective_installed_fraction"] = (item.get("installed_fraction")
            if not review and quality.get("eligible") is True and
               item.get("status") == "estimated" and not surface_quality.get("held", True) else None)
        measurements.append(item)
    return {
        "review_state": "rejected" if review else "auto_valid" if official else "not_reviewed",
        "review_revision": _event_details(review).get("review_revision", 0) if review else 0,
        "review_reason": review.get("body") if review else None,
        "raw_result_sha256": quality.get("raw_result_sha256"),
        "surface_measurements": measurements,
        "measurement_scope": quality.get("measurement_scope"),
        "mapping_role": quality.get("mapping_role", "surface_context"),
        "related_task_ids": quality.get("related_task_ids", []),
        "related_task_context": quality.get("related_task_context", []),
    }


def _surface_reference_rows(service, connection, ctx, daily_rows, start, finish,
                            *, report_snapshot, asset, issues):
    """Return taskless, immutable surface projections for the report.

    Surface-only vision records intentionally do not create task observations.
    They are still report context when their candidate projection is available,
    but they must never be converted into task progress or a synthetic W01.
    """
    try:
        candidates_table = service.table("vision_photo_candidates")
    except KeyError:
        # Older/standalone material fixtures predate the candidate table.
        return []

    daily_ids = [row["id"] for row in daily_rows
                 if start <= row.get("observation_date") <= finish]
    if not daily_ids:
        return []
    candidates = [dict(row) for row in connection.execute(select(candidates_table).where(
        candidates_table.c.site_id == ctx["site"]["id"],
        candidates_table.c.daily_record_id.in_(daily_ids),
    ).order_by(candidates_table.c.created_at, candidates_table.c.id)).mappings()]
    candidates = [row for row in candidates
                  if not row.get("created_at") or instant(row["created_at"]) <= report_snapshot]
    by_daily = defaultdict(list)
    for candidate in candidates:
        by_daily[candidate["daily_record_id"]].append(candidate)

    mappings = {}
    try:
        mapping_table = service.table("vision_location_mappings")
        mapping_ids = {row.get("mapping_id") for row in candidates if row.get("mapping_id")}
        if mapping_ids:
            mappings = {row["id"]: dict(row) for row in connection.execute(select(mapping_table).where(
                mapping_table.c.site_id == ctx["site"]["id"],
                mapping_table.c.id.in_(mapping_ids),
            )).mappings()}
    except KeyError:
        mappings = {}

    files = service.table("files")

    def asset_metadata(file_id):
        return connection.execute(select(files).where(
            files.c.id == UUID(str(file_id)), files.c.site_id == ctx["site"]["id"],
            files.c.status == "ready",
        )).mappings().first()

    location_codes = {}
    try:
        locations = service.table("locations")
        location_ids = {row.get("location_id") for row in daily_rows if row.get("location_id")}
        if location_ids:
            location_codes = {row["id"]: row["code"] for row in connection.execute(select(
                locations.c.id, locations.c.code).where(
                    locations.c.site_id == ctx["site"]["id"], locations.c.id.in_(location_ids)
                )).mappings()}
    except KeyError:
        pass

    def verified_projection(candidate):
        """Read a candidate's projection only after the file row/hash guard."""
        file_id = candidate.get("result_file_id")
        if not file_id:
            return {}, None, None
        row = connection.execute(select(files).where(
            files.c.id == file_id, files.c.site_id == ctx["site"]["id"],
            files.c.status == "ready", files.c.kind == "vision_result_json",
            files.c.visibility.in_(["site", "internal"]),
        )).mappings().first()
        if row is None or not str(row["relative_path"]).startswith("sites/" + ctx["site"]["code"] + "/"):
            return {}, None, None
        try:
            path = service.verify_bytes(row)
            value = json.loads(path.read_text(encoding="utf-8"))
        except (HTTPException, OSError, ValueError, TypeError):
            issues.append({"daily_record_id": str(candidate["daily_record_id"]),
                           "reason": "surface_projection_unavailable"})
            return {}, None, None
        if not isinstance(value, dict) or candidate.get("manifest_sha256") != row["sha256"]:
            return {}, None, None
        if value.get("schema_version") == "vision-surface-projection/1":
            bound = (value.get("candidate_id") == str(candidate["id"]) and
                     value.get("source_sha256") == candidate.get("source_sha256"))
        elif value.get("schema_version") == "aloha-vision-service/1.0":
            source = value.get("source")
            bound = (isinstance(source, dict) and bool(source.get("reference_id")) and
                     source.get("sha256") == candidate.get("source_sha256"))
        else:
            bound = False
        if not bound:
            return {}, None, None
        return value, str(row["sha256"]), str(row["id"])

    references = []
    for daily in sorted(daily_rows, key=lambda row: (row.get("observation_date"), str(row["id"]))):
        if (not start <= daily.get("observation_date") <= finish or
                daily.get("schedule_id") not in (None, ctx["schedule"]["id"])):
            continue
        review_snapshot = _daily_review_state(service, connection, ctx["site"]["id"],
                                              daily["id"], as_of=report_snapshot)
        review_state, review_reason = _review_state(review_snapshot)
        rejected = review_state in {"rejected", "reject"} or daily.get("selection_state") == "rejected"
        reason = review_reason or ("Daily selection is held." if daily.get("selection_state") == "held" else None)
        # A site-level rejection removes the entire daily surface reference,
        # while preserving the immutable source files in storage.
        if rejected:
            continue
        rows = [row for row in by_daily.get(daily["id"], [])
                if row.get("status") in {"succeeded", "late"} and row.get("result_file_id")]
        if not rows:
            continue
        selected_id = daily.get("selected_candidate_id")
        candidate = next((row for row in rows if row["id"] == selected_id), None)
        if candidate is None and (selected_id or daily.get("selection_state") == "finalized"):
            continue
        if candidate is None:
            eligible = [row for row in rows if isinstance(row.get("quality_summary"), dict)
                        and row["quality_summary"].get("eligible") is True]
            candidate = max(eligible or rows, key=lambda row: (
                instant(row.get("captured_at") or daily.get("captured_at") or report_snapshot),
                str(row["id"])))
        photo_id = candidate.get("photo_file_id")
        if (daily.get("selection_state") == "finalized" and daily.get("selected_candidate_id") == candidate["id"]
                and (daily.get("photo_file_id") != photo_id or daily.get("result_file_id") != candidate.get("result_file_id"))):
            continue
        captured = candidate.get("captured_at")
        photo_row = connection.execute(select(files).where(
            files.c.id == photo_id, files.c.site_id == ctx["site"]["id"],
            files.c.status == "ready", files.c.kind == "photo",
            files.c.visibility.in_(["site", "internal"]),
        )).mappings().first() if photo_id else None
        try:
            if (not photo_row or not str(photo_row["relative_path"]).startswith("sites/" + ctx["site"]["code"] + "/")
                    or not captured or instant(captured).astimezone(ZoneInfo(ctx["site"]["timezone"])).date() != daily["observation_date"]
                    or photo_row["sha256"] != candidate.get("source_sha256")):
                continue
            service.verify_bytes(photo_row)
        except (HTTPException, OSError, ValueError, TypeError):
            continue
        projection, projection_sha, projection_file_id = verified_projection(candidate)
        if not projection_file_id:
            continue
        quality = candidate.get("quality_summary") or {}
        if not isinstance(quality, dict):
            quality = {}
        projection_quality = projection.get("quality_summary")
        if isinstance(projection_quality, dict):
            quality = {**projection_quality, **quality}
        measurements = quality.get("surface_measurements") or projection.get("surface_measurements") or []
        if not isinstance(measurements, list) or not measurements:
            continue
        photo_asset = asset(photo_id, optional=True)
        if not photo_asset:
            continue
        candidate_for_projection = {**candidate, "quality_summary": quality}
        official = bool(daily.get("selected_candidate_id") == candidate.get("id") and
                        daily.get("selection_state") == "finalized")
        snapshot_review = _daily_review_state(service, connection, ctx["site"]["id"],
                                              daily["id"], as_of=report_snapshot)
        current_review = _daily_review_state(service, connection, ctx["site"]["id"], daily["id"])
        if daily_review_projection is not None and (bool(snapshot_review) == bool(current_review)):
            projected = daily_review_projection(service, connection, ctx["site"]["id"],
                                                daily["id"], candidate_for_projection, official)
        else:
            # The shared API helper has no as_of parameter; use the same shape
            # locally when a later review exists outside this report snapshot.
            projected = _surface_projection_at_snapshot(quality, snapshot_review, official)
        if daily.get("selection_state") == "held":
            # A quality-eligible recommendation can still be held by mapping
            # or policy review; never expose its raw fraction as effective.
            for item in projected.get("surface_measurements", []):
                if not isinstance(item, dict):
                    continue
                item["held"] = True
                item["effective_installed_fraction"] = None
                item["reasons"] = list(dict.fromkeys(
                    [*(item.get("reasons") or []), "daily_selection_held"]))
        surface_values = {}
        held_surfaces = []
        warnings = []
        for item in projected.get("surface_measurements", []):
            if not isinstance(item, dict) or not item.get("surface"):
                continue
            name = str(item["surface"])
            raw_value = item.get("installed_fraction")
            effective = item.get("effective_installed_fraction")
            held = bool(item.get("held")) or effective is None
            reasons = list(dict.fromkeys(item.get("reasons") or []))
            if held:
                held_surfaces.append(name)
            warnings.extend(reasons)
            surface_values[name] = {
                "value": raw_value,
                "installed_fraction": raw_value,
                "installed_percent": (float(raw_value) * 100 if isinstance(raw_value, (int, float))
                                       and not isinstance(raw_value, bool) else None),
                "effective_installed_fraction": None if held else effective,
                "status": item.get("raw_status") or item.get("status"),
                "held": held,
                "warnings": reasons,
            }
        # Surface imports register masks/overlays as same-site vision_artifact
        # files and bind their SHA/size into quality_summary. Carry those
        # immutable references into the worker manifest instead of exposing
        # unverified runtime URLs.
        artifact_rows = quality.get("artifact_files") or projection.get("artifact_files") or []
        if not isinstance(artifact_rows, list):
            artifact_rows = []
        artifact_refs = []
        artifact_by_id = {}
        for artifact in artifact_rows:
            if not isinstance(artifact, dict) or not artifact.get("file_id"):
                continue
            safe = asset(artifact.get("file_id"), optional=True,
                         issue_reason="surface_artifact_unavailable")
            if not safe:
                continue
            registered_row = asset_metadata(safe)
            if registered_row is None:
                continue
            registered = {"id": safe, "sha256": registered_row["sha256"],
                          "size_bytes": registered_row["size_bytes"],
                          "kind": registered_row["kind"]}
            if ((artifact.get("sha256") and artifact["sha256"] != registered["sha256"]) or
                    (artifact.get("size_bytes") is not None and artifact["size_bytes"] != registered["size_bytes"])):
                issues.append({"file_id": safe, "reason": "surface_artifact_metadata_mismatch"})
                continue
            reference = {
                "artifact_key": artifact.get("artifact_key"), "file_id": safe,
                "filename": artifact.get("filename"), "sha256": registered["sha256"],
                "size_bytes": registered["size_bytes"], "kind": registered["kind"],
            }
            artifact_refs.append(reference)
            artifact_by_id[safe] = reference
        for name, values in surface_values.items():
            raw_measurement = next((item for item in projected.get("surface_measurements", [])
                                    if isinstance(item, dict) and str(item.get("surface")) == name), {})
            for field in ("overlay_file_id", "surface_mask_file_id"):
                safe = asset(raw_measurement.get(field), optional=True,
                             issue_reason="surface_artifact_unavailable")
                if safe:
                    values[field] = safe
                    if safe not in artifact_by_id:
                        registered_row = asset_metadata(safe)
                        if registered_row is None:
                            continue
                        registered = {"id": safe, "sha256": registered_row["sha256"],
                                      "size_bytes": registered_row["size_bytes"],
                                      "kind": registered_row["kind"]}
                        reference = {"artifact_key": None, "file_id": safe,
                                     "filename": Path(registered["id"]).name,
                                     "sha256": registered["sha256"],
                                     "size_bytes": registered["size_bytes"],
                                     "kind": registered["kind"]}
                        artifact_refs.append(reference)
                        artifact_by_id[safe] = reference
        mapping = mappings.get(candidate.get("mapping_id"), {})
        mapping_context = {
            "mapping_id": str(candidate["mapping_id"]) if candidate.get("mapping_id") else None,
            "mapping_version": candidate.get("mapping_version") or mapping.get("mapping_version"),
            "view_key": candidate.get("view_key") or mapping.get("view_key"),
            "quality_policy_version": candidate.get("quality_policy_version") or mapping.get("quality_policy_version"),
            "mapping_config_digest": quality.get("mapping_config_digest"),
            "target_map": mapping.get("target_map") or [],
            "related_task_ids": projected.get("related_task_ids") or quality.get("related_task_ids") or [],
            "related_task_context": projected.get("related_task_context") or quality.get("related_task_context") or [],
        }
        # Agent delivery may fetch only an officially selected result JSON.
        # Held/recommendation values remain in this frozen, verified payload but
        # must not add an inaccessible result asset to the worker manifest.
        projection_asset = asset(candidate.get("result_file_id"), optional=True) if official else None
        if official and candidate.get("result_file_id") and projection_asset is None:
            issues.append({"daily_record_id": str(daily["id"]), "reason": "surface_projection_unavailable"})
            continue
        references.append({
            "daily_record_id": str(daily["id"]),
            "date": daily["observation_date"].isoformat(),
            "captured_at": (instant(candidate.get("captured_at") or daily.get("captured_at")).isoformat()
                            if candidate.get("captured_at") or daily.get("captured_at") else None),
            "location_id": str(daily["location_id"]) if daily.get("location_id") else None,
            "location_code": location_codes.get(daily.get("location_id")),
            "candidate_id": str(candidate["id"]),
            "photo_file_id": photo_asset,
            "source_sha256": candidate.get("source_sha256"),
            "projection_sha256": projection_sha or candidate.get("manifest_sha256"),
            "raw_result_sha256": projected.get("raw_result_sha256") or quality.get("raw_result_sha256"),
            "inference_id": projection.get("inference_id") or quality.get("inference_id"),
            "generated_utc": projection.get("generated_utc") or quality.get("generated_utc"),
            "model": projection.get("model") or quality.get("model") or {},
            "source_type": projection.get("source_type") or quality.get("source_type"),
            "selection_state": daily.get("selection_state"),
            "hold_reason": reason if daily.get("selection_state") == "held" else None,
            "projection_file_id": projection_asset,
            "measurement_scope": projected.get("measurement_scope") or quality.get("measurement_scope"),
            "mapping_role": projected.get("mapping_role") or quality.get("mapping_role") or "surface_context",
            "mapping_context": mapping_context,
            "surfaces": surface_values,
            "surface_measurements": projected.get("surface_measurements", measurements),
            "artifact_files": artifact_refs,
            "held_surfaces": sorted(set(held_surfaces)),
            "warnings": list(dict.fromkeys(warnings + ([reason] if reason else []))),
            "review_state": projected.get("review_state", "not_reviewed"),
            "is_task_progress": False,
        })
    return references


def latest_observations(service, connection, ctx, start: date, finish: date, *, as_of=None):
    observations, daily = service.table("task_observations"), service.table("daily_records")
    query = (select(observations, daily.c.observation_date, daily.c.photo_file_id,
                    daily.c.captured_at, daily.c.location_id, daily.c.selection_state,
                    daily.c.result_file_id)
             .join(daily, daily.c.id == observations.c.daily_record_id)
             .where(
                 observations.c.site_id == ctx["site"]["id"],
                 observations.c.schedule_id == ctx["schedule"]["id"],
                 daily.c.site_id == ctx["site"]["id"],
                 daily.c.observation_date >= start,
                 daily.c.observation_date <= finish,
                 observations.c.created_at <= service.clock(),
             )
             .order_by(daily.c.observation_date, observations.c.revision,
                       observations.c.created_at, observations.c.id))
    if as_of is not None:
        query = query.where(observations.c.created_at < as_of)
    rows = connection.execute(query).mappings()
    current = {}
    for raw in rows:
        row = dict(raw)
        key = (row["task_id"], row["daily_record_id"], row["target_key"], row["view_key"])
        current[key] = row
    return sorted(current.values(), key=lambda row: (
        str(row["task_id"]), row["observation_date"], str(row["daily_record_id"]),
        row["target_key"], row["view_key"],
    ))


def delivery_state(service, connection, ctx, start: date, observations, requires_vision: bool):
    events = service.table("task_events")
    rows = connection.execute(select(events).where(
        events.c.site_id == ctx["site"]["id"],
        events.c.schedule_id == ctx["schedule"]["id"],
        events.c.event_type == "workflow_state",
        events.c.occurred_at <= service.clock(),
    )).mappings()
    matches = [dict(row) for row in rows if _event_details(dict(row)).get("kind") == "vision_week_delivery"
               and _event_details(dict(row)).get("week_start") == start.isoformat()]
    received = max(matches, key=lambda row: _event_details(row).get("revision", 0), default=None)
    ids = sorted(str(row["id"]) for row in observations)
    if received:
        details = _event_details(received)
        complete = ids == sorted(details.get("observation_ids", []))
        return {"status": "completed" if complete else "awaiting_updated_delivery",
                "complete": complete, "delivery_id": str(received["id"]),
                "revision": details.get("revision")}
    return {"status": "waiting" if requires_vision else "not_required",
            "complete": not requires_vision, "delivery_id": None, "revision": None}


def build_material(service, connection, ctx, start: date, *, schedule_basis='period_end'):
    """Build the frozen renderer payload without adding an envelope digest."""
    if start.weekday() != 0:
        fail(422, "주간 시작일은 월요일이어야 합니다.")
    if schedule_basis not in {'period_end', 'latest_approved'}:
        fail(422, "지원하지 않는 일정 기준입니다.")
    # The reporting period remains Mon-Sun; daily photo slots are Mon-Fri.
    finish = start + timedelta(days=6)
    tz = ZoneInfo(ctx["site"]["timezone"])
    report_snapshot = instant(service.clock())
    week_boundary = datetime.combine(start + timedelta(days=7), time.min, tz).astimezone(timezone.utc)
    schedule_cutoff = min(instant(service.clock()) + timedelta(microseconds=1), week_boundary)

    task_table = service.table("schedule_tasks")
    task_rows = [dict(row) for row in connection.execute(
        select(task_table).where(task_table.c.schedule_id == ctx["schedule"]["id"])
        .order_by(task_table.c.display_order, task_table.c.id)
    ).mappings()]
    event_table = service.table("task_events")
    event_rows = [dict(row) for row in connection.execute(select(event_table).where(
        event_table.c.site_id == ctx["site"]["id"],
        event_table.c.schedule_id == ctx["schedule"]["id"],
        event_table.c.occurred_at <= service.clock(),
    ).order_by(event_table.c.occurred_at, event_table.c.id)).mappings()]
    event_rows.sort(key=lambda row: (instant(row["occurred_at"]), _event_details(row).get("sequence", 0), str(row["id"])))
    by_task = defaultdict(list)
    for event in event_rows:
        by_task[event["task_id"]].append(event)

    change_table = service.table("change_requests")
    change_rows = [dict(row) for row in connection.execute(select(change_table).where(
        change_table.c.site_id == ctx["site"]["id"],
        change_table.c.schedule_id == ctx["schedule"]["id"],
        change_table.c.created_at <= report_snapshot,
    ).order_by(change_table.c.created_at, change_table.c.id)).mappings()]
    approved_schedule_updates = {}
    if schedule_basis == 'latest_approved':
        schedule_task_ids = {row['id'] for row in task_rows}
        for request in change_rows:
            if (request.get('task_id') not in schedule_task_ids or request.get('request_type') not in {'extension', 'schedule'}
                    or request.get('status') not in {None, 'applied'}):
                continue
            history = [event for event in by_task[request['task_id']] if event.get('request_id') == request['id']
                       and instant(event['occurred_at']) <= report_snapshot]
            decisions = [event for event in history if event['event_type'] in {'request_accept', 'request_reject'}]
            decision = decisions[-1] if decisions else None
            if not decision or decision['event_type'] != 'request_accept':
                continue
            applies = [event for event in history if event['event_type'] == 'schedule_apply'
                       and instant(request['created_at']) <= instant(decision['occurred_at']) <= instant(event['occurred_at'])
                       and instant(event['occurred_at']) <= report_snapshot]
            if not applies:
                continue
            applied = applies[-1]
            details = _event_details(applied)
            try:
                valid_dates = all(details.get('after_' + part) and
                    (not request.get('proposed_' + part) or day(details['after_' + part]) == day(request['proposed_' + part]))
                    for part in ('start', 'finish'))
                valid_dates = valid_dates and day(details['after_start']) <= day(details['after_finish'])
            except (HTTPException, TypeError, ValueError):
                valid_dates = False
            if valid_dates:
                approved_schedule_updates[request['id']] = applied
    approved_apply_ids = {event['id'] for event in approved_schedule_updates.values()}
    current_approvals = {request_id: event for request_id, event in approved_schedule_updates.items()
                         if instant(event['occurred_at']) >= schedule_cutoff}

    manifest: dict[str, dict] = {}
    issues: list[dict] = []

    def asset(file_id, *, optional=False, issue_reason="photo_unavailable"):
        if not file_id:
            return None

        key = str(file_id)
        if key in manifest:
            return key
        try:
            files = service.table("files")
            row = connection.execute(select(files).where(
                files.c.id == UUID(key), files.c.site_id == ctx["site"]["id"],
                files.c.status == "ready", files.c.kind.in_(["photo", "vision_result_json", "vision_artifact"]),
                files.c.visibility.in_(["site", "internal"]),
            )).mappings().first()
            if not row or not row["relative_path"].startswith("sites/" + ctx["site"]["code"] + "/"):
                fail(409, "보고서 증빙 파일의 소유 범위를 확인하세요.")
            service.verify_bytes(row)
            manifest[key] = {"id": key, "sha256": row["sha256"],
                             "size_bytes": row["size_bytes"], "kind": row["kind"]}
            return key
        except (HTTPException, OSError, ValueError):
            if not optional:
                raise
            issue = {"file_id": key, "reason": issue_reason}
            if issue not in issues:
                issues.append(issue)
            return None

    profile = {}
    files = service.table("files")
    profile_row = connection.execute(select(files).where(
        files.c.site_id == ctx["site"]["id"],
        files.c.relative_path.like(f"sites/{ctx['site']['code']}/report-assets/profile-%.json"),
        files.c.kind == "weekly_report_metadata", files.c.status == "ready",
    ).order_by(files.c.created_at.desc(), files.c.id.desc())).mappings().first()
    if profile_row:
        raw_profile = json.loads(service.verify_bytes(profile_row).read_text(encoding="utf-8"))
        if not isinstance(raw_profile, dict):
            fail(409, "보고서 프로필 형식을 확인하세요.")
        profile = {key: value for key, value in raw_profile.items()
                   if key in PROFILE_FIELDS and isinstance(value, str)}
        profile["report_profile_file_id"] = str(profile_row["id"])
        profile["report_profile_sha256"] = profile_row["sha256"]
        if raw_profile.get("cover_photo_file_id"):
            profile["cover_photo_file_id"] = asset(raw_profile["cover_photo_file_id"])

    def plan(row, cutoff=schedule_cutoff):
        a, b = row.get("start"), row.get("finish")
        for event in by_task[row["id"]]:
            if event["event_type"] != "schedule_apply":
                continue
            if (schedule_basis == 'latest_approved' and event['id'] not in approved_apply_ids) or (
                    schedule_basis == 'period_end' and instant(event["occurred_at"]) >= cutoff):
                continue
            details = _event_details(event)
            if details.get("after_start") and details.get("after_finish"):
                a, b = day(details["after_start"]), day(details["after_finish"])
        return a, b

    def complete_before(row, boundary):
        return any(event["event_type"] == "completion_confirm" and
                   instant(event["occurred_at"]) < boundary for event in by_task[row["id"]])

    def planned(row, target_start, target_finish):
        a, b = plan(row)
        if not a or not b or a > target_finish:
            return None
        cutoff = datetime.combine(target_start, time.min, tz).astimezone(timezone.utc)
        if complete_before(row, min(cutoff, schedule_cutoff)):
            return None
        if b < target_start:
            active = any(target_start <= instant(e["occurred_at"]).astimezone(tz).date() <= target_finish
                         for e in by_task[row["id"]])
            if not active:
                return None
        return {
            "task_id": str(row["id"]), "source_task_id": row.get("source_task_id"),
            "task_name": row["task_name"], "planned_start": a.isoformat(),
            "planned_finish": b.isoformat(),
            "original_start": row.get("start").isoformat() if row.get("start") else None,
            "original_finish": row.get("finish").isoformat() if row.get("finish") else None,
            "continued_from_previous_week": a < target_start,
            "carried_over": b < target_start,
            "delayed": b < target_finish and not complete_before(row, schedule_cutoff),
            "processing_route": row.get("processing_route"),
            "surface_type": row.get("surface_type"),
            "mapping_role": "surface_context" if row.get("surface_type") else "unmatched",
        }

    all_observations = latest_observations(service, connection, ctx, start, finish, as_of=schedule_cutoff)
    prior_observations = latest_observations(service, connection, ctx, start - timedelta(days=7), finish - timedelta(days=7), as_of=schedule_cutoff)
    daily_table = service.table("daily_records")
    daily_rows = [dict(row) for row in connection.execute(select(daily_table).where(
        daily_table.c.site_id == ctx["site"]["id"])).mappings()]
    daily_by_id = {row["id"]: row for row in daily_rows}
    metadata_by_obs = {
        str(event["observation_id"]): _event_details(event)
        for event in event_rows if event.get("observation_id")
        and _event_details(event).get("kind") == "vision_region"
    }
    links = service.table("schedule_task_locations")
    allowed_locations = {(row.task_id, row.location_id) for row in connection.execute(
        select(links.c.task_id, links.c.location_id).where(
            links.c.site_id == ctx["site"]["id"], links.c.schedule_id == ctx["schedule"]["id"])
    )}

    effective_daily_ids = set()

    def analysis(row, observations):
        groups = defaultdict(dict)
        used_ids, unobserved = [], []
        rejected_ids = {event["observation_id"] for event in by_task[row["id"]]
                        if event["event_type"] == "review_reject" and event.get("observation_id")}
        accepted_ids = {event["observation_id"] for event in by_task[row["id"]]
                        if event["event_type"] == "review_accept" and event.get("observation_id")}
        for obs in observations:
            if obs["task_id"] != row["id"]:
                continue
            if (row["id"], obs["location_id"]) not in allowed_locations:
                issues.append({"observation_id": str(obs["id"]), "reason": "unlinked_camera"})
                continue
            if obs.get("captured_at") and instant(obs["captured_at"]).astimezone(tz).date() != obs["observation_date"]:
                issues.append({"observation_id": str(obs["id"]), "reason": "capture_date_mismatch"})
                continue
            daily = daily_by_id.get(obs["daily_record_id"], {})
            rejected_daily, rejection_reason = _daily_rejected(service, connection, ctx["site"]["id"], daily, as_of=report_snapshot) if daily else (False, None)
            if rejected_daily or obs["status"] != "observed" or obs.get("installed_ratio") is None or obs["id"] in rejected_ids:
                unobserved.append({"observation_id": str(obs["id"]), "date": obs["observation_date"].isoformat(),
                                   "status": "rejected" if rejected_daily or obs["id"] in rejected_ids else obs["status"],
                                   "hold_reason": rejection_reason or obs.get("hold_reason"),
                                   "target_key": obs["target_key"], "view_key": obs["view_key"]})
                continue
            metadata = metadata_by_obs.get(str(obs["id"]), {})
            region = metadata.get("surface_type") or row.get("surface_type")
            if region not in {"wall", "floor", "ceiling"}:
                issues.append({"observation_id": str(obs["id"]), "reason": "missing_surface_type"})
                continue
            photo = asset(daily.get("photo_file_id"), optional=True)
            if not photo:
                issues.append({"observation_id": str(obs["id"]), "reason": "photo_unavailable"})
                continue
            key = (region, str(obs["location_id"]), obs["view_key"])
            stamp = obs["observation_date"].isoformat()
            data = groups[key].setdefault(stamp, {
                "date": stamp, "photo_file_id": photo, "captured_at": instant(obs["captured_at"]).isoformat() if obs.get("captured_at") else None,
                "values": {}, "labels": {}, "boxes": {}, "observation_ids": [], "overlay_file_ids": [],
                "scope": "surface_aggregate",
            })
            target = obs["target_key"]
            data["values"][target] = round(float(obs["installed_ratio"]) * 100, 8)
            data["labels"][target] = target + " / " + obs["view_key"]
            data["observation_ids"].append(str(obs["id"]))
            if metadata.get("roi_box"):
                data["boxes"][target] = metadata["roi_box"]
            overlay = asset(obs.get("overlay_file_id"), optional=True)
            if overlay and overlay not in data["overlay_file_ids"]:
                data["overlay_file_ids"].append(overlay)
                data["overlay_file_id"] = overlay
            used_ids.append(str(obs["id"]))
            effective_daily_ids.add(str(obs["daily_record_id"]))
        analyses = [{"region": key[0], "location_id": key[1], "view_key": key[2], "scope": "surface_aggregate",
                     "observations": [rows[stamp] for stamp in sorted(rows)]} for key, rows in sorted(groups.items())]
        return analyses, used_ids, unobserved, bool(used_ids) and all(UUID(item) in accepted_ids for item in used_ids)

    def submission(row, target_start, target_finish):
        candidates = []
        for event in by_task[row["id"]]:
            if event["event_type"] not in {"submission", "resubmission"}:
                continue
            details = _event_details(event)
            try:
                captured = instant(details["captured_at"]).astimezone(tz).date()
            except (KeyError, TypeError, ValueError):
                continue
            explicit = details.get("reporting_week_start")
            if (explicit and explicit != target_start.isoformat()) or (not explicit and not target_start <= captured <= target_finish):
                continue
            candidates.append(event)
        latest = candidates[-1] if candidates else None
        if not latest:
            return [], None, False
        reviews = [event for event in by_task[row["id"]] if event.get("target_event_id") == latest["id"]
                   and event["event_type"] in {"review_accept", "review_reject", "completion_confirm"}]
        if reviews and reviews[-1]["event_type"] == "review_reject":
            return [], latest, False
        event_details = _event_details(latest)
        attachments = event_details.get("photo_file_ids", [])
        if not attachments:
            try:
                event_files = service.table("task_event_files")
                attachments = connection.execute(select(event_files.c.file_id).where(
                    event_files.c.site_id == ctx["site"]["id"],
                    event_files.c.event_id == latest["id"],
                ).order_by(event_files.c.sort_order, event_files.c.file_id)).scalars().all()
            except KeyError:
                attachments = []
        if not attachments:
            attachments = [event_details.get("photo_file_id")] if event_details.get("photo_file_id") else []
        photos = []
        for file_id in attachments:
            value = event_details.get("photo_progress", {}).get(str(file_id), event_details.get("progress_percent"))
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                continue
            safe = asset(file_id, optional=True)
            if safe:
                captured = instant(event_details["captured_at"]).astimezone(tz)
                photos.append({"file_id": safe, "date": captured.date().isoformat(), "captured_at": event_details["captured_at"],
                               "source": "manager", "progress_percent": value, "description": latest.get("body") or "",
                               "report_eligible": True, "supplemental": captured.date() > target_finish,
                               "submission_id": str(latest["id"])})
        return photos, latest, bool(reviews and reviews[-1]["event_type"] != "review_reject")

    def submission_history(row, target_start, target_finish):
        submissions = []
        review_cutoff = target_finish + timedelta(days=2)
        for event in by_task[row["id"]]:
            if event["event_type"] not in {"submission", "resubmission"}:
                continue
            details = _event_details(event)
            try:
                captured = instant(details["captured_at"]).astimezone(tz).date()
            except (KeyError, TypeError, ValueError):
                continue
            explicit = details.get("reporting_week_start")
            if ((explicit == target_start.isoformat() and target_start <= captured <= target_start + timedelta(days=6)) or
                    (not explicit and target_start <= captured <= target_finish)):
                submissions.append(event)
        late_submissions = [event for event in submissions
                            if instant(event["occurred_at"]).astimezone(tz).date() > review_cutoff]
        late_ids = {event["id"] for event in late_submissions}
        if late_submissions:
            submissions = [event for event in submissions if event["id"] not in late_ids] + [late_submissions[-1]]
        submitted_ids = {event["id"] for event in submissions}
        relevant = []
        for event in by_task[row["id"]]:
            if event["id"] in submitted_ids:
                relevant.append(event)
            elif (event.get("target_event_id") in submitted_ids and
                  event["event_type"] in {"review_accept", "review_reject", "completion_confirm"} and
                  instant(event["occurred_at"]).astimezone(tz).date() <= review_cutoff):
                relevant.append(event)
        history = []
        for event in relevant:
            recorded = instant(event["occurred_at"]).astimezone(tz)
            item = {"type": event["event_type"], "date": recorded.date().isoformat(),
                    "recorded_at": recorded.isoformat(), "body": event.get("body") or "",
                    "event_id": str(event["id"])}
            if event["id"] in submitted_ids:
                captured_date = instant(_event_details(event)["captured_at"]).astimezone(tz).date().isoformat()
                item["captured_date"] = captured_date
                if event["id"] in late_ids:
                    item["date"] = captured_date
                    item["recorded_at"] = captured_date
            history.append(item)
        if history and history[0]["type"] == "resubmission":
            history[0] = {**history[0], "type": "submission"}
        return history

    def audit_event(event):
        recorded = instant(event['occurred_at']).astimezone(tz)
        return {'type': event['event_type'], 'event_id': str(event['id']),
                'recorded_at': recorded.isoformat(), 'date': recorded.date().isoformat(),
                'body': event.get('body') or '',
                'target_event_id': str(event['target_event_id']) if event.get('target_event_id') else None,
                'sequence': _event_details(event).get('sequence', 0)}

    def task_audit_history(row, submitted):
        # Audit receipt/review time is independent of the evidence/schedule cutoff.
        submissions = {}
        for event in by_task[row['id']]:
            if event['event_type'] not in {'submission', 'resubmission'} or instant(event['occurred_at']) > report_snapshot:
                continue
            details = _event_details(event)
            try:
                captured = instant(details['captured_at']).astimezone(tz).date()
            except (KeyError, TypeError, ValueError):
                continue
            explicit = details.get('reporting_week_start')
            if ((explicit == start.isoformat()) or (not explicit and start <= captured <= finish)
                    or (submitted and event['id'] == submitted['id'])):
                submissions[event['id']] = captured.isoformat()
        result = []
        for event in by_task[row['id']]:
            if instant(event['occurred_at']) > report_snapshot:
                continue
            if event['id'] in submissions or (event.get('target_event_id') in submissions and
                    event['event_type'] in {'review_accept', 'review_reject', 'completion_confirm'}):
                item = audit_event(event)
                if event['id'] in submissions:
                    item['captured_date'] = submissions[event['id']]
                result.append(item)
        return result

    tasks, previous_week = [], {}

    def public_event(event):
        if not event:
            return None
        details = dict(_event_details(event))
        details.pop("payload_digest", None)
        return {"id": str(event["id"]), "event_type": event["event_type"],
                "occurred_at": instant(event["occurred_at"]).isoformat(),
                "body": event.get("body") or "", "details": details, "files": []}

    for row in task_rows:
        task = planned(row, start, finish)
        if task is None:
            continue
        analyses, used_ids, missing, observed_reviewed = analysis(row, all_observations)
        photos, submitted, photo_reviewed = submission(row, start, finish)
        source = "vision" if analyses else "manager" if photos else "missing"
        latest_targets = {(str(observation["location_id"]), observation["target_key"], observation["view_key"]): observation
                          for observation in all_observations if observation["task_id"] == row["id"]}
        missing_observation_ids = {item["observation_id"] for item in missing}
        needs_supplement = any(str(observation["id"]) in missing_observation_ids
                               for observation in latest_targets.values()) and not photos
        task.update(source=source, analyses=analyses, photos=photos, unobserved=missing,
                    observation_ids=used_ids, submission_id=str(submitted["id"]) if submitted else None,
                    submission_history=submission_history(row, start, finish),
                    requires_manager_evidence=needs_supplement,
                    review_complete=(observed_reviewed if analyses else photo_reviewed) and (photo_reviewed or not photos), description="")
        if schedule_basis == 'latest_approved':
            task['audit_history'] = task_audit_history(row, submitted)
        latest_review = None
        if submitted:
            reviews = [event for event in by_task[row["id"]]
                       if event.get("target_event_id") == submitted["id"]
                       and event["event_type"] in {"review_accept", "review_reject", "completion_confirm"}]
            latest_review = reviews[-1] if reviews else None
        task.update(
            id=row["id"], start=row.get("start"), finish=row.get("finish"),
            effective_start=row.get("effective_start"), effective_finish=row.get("effective_finish"),
            category_codes=row.get("category_codes"), effective_work=None,
            latest_submission=public_event(submitted), latest_review=public_event(latest_review),
            handoffs=[],
            status=("confirmed" if latest_review and latest_review["event_type"] == "completion_confirm" else
                    "rejected" if latest_review and latest_review["event_type"] == "review_reject" else
                    "accepted" if latest_review else
                    "review_pending" if submitted else
                    "rejected" if any(item.get("status") == "rejected" for item in missing) else
                    "observation_review_pending" if analyses else
                    "ai_observing" if row.get("processing_route") == "ai" else
                    "planned"),
        )
        corrections = [event for event in by_task[row["id"]]
                       if event["event_type"] == "review_reject" and event.get("body")
                       and start <= instant(event["occurred_at"]).astimezone(tz).date() <= finish]
        task["review_note"] = corrections[-1]["body"] if corrections else ""
        task["completion_confirmed"] = complete_before(row, schedule_cutoff)
        task["schedule_status"] = ("Head office completion confirmed" if task["completion_confirmed"] else
            "Delayed / carried over" if task["carried_over"] else
            "Delayed / incomplete" if task["delayed"] else
            "Evidence reviewed; completion not confirmed" if task["review_complete"] else
            "Awaiting Head Office Confirmation")
        if task["continued_from_previous_week"]:
            old_analyses, old_ids, _, _ = analysis(row, prior_observations)
            old_photos, old_submitted, _ = submission(row, start - timedelta(days=7), finish - timedelta(days=7))
            previous_week[task["task_id"]] = {"analyses": old_analyses, "photos": old_photos,
                                               "observation_ids": old_ids,
                                               "submission_id": str(old_submitted["id"]) if old_submitted else None,
                                               "latest_submission": public_event(old_submitted)}
            comparisons = []
            for old in old_analyses:
                if old["observations"]:
                    last = old["observations"][-1]
                    comparisons.append(last["date"] + " / " + old["view_key"] + ": " +
                                       ", ".join(f"{name} {value:g}%" for name, value in last["values"].items()))
            comparisons.extend(photo["date"] + f" / manager {photo['progress_percent']:g}%" for photo in old_photos)
            if comparisons:
                task["description"] = "Previous reporting week: " + "; ".join(comparisons)
            if old_photos and len(old_photos) == len(photos) == 1:
                photos[0].update(baseline_progress_percent=old_photos[0]["progress_percent"],
                                 baseline_date=old_photos[0]["date"], baseline_source="previous_submission")
        tasks.append(task)

    daily_site_photos = []
    locations = service.table("locations")
    provider = locations.c.get("camera_provider")
    provider = provider if provider is not None else literal(None)
    daily_query = select(daily_table, locations.c.code.label("location_code"),
        provider.label("camera_provider")).join(
        locations, locations.c.id == daily_table.c.location_id).where(
            daily_table.c.site_id == ctx["site"]["id"], locations.c.site_id == ctx["site"]["id"],
            provider == "oxblue",
            daily_table.c.observation_date >= start, daily_table.c.observation_date <= start + timedelta(days=4),
            (daily_table.c.schedule_id == ctx["schedule"]["id"]) | daily_table.c.schedule_id.is_(None),
        )
    if profile.get("primary_location_code"):
        daily_query = daily_query.where(locations.c.code == profile["primary_location_code"])
    try:
        candidates_table = service.table("vision_photo_candidates")
    except KeyError:
        candidates_table = None
    choices = defaultdict(list)
    for record in connection.execute(daily_query.order_by(daily_table.c.observation_date, locations.c.code, daily_table.c.id)).mappings():
        record = dict(record)
        record_date = record["observation_date"]
        candidates = []
        if candidates_table is not None:
            candidates = [dict(row) for row in connection.execute(select(candidates_table).where(
                candidates_table.c.site_id == ctx["site"]["id"],
                candidates_table.c.daily_record_id == record["id"],
            )).mappings() if not row.get("created_at") or instant(row["created_at"]) <= report_snapshot]
        review, _ = _review_state(_daily_review_state(service, connection, ctx["site"]["id"], record["id"], as_of=report_snapshot))
        rejected = review in {"rejected", "reject"} or record.get("selection_state") == "rejected"
        selected = next((c for c in candidates if c["id"] == record.get("selected_candidate_id")), None)
        inputs = [(record.get("photo_file_id"), record.get("captured_at"), "daily_record", None)]
        inputs += [(c.get("photo_file_id"), c.get("captured_at"), "vision_candidate", c) for c in candidates]
        for file_id, captured, source, candidate in inputs:
            if not file_id or not captured or instant(captured).astimezone(tz).date() != record_date:
                continue
            local_capture = instant(captured).astimezone(tz)
            location_code = str(record.get("location_code") or "")
            if not location_code or location_code.startswith("demo-"):
                continue
            original_stem = (f"sites/{ctx['site']['code']}/camera/{location_code}/"
                             f"{local_capture:%Y%m%d-%H%M%S}")
            photo_row = connection.execute(select(files).where(files.c.id == file_id,
                files.c.site_id == ctx["site"]["id"], files.c.kind == "photo", files.c.status == "ready")).mappings().first()
            try:
                # Only the registered camera's timestamped original namespace is Daily evidence.
                if (not photo_row or photo_row["relative_path"] not in
                        {original_stem + extension for extension in (".jpg", ".jpeg", ".png", ".webp")}
                        or photo_row["visibility"] not in {"site", "internal"}
                        or (candidate and candidate.get("source_sha256") != photo_row["sha256"])):
                    continue
                service.verify_bytes(photo_row)
            except (HTTPException, OSError, ValueError, TypeError):
                continue
            official = False
            if (selected and not rejected and record.get("selection_state") == "finalized"
                    and file_id == selected.get("photo_file_id") and file_id == record.get("photo_file_id")):
                quality, selected_time = selected.get("quality_summary"), selected.get("captured_at")
                result_row = connection.execute(select(files).where(files.c.id == selected.get("result_file_id"),
                    files.c.site_id == ctx["site"]["id"], files.c.kind == "vision_result_json", files.c.status == "ready")).mappings().first()
                try:
                    if (selected.get("status") == "succeeded" and isinstance(quality, dict) and quality.get("eligible") is True
                            and selected_time and instant(selected_time).astimezone(tz).date() == record_date
                            and photo_row["sha256"] == selected.get("source_sha256") and result_row
                            and str(result_row["relative_path"]).startswith("sites/" + ctx["site"]["code"] + "/")
                            and result_row["visibility"] in {"site", "internal"}):
                        projection = json.loads(service.verify_bytes(result_row).read_text(encoding="utf-8"))
                        official = (isinstance(projection, dict) and projection.get("candidate_id") == str(selected["id"])
                            and projection.get("source_sha256") == photo_row["sha256"]
                            and selected.get("manifest_sha256") == result_row["sha256"])
                except (HTTPException, OSError, ValueError, TypeError):
                    pass
            status = ("rejected" if rejected else "analyzed" if official else
                      "held" if record.get("selection_state") == "held" or any(c.get("status") in {"succeeded", "late"} for c in candidates) else
                      "processing" if any(c.get("status") in {"queued", "processing"} for c in candidates) else "unanalyzed")
            provenance = {"provider": "oxblue", "kind": "camera_original",
                "site_code": ctx["site"]["code"], "location_id": str(record["location_id"]),
                "location_code": location_code, "file_id": str(file_id),
                "source_sha256": photo_row["sha256"], "captured_at": instant(captured).isoformat()}
            choices[record_date].append((official, instant(captured), str(record["id"]), str(file_id), record, status, source, provenance))
    for record_date in sorted(choices):
        official, captured, _, file_id, record, status, source, provenance = max(choices[record_date], key=lambda item: item[:4])
        photo = asset(file_id, optional=True)
        if photo:
            daily_site_photos.append({"file_id": photo, "daily_record_id": str(record["id"]),
                "date": record_date.isoformat(), "captured_at": captured.isoformat(),
                "location_code": record.get("location_code"),
                "is_demo": False, "photo_provenance": provenance,
                "source": "vision_selected" if official else source, "analysis_status": status})
    selected_days = {day(row["date"]) for row in daily_site_photos}
    for offset in range(5):
        missing_day = start + timedelta(days=offset)
        if missing_day not in selected_days:
            issues.append({"date": missing_day.isoformat(), "reason": "daily_photo_unavailable"})

    daily_surface_references = _surface_reference_rows(
        service, connection, ctx, daily_rows, start, finish,
        report_snapshot=report_snapshot, asset=asset, issues=issues)

    first = min((row["start"] for row in task_rows if row.get("start")), default=start)
    project_monday = monday(first)
    changes = []
    task_map = {row["id"]: row for row in task_rows}
    for request in change_rows:
        row = task_map.get(request.get("task_id"))
        if not row or request.get("request_type") not in {"extension", "schedule", "work"}:
            continue
        demo_reference = next((event for event in reversed(by_task[row["id"]])
            if event["event_type"] == "workflow_state"
            and _event_details(event).get("kind") == "historical_demo_delay_reference"
            and _event_details(event).get("fixture_only") is True
            and _event_details(event).get("reporting_week_start") == start.isoformat()
            and _event_details(event).get("source_request_id") == str(request["id"])), None)
        current_approval = request['id'] in current_approvals
        historical_demo = bool(demo_reference and request["request_type"] == "extension"
                               and (request.get("status") in (None, "pending") or current_approval)
                               and instant(request["created_at"]) >= schedule_cutoff)
        if instant(request["created_at"]) >= schedule_cutoff and not (historical_demo or current_approval):
            continue
        history = [event for event in event_rows if event.get("request_id") == request["id"]
                   and event['task_id'] == request['task_id']
                   and (instant(event["occurred_at"]) < schedule_cutoff or (
                       current_approval and instant(event['occurred_at']) <= report_snapshot))]
        decisions = [event for event in history if event["event_type"] in {"request_accept", "request_reject"}]
        applies = [event for event in history if event["event_type"] in {"schedule_apply", "work_apply"}]
        decided = decisions[-1] if decisions else None
        applied = applies[-1] if applies else None
        created_day = instant(request["created_at"]).astimezone(tz).date()
        activity_this_week = any(start <= instant(event["occurred_at"]).astimezone(tz).date() < start + timedelta(days=7)
                                 for event in history)
        if created_day < start and decided and not activity_this_week and not current_approval:
            continue
        state = ("accepted" if decided and decided["event_type"] == "request_accept" else
                 "rejected" if decided else "pending")
        a, b = plan(row)
        work_history = [event for event in by_task[row["id"]]
                        if event["event_type"] == "work_apply" and instant(event["occurred_at"]) < schedule_cutoff]
        changes.append({
            "request_id": str(request["id"]), "task_id": str(request["task_id"]), "task_name": row["task_name"],
            "request_type": request["request_type"], "proposed_work": request.get("proposed_work"),
            "current_work": _event_details(work_history[-1]).get("effective_work") if work_history else None,
            "reason": (("[Historical demo; later request used as an example] " + (request.get("reason") or ""))
                       if historical_demo else request.get("reason")),
            "historical_demo": historical_demo,
            "requested_at": instant(request["created_at"]).isoformat(),
            "demo_reference_event_id": str(demo_reference["id"]) if historical_demo else None,
            "status": state, "application_status": "applied" if applied else "not_applied",
            "applied_at": instant(applied["occurred_at"]).isoformat() if applied else None,
            "decided_at": instant(decided["occurred_at"]).isoformat() if decided else None,
            "decision_reason": decided.get("body") if decided else None,
            "requested_week": ((start if historical_demo else monday(created_day)) - project_monday).days // 7 + 1,
            "applies_from_week": ((monday(instant(applied["occurred_at"]).astimezone(tz).date()) - project_monday).days // 7 + 1
                                  if applied else None),
            "original_start": row.get("start"), "original_finish": row.get("finish"),
            "current_start": a, "current_finish": b,
            "proposed_start": request.get("proposed_start") or a,
            "proposed_finish": request.get("proposed_finish") or b,
            **({'decision_timing': 'after_reporting_period'} if current_approval else {}),
            **({'audit_history': [audit_event(event) for event in history
                 if event['event_type'] in {'request_accept', 'request_reject', 'schedule_apply', 'work_apply'}
                 and instant(event['occurred_at']) <= report_snapshot]}
               if schedule_basis == 'latest_approved' else {}),
        })

    previous_week_schedule_changes = []
    prior_start = start - timedelta(days=7)
    for event in event_rows:
        if event["event_type"] != "schedule_apply":
            continue
        applied_day = instant(event["occurred_at"]).astimezone(tz).date()
        if not prior_start <= applied_day < start:
            continue
        row = task_map.get(event.get("task_id"))
        if row:
            details = _event_details(event)
            previous_week_schedule_changes.append({
                "task_id": str(row["id"]), "task_name": row["task_name"],
                "original_finish": str(details.get("before_finish") or row.get("finish")),
                "current_finish": str(details.get("after_finish") or plan(row)[1]),
                "applied_at": instant(event["occurred_at"]).isoformat(),
            })

    # The report evidence window is Mon-Sun, but the forward plan keeps the
    # existing Mon-Fri working-day horizon used by the schedule view.
    following_start = start + timedelta(days=7)
    following_finish = following_start + timedelta(days=4)
    following = [value for row in task_rows if (value := planned(row, following_start, following_finish)) is not None]
    missing_ids = [task["task_id"] for task in tasks if task["source"] == "missing" or task["requires_manager_evidence"]]
    requires_vision = any(task.get("processing_route") == "ai" and task.get("source") == "missing" for task in tasks)
    delivery = delivery_state(service, connection, ctx, start, all_observations, requires_vision)
    readiness_tasks = [{"task_id": task["task_id"], "task_name": task["task_name"], "source": task["source"],
                        "has_data": task["task_id"] not in missing_ids, "has_vision_data": bool(task["analyses"]),
                        "needs_manager_photo": delivery["complete"] and task["task_id"] in missing_ids} for task in tasks]
    week = (start - project_monday).days // 7 + 1
    if week < 1:
        fail(422, "공사 시작 이전 주차입니다.")
    return jsonable_encoder({
        "schema_version": CONTRACT_VERSION, "template_version": TEMPLATE_VERSION,
        "generator_version": GENERATOR_VERSION, "site_code": ctx["site"]["code"],
        **({'schedule_basis': schedule_basis,
            'schedule_updated_at': max((instant(event['occurred_at']) for event in approved_schedule_updates.values()), default=None)}
           if schedule_basis == 'latest_approved' else {}),
        "site_name": ctx["site"].get("name", ctx["site"]["code"]),
        "site_address": ctx["site"].get("address") or "", "schedule_id": str(ctx["schedule"]["id"]),
        "schedule_version": ctx["schedule"].get("version"), "timezone": ctx["site"]["timezone"],
        "week": week, "period_start": start, "period_end": finish, "period_finish": finish,
        "project_start": first, "project_finish": max((plan(row)[1] for row in task_rows if plan(row)[1]), default=finish),
        **profile, "tasks": tasks, "next_week_tasks": following, "previous_week": previous_week,
        "daily_site_photos": daily_site_photos, "extension_requests": changes,
        "daily_surface_references": daily_surface_references,
        "previous_week_schedule_changes": previous_week_schedule_changes, "missing_task_ids": missing_ids,
        "ready_for_final": bool(tasks) and delivery["complete"] and not missing_ids,
        "ready_for_approval": bool(tasks) and delivery["complete"] and not missing_ids and all(task["review_complete"] for task in tasks),
        "readiness": {"vision": delivery, "ready_for_final": bool(tasks) and delivery["complete"] and not missing_ids,
                      "missing_task_ids": missing_ids, "tasks": readiness_tasks},
        "asset_manifest": manifest, "asset_issues": issues,
        "comparison_rule": "Only continuing tasks have previous-week evidence; no cross-view averaging.",
        "is_demo": ctx["site"]["code"].startswith("brea-weekly-test-") or ctx["site"]["code"].startswith("test-"),
    })
