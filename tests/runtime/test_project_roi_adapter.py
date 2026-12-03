import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/vision'))

from project_roi_adapter import measure_target, transform_target_rois


def target(surface='wall', key='wall-board-1', polygon=None):
    return {
        'target_key': key,
        'surface_type': surface,
        'roi_confirmed': True,
        'roi': {
            'coordinate_space': 'original',
            'source_wh': [10, 10],
            'polygons': [{'exterior': polygon or [[1, 1], [8, 1], [8, 8], [1, 8]], 'holes': []}],
            'exclusions': [],
        },
    }


def test_transforms_confirmed_original_pixel_polygons_and_rejects_overlap():
    targets = [target()]
    transformed = transform_target_rois(
        targets, (10, 10), transform={'mode': 'identity'},
        apply_mask=lambda mask, _transform, _fill: mask,
    )
    assert transformed['wall-board-1'][0].shape == (10, 10)
    assert transformed['wall-board-1'][0].sum() > 0
    with pytest.raises(ValueError, match='overlap'):
        transform_target_rois(
            [target(), target(key='wall-board-2')], (10, 10), transform={},
            apply_mask=lambda mask, _transform, _fill: mask,
        )


def test_measurement_six_pixel_classes_cover_roi_and_surface_disagreement_is_not_installed():
    shape = (10, 10)
    roi = np.zeros(shape, bool)
    roi[1:8, 1:8] = True
    semantic = np.zeros(shape, np.uint8)
    state = np.zeros(shape, np.uint8)
    confidence = np.full(shape, 0.9, np.float32)
    content = np.ones(shape, bool)
    rgb = np.full((*shape, 3), 120, np.uint8)
    semantic[1:3, 1:3] = 1
    state[1:3, 1:3] = 4
    state[3:5, 3:5] = 1
    state[5:6, 5:6] = 6
    semantic[6:7, 6:7] = 5
    state[6:7, 6:7] = 7
    content[7, 7] = False

    row = measure_target(target(), roi, roi, semantic, state, confidence, content, rgb)

    counts = [row[name] for name in ('installed_px', 'not_installed_px', 'occluded_px',
                                      'not_target_px', 'other_surface_px', 'invalid_px')]
    assert sum(counts) == row['roi_px'] == int(roi.sum())
    assert row['installed_px'] == 4
    assert row['not_installed_px'] == 38
    assert row['other_surface_px'] == 4
    assert row['occluded_px'] == 1
    assert row['invalid_px'] == 1
    assert row['observed_fraction'] == pytest.approx((row['installed_px'] + row['not_installed_px']) / row['roi_px'])


def test_roi_requires_explicit_original_space_and_confirmation():
    invalid = target()
    invalid['roi']['coordinate_space'] = 'model_input'
    with pytest.raises(ValueError, match='coordinate'):
        transform_target_rois([invalid], (10, 10), {}, lambda mask, *_: mask)

    invalid = target()
    invalid['roi_confirmed'] = False
    with pytest.raises(ValueError, match='confirmed'):
        transform_target_rois([invalid], (10, 10), {}, lambda mask, *_: mask)
