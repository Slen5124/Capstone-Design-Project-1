import sys
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/vision'))

from project_vision_models import VisionResultArtifact
from project_roi_adapter import measure_target
from project_vision_models import VisionJobResult


def valid_v2_result():
    return {
        'schema_version': 'vision-result-v2',
        'candidate_id': '8ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'source_sha256': 'a' * 64,
        'model_fingerprint': 'b' * 64,
        'roi_fingerprint': 'c' * 64,
        'quality_policy_version': 'quality-latest-v2-draft',
        'targets': [{
            'target_key': 'wall-board-1',
            'roi_px': 1000,
            'installed_px': 200,
            'not_installed_px': 500,
            'occluded_px': 100,
            'not_target_px': 100,
            'other_surface_px': 50,
            'invalid_px': 50,
            'mean_confidence': 0.82,
            'sharpness_score': 130.0,
            'mean_luma': 120.0,
            'extreme_luma_fraction': 0.02,
            'review_required': False,
        }],
    }


def test_v2_result_requires_all_six_pixel_classes_and_image_quality_metrics():
    result = VisionResultArtifact.model_validate(valid_v2_result())
    assert result.schema_version == 'vision-result-v2'

    missing_quality = valid_v2_result()
    del missing_quality['targets'][0]['sharpness_score']
    with pytest.raises(ValidationError):
        VisionResultArtifact.model_validate(missing_quality)

    missing_class = valid_v2_result()
    del missing_class['targets'][0]['invalid_px']
    with pytest.raises(ValidationError):
        VisionResultArtifact.model_validate(missing_class)


def test_v2_result_rejects_pixel_counts_that_do_not_cover_the_roi():
    result = valid_v2_result()
    result['targets'][0]['other_surface_px'] += 1
    with pytest.raises(ValidationError):
        VisionResultArtifact.model_validate(result)


def test_real_adapter_target_result_round_trips_through_job_result_contract():
    shape = (10, 10)
    roi = np.zeros(shape, dtype=bool)
    roi[1:8, 1:8] = True
    semantic = np.zeros(shape, dtype=np.uint8)
    state = np.zeros(shape, dtype=np.uint8)
    confidence = np.full(shape, 0.9, dtype=np.float32)
    content = np.ones(shape, dtype=bool)
    rgb = np.full((*shape, 3), 120, dtype=np.uint8)
    target = {
        'target_key': 'wall-board-1',
        'surface_type': 'wall',
    }
    adapter_target = measure_target(target, roi, roi, semantic, state,
                                    confidence, content, rgb)
    result = valid_v2_result()
    result['targets'] = [adapter_target]

    artifact = VisionResultArtifact.model_validate(result)
    job = VisionJobResult.model_validate({
        'claim_id': '8ac5dd0f-8e9b-4ae9-a32e-69e8618b9081',
        'status': 'succeeded',
        'input_fingerprint': 'd' * 64,
        'result': result,
    })

    assert artifact.targets[0].installed_ratio == adapter_target['installed_ratio']
    assert artifact.targets[0].observed_fraction == adapter_target['observed_fraction']
    assert job.result.targets[0].installed_ratio == adapter_target['installed_ratio']
