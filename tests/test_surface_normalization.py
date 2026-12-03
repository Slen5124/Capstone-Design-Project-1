import base64
import hashlib
import io
import json
from pathlib import Path
import sys

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/vision'))

from surface_normalization import (  # noqa: E402
    SurfaceResultError,
    normalize_surface_result,
)


def _surface(name, *, held=False):
    if held:
        return {
            'surface': name,
            'detected_surface_pixels': 400,
            'installed_pixels': 100,
            'not_installed_pixels': 100,
            'occluded_pixels': 50,
            'invalid_prediction_pixels': 50,
            'other_surface_or_non_target_pixels': 100,
            'state_classified_fraction_of_detected_surface': 0.5,
            'mean_state_confidence': 0.5,
            'installed_fraction': None,
            'status': 'held',
            'reasons': ['low_state_confidence'],
        }
    return {
        'surface': name,
        'detected_surface_pixels': 1000,
        'installed_pixels': 400,
        'not_installed_pixels': 400,
        'occluded_pixels': 50,
        'invalid_prediction_pixels': 50,
        'other_surface_or_non_target_pixels': 100,
        'state_classified_fraction_of_detected_surface': 0.8,
        'mean_state_confidence': 0.8,
        'installed_fraction': 0.5,
        'status': 'estimated',
        'reasons': [],
    }


def _raw(photo):
    return {
        'schema_version': 'aloha-vision-service/1.0',
        'status': 'completed',
        'roi_required': False,
        'inference_id': 'inference-1',
        'source': {
            'sha256': hashlib.sha256(photo).hexdigest(),
            'reference_id': 'candidate-1',
            'filename': 'camera.jpg',
        },
        'model': {
            'checkpoint_sha256': 'c' * 64,
            'model_id': 'aloha-joint-five-city-seed0-epoch4',
        },
        'surfaces': {
            'wall': _surface('wall'),
            'ceiling': _surface('ceiling', held=True),
            'floor': _surface('floor'),
        },
        'quality': {
            'review_required': True,
            'flags': ['one_or_more_surfaces_held'],
            'mean_input_luma': 120.0,
        },
        'artifacts': {
            'result': {'filename': 'result.json', 'url': '/v1/results/inference-1/files/result.json'},
        },
    }


def test_normalizer_preserves_bytes_hash_pixel_sums_and_per_surface_held_state():
    photo = b'photo'
    # Deliberately non-canonical JSON: the digest must be of these exact bytes.
    raw_bytes = (json.dumps(_raw(photo), ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    normalized = normalize_surface_result(
        raw_bytes,
        candidate_id='candidate-1',
        expected_source_sha256=hashlib.sha256(photo).hexdigest(),
        expected_model_fingerprint='c' * 64,
    )

    assert normalized.raw_result_sha256 == hashlib.sha256(raw_bytes).hexdigest()
    assert normalized.raw_result_bytes == raw_bytes
    assert normalized.surface_measurements['wall']['installed_pixels'] == 400
    assert normalized.surface_measurements['ceiling']['status'] == 'held'
    assert normalized.surface_measurements['ceiling']['installed_fraction'] is None
    assert normalized.selection_quality['measurement_scope'] == 'semantic_detected_surface_union'
    assert normalized.selection_quality['decision'] == 'held'
    payload = normalized.as_surface_result()
    assert base64.b64decode(payload['raw_result_bytes_base64']) == raw_bytes
    assert payload['artifacts'] == [{
        'key': 'result',
        'filename': 'result.json',
        'url': '/v1/results/inference-1/files/result.json',
    }]


def test_normalizer_rejects_source_or_model_identity_mismatch():
    photo = b'photo'
    raw_bytes = json.dumps(_raw(photo), separators=(',', ':')).encode('utf-8')
    with pytest.raises(SurfaceResultError, match='source_sha256'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1', expected_source_sha256='a' * 64)
    with pytest.raises(SurfaceResultError, match='model_fingerprint'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1', expected_model_fingerprint='d' * 64)


def test_normalizer_rejects_pixel_sum_mismatch_instead_of_repairing_it():
    photo = b'photo'
    value = _raw(photo)
    value['surfaces']['wall']['other_surface_or_non_target_pixels'] += 1
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')
    with pytest.raises(SurfaceResultError, match='pixel_sum'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1')


def test_one_held_surface_does_not_hold_other_surface_when_image_quality_is_known():
    photo = io.BytesIO()
    image = Image.new('RGB', (32, 32), (80, 80, 80))
    draw = ImageDraw.Draw(image)
    for x in range(0, 32, 2):
        draw.rectangle((x, 0, x, 31), fill=(170, 170, 170))
    image.save(photo, format='PNG')
    photo_bytes = photo.getvalue()
    value = _raw(photo_bytes)
    for name in ('wall', 'floor'):
        value['surfaces'][name].update({
            'installed_pixels': 450,
            'not_installed_pixels': 450,
            'invalid_prediction_pixels': 0,
            'other_surface_or_non_target_pixels': 50,
            'state_classified_fraction_of_detected_surface': 0.9,
            'mean_state_confidence': 0.9,
        })
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')

    normalized = normalize_surface_result(raw_bytes, candidate_id='candidate-1', photo_bytes=photo_bytes)

    assert normalized.selection_quality['surfaces']['wall']['held'] is False
    assert normalized.selection_quality['surfaces']['ceiling']['held'] is True
    assert normalized.selection_quality['decision'] == 'pass'
    assert normalized.selection_quality['image_quality']['algorithm'] == 'grayscale_laplacian_variance_v1'
    assert normalized.selection_quality['image_quality']['sharpness_score'] >= 100


def test_normalizer_recomputes_surface_ratios_from_pixel_counts():
    photo = b'photo'
    value = _raw(photo)
    value['surfaces']['wall']['installed_fraction'] = 0.55
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')
    with pytest.raises(SurfaceResultError, match='installed_fraction_mismatch'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1')


def test_normalizer_rejects_non_finite_numbers_in_raw_json():
    photo = b'photo'
    value = _raw(photo)
    value['surfaces']['wall']['mean_state_confidence'] = float('nan')
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')
    with pytest.raises(SurfaceResultError, match='raw_result_json_invalid'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1')


def test_unsupported_surface_with_missing_pixel_metrics_is_held_not_arithmetic_error():
    photo = b'photo'
    value = _raw(photo)
    value['surfaces']['floor'] = {
        'surface': 'floor',
        'detected_surface_pixels': 1000,
        'status': 'unsupported_installation_state',
        'reasons': ['checkpoint_has_no_installation_classes_for_this_surface'],
        'state_classified_fraction_of_detected_surface': None,
        'mean_state_confidence': None,
        'installed_fraction': None,
    }
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')

    normalized = normalize_surface_result(raw_bytes, candidate_id='candidate-1')

    assert normalized.surface_measurements['floor']['held'] is True
    assert normalized.selection_quality['surfaces']['floor']['held'] is True
    assert normalized.selection_quality['surfaces']['floor']['other_or_invalid_fraction_of_detected_surface'] is None


def test_unsupported_surface_without_detected_pixel_count_remains_held_unknown():
    photo = b'photo'
    value = _raw(photo)
    value['surfaces']['floor'] = {
        'surface': 'floor',
        'status': 'unsupported_installation_state',
        'reasons': ['checkpoint_has_no_installation_classes_for_this_surface'],
    }
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')

    normalized = normalize_surface_result(raw_bytes, candidate_id='candidate-1')

    floor = normalized.selection_quality['surfaces']['floor']
    assert normalized.surface_measurements['floor'].get('detected_surface_pixels') is None
    assert floor['held'] is True
    assert floor['detected_surface_pixels'] is None
    assert floor['occluded_fraction_of_detected_surface'] is None
    assert floor['other_or_invalid_fraction_of_detected_surface'] is None
    assert 'detected_surface_pixels_unknown' in floor['reasons']


def test_normalizer_rejects_unfinished_runtime_result():
    photo = b'photo'
    value = _raw(photo)
    value['status'] = 'processing'
    raw_bytes = json.dumps(value, separators=(',', ':')).encode('utf-8')

    with pytest.raises(SurfaceResultError, match='status_invalid'):
        normalize_surface_result(raw_bytes, candidate_id='candidate-1')
