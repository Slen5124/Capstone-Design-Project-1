import sys
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))

from project_vision_models import DailyRecordIntake, VisionResultArtifact, VisionTargetResult


def _intake(**overrides):
    payload = {
        'id': uuid4(),
        'location_id': uuid4(),
        'photo_file_id': uuid4(),
        'captured_at': '2026-11-30T10:15:00+09:00',
        'schedule_id': uuid4(),
        'view_key': 'approved-front-view',
        'mapping_version': 'mapping-v1',
    }
    payload.update(overrides)
    return payload


def _v2_result(**target_overrides):
    target = {
        'target_key': 'wall-board-1',
        'roi_px': 100,
        'installed_px': 50,
        'not_installed_px': 20,
        'occluded_px': 10,
        'not_target_px': 10,
        'other_surface_px': 5,
        'invalid_px': 5,
        'mean_confidence': 0.82,
        'sharpness_score': 145.2,
        'mean_luma': 120.0,
        'extreme_luma_fraction': 0.02,
        'review_required': False,
    }
    target.update(target_overrides)
    return {
        'schema_version': 'vision-result-v2',
        'candidate_id': uuid4(),
        'source_sha256': 'a' * 64,
        'model_fingerprint': 'b' * 64,
        'roi_fingerprint': 'c' * 64,
        'quality_policy_version': 'quality-latest-v2-draft',
        'targets': [target],
    }


def test_intake_requires_timezone_and_rejects_client_roi():
    with pytest.raises(ValidationError):
        DailyRecordIntake(**_intake(captured_at='2026-11-30T10:15:00'))
    DailyRecordIntake(**_intake())
    with pytest.raises(ValidationError):
        DailyRecordIntake(**_intake(roi={'polygons': []}))


def test_v2_result_requires_six_class_counts_and_quality_metrics():
    VisionResultArtifact(**_v2_result())
    with pytest.raises(ValidationError):
        VisionResultArtifact(**_v2_result(invalid_px=4))
    with pytest.raises(ValidationError):
        VisionResultArtifact(**_v2_result(sharpness_score=None))
