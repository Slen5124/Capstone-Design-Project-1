"""Choose one stable, latest photo for each completed local clock hour."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class PhotoSample:
    path: Path
    captured_at: datetime
    mtime_epoch: float


def select_latest_stable_by_hour(samples, *, now: datetime, stable_seconds: int = 300):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now must be timezone-aware')
    if stable_seconds < 0:
        raise ValueError('stable_seconds must not be negative')
    now_local = now.astimezone(now.tzinfo)
    current_hour = now_local.replace(minute=0, second=0, microsecond=0)
    grouped = {}
    for sample in samples:
        if not isinstance(sample, PhotoSample):
            raise TypeError('samples must contain PhotoSample values')
        if sample.captured_at.tzinfo is None or sample.captured_at.utcoffset() is None:
            raise ValueError('captured_at must be timezone-aware')
        age = now.timestamp() - sample.mtime_epoch
        if age < stable_seconds:
            continue
        local_capture = sample.captured_at.astimezone(now.tzinfo)
        hour = local_capture.replace(minute=0, second=0, microsecond=0)
        if hour >= current_hour:
            continue
        previous = grouped.get(hour)
        sort_key = (sample.captured_at, sample.mtime_epoch, sample.path.as_posix())
        if previous is None or sort_key > previous[0]:
            grouped[hour] = (sort_key, sample)
    return [grouped[hour][1] for hour in sorted(grouped)]
