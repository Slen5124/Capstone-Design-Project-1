"""Edit a task's related surface without changing schedule evidence."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select, update

from db import engine
from records import Input

router = APIRouter(tags=["schedule tags"])


class SurfaceInput(Input):
    surface_type: Literal["floor", "ceiling", "wall"] | None


@router.patch("/sites/{site_code}/schedules/{version}/tasks/{task_id}/surface-type")
def set_surface_type(site_code: str, version: str, task_id: UUID,
                     payload: SurfaceInput, request: Request):
    ts = request.app.state.tables
    tasks, schedules, sites = (ts[name] for name in ("schedule_tasks", "schedules", "sites"))
    scope = select(schedules.c.id).join(sites, schedules.c.site_id == sites.c.id).where(
        sites.c.code == site_code, schedules.c.version == version,
    )
    with engine.begin() as conn:
        row = conn.execute(update(tasks).where(
            tasks.c.id == task_id, tasks.c.schedule_id.in_(scope),
        ).values(surface_type=payload.surface_type).returning(tasks)).mappings().first()
        if row is None:
            raise HTTPException(404, "Task not found in this site and schedule")
        return dict(row)
