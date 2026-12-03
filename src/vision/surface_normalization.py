"""Validate and project the delivered ROI-free Vision result without rewriting it."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import io
import json
import math
import re


SURFACE_KEYS = ('wall', 'ceiling', 'floor')
MEASUREMENT_SCOPE = 'semantic_detected_surface_union'
PIXEL_FIELDS = (
    'installed_pixels', 'not_installed_pixels', 'occluded_pixels',
    'invalid_prediction_pixels', 'other_surface_or_non_target_pixels',
)
HEX64 = re.compile(r'^[0-9a-f]{64}$')


class SurfaceResultError(ValueError):
    pass


def _require_hex(value, name):
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise SurfaceResultError(f'{name}_invalid')
    return value


def _optional_number(value, name):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SurfaceResultError(f'{name}_invalid')
    return float(value)


def _optional_nonnegative_int(value, name):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SurfaceResultError(f'{name}_invalid')
    return value


def _image_quality(photo_bytes):
    metadata = {
        'algorithm': 'grayscale_laplacian_variance_v1',
        'sample_max_side': 512,
        'sharpness_threshold': 100.0,
        'mean_luma_threshold': [40.0, 220.0],
        'extreme_luma_cutoffs': [16, 245],
        'extreme_luma_max_fraction': 0.20,
    }
    if photo_bytes is None:
        return {
            **metadata,
            'mean_input_luma': None, 'sharpness_score': None,
            'extreme_luma_fraction': None, 'reasons': ['image_quality_unknown'],
        }
    try:
        from PIL import Image
        with Image.open(io.BytesIO(photo_bytes)) as source:
            image = source.convert('L')
            image.thumbnail((metadata['sample_max_side'], metadata['sample_max_side']))
            width, height = image.size
            pixels = list(image.tobytes())
            if not pixels:
                raise ValueError
            mean = sum(pixels) / len(pixels)
            laplacians = []
            for y in range(1, height - 1):
                row = y * width
                for x in range(1, width - 1):
                    center = pixels[row + x]
                    laplacians.append(4 * center - pixels[row + x - 1] - pixels[row + x + 1]
                                     - pixels[row - width + x] - pixels[row + width + x])
            lap_mean = sum(laplacians) / len(laplacians) if laplacians else 0.0
            variance = (sum((value - lap_mean) ** 2 for value in laplacians) / len(laplacians)
                        if laplacians else 0.0)
            extreme = sum(value <= 16 or value >= 245 for value in pixels) / len(pixels)
            return {
                **metadata,
                'mean_input_luma': mean, 'sharpness_score': variance,
                'extreme_luma_fraction': extreme, 'reasons': [],
            }
    except (ImportError, OSError, ValueError, TypeError):
        return {
            **metadata,
            'mean_input_luma': None, 'sharpness_score': None,
            'extreme_luma_fraction': None, 'reasons': ['image_quality_unknown'],
        }


def _quality(raw, surfaces, photo_bytes=None):
    source_quality = raw.get('quality')
    if not isinstance(source_quality, dict):
        raise SurfaceResultError('quality_invalid')
    flags = source_quality.get('flags', [])
    if not isinstance(flags, list) or any(not isinstance(value, str) for value in flags):
        raise SurfaceResultError('quality_flags_invalid')
    surface_quality = {}
    decision = 'pass'
    eligible_surface_count = 0
    for key, entry in surfaces.items():
        detected = entry.get('detected_surface_pixels')
        occluded = entry.get('occluded_pixels')
        other = entry.get('other_surface_or_non_target_pixels')
        invalid = entry.get('invalid_prediction_pixels')
        occluded_fraction = (occluded / detected
                             if isinstance(occluded, int) and isinstance(detected, int) and detected else None)
        other_invalid_fraction = ((other + invalid) / detected
                                  if isinstance(other, int) and isinstance(invalid, int)
                                  and isinstance(detected, int) and detected else None)
        status = entry.get('status')
        held = status != 'estimated'
        reasons = list(entry.get('reasons') or [])
        if not isinstance(detected, int):
            held = True
            reasons.append('detected_surface_pixels_unknown')
        elif detected < 500:
            held = True
            if 'detected_surface_too_small' not in reasons:
                reasons.append('detected_surface_too_small')
        classified_fraction = entry.get('state_classified_fraction_of_detected_surface')
        confidence = entry.get('mean_state_confidence')
        if classified_fraction is None:
            held = True
            reasons.append('classification_fraction_unknown')
        elif classified_fraction < 0.70:
            held = True
            reasons.append('classification_fraction_below_selection_threshold')
        if confidence is None:
            held = True
            reasons.append('state_confidence_unknown')
        elif confidence < 0.70:
            held = True
            reasons.append('state_confidence_below_selection_threshold')
        if occluded_fraction is None or occluded_fraction > 0.20:
            held = True
            reasons.append('occlusion_ratio_unknown_or_high' if occluded_fraction is None
                           else 'occlusion_ratio_above_selection_threshold')
        if other_invalid_fraction is None or other_invalid_fraction > 0.10:
            held = True
            reasons.append('other_or_invalid_ratio_unknown_or_high' if other_invalid_fraction is None
                           else 'other_or_invalid_ratio_above_selection_threshold')
        surface_quality[key] = {
            'status': status,
            'held': held,
            'detected_surface_pixels': detected,
            'state_classified_fraction_of_detected_surface': classified_fraction,
            'mean_state_confidence': confidence,
            'occluded_fraction_of_detected_surface': occluded_fraction,
            'other_or_invalid_fraction_of_detected_surface': other_invalid_fraction,
            'reasons': list(dict.fromkeys(reasons)),
        }
        if not held:
            eligible_surface_count += 1
    image_quality = _image_quality(photo_bytes)
    image_quality['source_reported_mean_input_luma'] = source_quality.get('mean_input_luma')
    global_reasons = list(image_quality['reasons'])
    if image_quality['mean_input_luma'] is None:
        decision = 'held'
    elif not 40 <= image_quality['mean_input_luma'] <= 220:
        global_reasons.append('mean_luma_outside_selection_threshold')
        if image_quality['mean_input_luma'] < 40:
            global_reasons.append('low_light')
        decision = 'held'
    if image_quality['sharpness_score'] is None:
        global_reasons.append('sharpness_unknown')
        decision = 'held'
    elif image_quality['sharpness_score'] < image_quality['sharpness_threshold']:
        global_reasons.append('sharpness_below_selection_threshold')
        decision = 'held'
    if image_quality['extreme_luma_fraction'] is None:
        global_reasons.append('extreme_luma_unknown')
        decision = 'held'
    elif image_quality['extreme_luma_fraction'] > image_quality['extreme_luma_max_fraction']:
        global_reasons.append('extreme_luma_above_selection_threshold')
        decision = 'held'
    global_flags = [flag for flag in flags if flag != 'one_or_more_surfaces_held']
    if global_flags:
        decision = 'held'
        global_reasons.extend(global_flags)
    if eligible_surface_count == 0:
        decision = 'held'
        global_reasons.append('no_surface_passes_selection')
    return {
        'policy_version': 'surface-selection-v1',
        'measurement_scope': MEASUREMENT_SCOPE,
        'decision': decision,
        'source_review_required': bool(source_quality.get('review_required')),
        'source_flags': flags,
        'image_quality': image_quality,
        'global_reasons': list(dict.fromkeys(global_reasons)),
        'eligible_surface_count': eligible_surface_count,
        'surfaces': surface_quality,
    }


@dataclass(frozen=True)
class NormalizedSurfaceResult:
    source_schema_version: str
    candidate_id: str
    inference_id: str
    source_sha256: str
    model_fingerprint: str
    raw_result: dict
    raw_result_bytes: bytes
    raw_result_sha256: str
    surface_measurements: dict
    selection_quality: dict
    artifacts: list[dict]

    def as_surface_result(self, *, artifacts: list[dict] | None = None) -> dict:
        return {
            'raw_result': self.raw_result,
            'raw_result_sha256': self.raw_result_sha256,
            'raw_result_bytes_base64': base64.b64encode(self.raw_result_bytes).decode('ascii'),
            'selection_quality': self.selection_quality,
            'artifacts': self.artifacts if artifacts is None else artifacts,
        }


def normalize_surface_result(raw_result_bytes: bytes, *, candidate_id: str,
                             expected_source_sha256: str | None = None,
                             expected_model_fingerprint: str | None = None,
                             photo_bytes: bytes | None = None) -> NormalizedSurfaceResult:
    if not isinstance(raw_result_bytes, bytes) or not raw_result_bytes:
        raise SurfaceResultError('raw_result_bytes_invalid')
    raw_result_sha256 = hashlib.sha256(raw_result_bytes).hexdigest()
    try:
        def reject_constant(value):
            raise ValueError(f'non-finite JSON number: {value}')
        raw = json.loads(raw_result_bytes.decode('utf-8'), parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise SurfaceResultError('raw_result_json_invalid') from exc
    except ValueError as exc:
        raise SurfaceResultError('raw_result_json_invalid') from exc
    if (not isinstance(raw, dict) or raw.get('schema_version') != 'aloha-vision-service/1.0'
            or raw.get('roi_required') is not False):
        raise SurfaceResultError('source_schema_version_invalid')
    if raw.get('status') != 'completed':
        raise SurfaceResultError('status_invalid')
    if not isinstance(candidate_id, str) or not candidate_id:
        raise SurfaceResultError('candidate_id_invalid')
    source = raw.get('source')
    model = raw.get('model')
    surfaces = raw.get('surfaces')
    artifacts = raw.get('artifacts')
    if not isinstance(source, dict) or not isinstance(model, dict) or not isinstance(surfaces, dict):
        raise SurfaceResultError('raw_result_shape_invalid')
    source_sha256 = _require_hex(source.get('sha256'), 'source_sha256')
    if expected_source_sha256 is not None and source_sha256 != expected_source_sha256:
        raise SurfaceResultError('source_sha256_mismatch')
    if source.get('reference_id') != candidate_id:
        raise SurfaceResultError('source_reference_id_mismatch')
    model_fingerprint = _require_hex(model.get('checkpoint_sha256'), 'model_fingerprint')
    if expected_model_fingerprint is not None and model_fingerprint != expected_model_fingerprint:
        raise SurfaceResultError('model_fingerprint_mismatch')
    inference_id = raw.get('inference_id')
    if not isinstance(inference_id, str) or not inference_id:
        raise SurfaceResultError('inference_id_invalid')
    if not isinstance(artifacts, dict):
        raise SurfaceResultError('artifacts_invalid')
    artifact_list = []
    for key, value in artifacts.items():
        if not isinstance(key, str) or not isinstance(value, dict):
            raise SurfaceResultError('artifacts_invalid')
        artifact_list.append({'key': key, **value})

    measurements = {}
    for key in SURFACE_KEYS:
        entry = surfaces.get(key)
        if not isinstance(entry, dict):
            raise SurfaceResultError(f'surface_{key}_missing')
        if entry.get('surface') != key:
            raise SurfaceResultError(f'surface_{key}_identity_invalid')
        status = entry.get('status')
        if status not in {'estimated', 'held', 'unsupported_installation_state'}:
            raise SurfaceResultError(f'surface_{key}_status_invalid')
        detected = _optional_nonnegative_int(entry.get('detected_surface_pixels'),
                                             f'{key}_detected_surface_pixels')
        values = {field: _optional_nonnegative_int(entry.get(field), f'{key}_{field}')
                  for field in PIXEL_FIELDS}
        known = [value for value in values.values() if value is not None]
        if detected is None and status == 'estimated':
            raise SurfaceResultError(f'{key}_detected_surface_pixels_invalid')
        if len(known) == len(PIXEL_FIELDS):
            if sum(known) != detected:
                raise SurfaceResultError(f'{key}_pixel_sum_mismatch')
        elif status == 'estimated':
            raise SurfaceResultError(f'{key}_pixel_sum_unknown')
        fraction = _optional_number(entry.get('state_classified_fraction_of_detected_surface'),
                                    f'{key}_classified_fraction')
        confidence = _optional_number(entry.get('mean_state_confidence'), f'{key}_confidence')
        installed_fraction = _optional_number(entry.get('installed_fraction'), f'{key}_installed_fraction')
        for name, value in (('classified_fraction', fraction), ('confidence', confidence),
                            ('installed_fraction', installed_fraction)):
            if value is not None and not 0 <= value <= 1:
                raise SurfaceResultError(f'{key}_{name}_range_invalid')
        classified_pixels = values['installed_pixels'] + values['not_installed_pixels'] \
            if values['installed_pixels'] is not None and values['not_installed_pixels'] is not None else None
        expected_classified = classified_pixels / detected if classified_pixels is not None and detected else None
        if fraction is not None and expected_classified is not None and not math.isclose(
                fraction, expected_classified, rel_tol=1e-6, abs_tol=1e-6):
            raise SurfaceResultError(f'{key}_classified_fraction_mismatch')
        if fraction is not None and expected_classified is None:
            raise SurfaceResultError(f'{key}_classified_fraction_mismatch')
        expected_installed = (values['installed_pixels'] / classified_pixels
                              if classified_pixels else None)
        if installed_fraction is not None and expected_installed is not None and not math.isclose(
                installed_fraction, expected_installed, rel_tol=1e-6, abs_tol=1e-6):
            raise SurfaceResultError(f'{key}_installed_fraction_mismatch')
        if installed_fraction is not None and expected_installed is None:
            raise SurfaceResultError(f'{key}_installed_fraction_mismatch')
        measurable = entry.get('state_measurable_pixels')
        if measurable is not None and measurable != classified_pixels:
            raise SurfaceResultError(f'{key}_state_measurable_pixels_mismatch')
        reasons = entry.get('reasons', [])
        if not isinstance(reasons, list) or any(not isinstance(reason, str) for reason in reasons):
            raise SurfaceResultError(f'{key}_reasons_invalid')
        measurement = dict(entry)
        measurement.update({
            'surface_key': f'surface.{key}',
            'measurement_scope': MEASUREMENT_SCOPE,
            'held': status != 'estimated',
        })
        measurements[key] = measurement
    return NormalizedSurfaceResult(
        source_schema_version=raw['schema_version'], candidate_id=candidate_id,
        inference_id=inference_id, source_sha256=source_sha256,
        model_fingerprint=model_fingerprint, raw_result=raw,
        raw_result_bytes=raw_result_bytes, raw_result_sha256=raw_result_sha256,
        surface_measurements=measurements,
        selection_quality=_quality(raw, measurements, photo_bytes),
        artifacts=artifact_list,
    )
