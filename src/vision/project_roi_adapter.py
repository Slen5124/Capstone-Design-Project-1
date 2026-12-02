"""Convert final DINOv2/UPerNet masks into the backend's six-way ROI contract."""
from __future__ import annotations

import math
from numbers import Real

import numpy as np
from PIL import Image, ImageDraw

from vision_quality_policy import (
    MIN_ROI_PX, V2_MIN_OBSERVED_FRACTION, V2_MAX_OCCLUDED_FRACTION,
    V2_MAX_OTHER_OR_INVALID_FRACTION, V2_MIN_MEAN_CONFIDENCE,
    V2_MIN_SHARPNESS_SCORE, V2_LUMA_RANGE, V2_MAX_EXTREME_LUMA_FRACTION,
)


SURFACE_SEMANTIC_IDS = {'wall': {0, 3}, 'floor': {1}, 'ceiling': {2}}
SURFACE_STATE_IDS = {'wall': (0, 1), 'ceiling': (2, 3), 'floor': (4, 5)}
OCCLUDED_STATE_ID = 6
NOT_TARGET_STATE_ID = 7


def _ring(points, width, height):
    if not isinstance(points, list) or len(points) < 3:
        raise ValueError('ROI polygons need at least three original-image points.')
    normalized = []
    for point in points:
        if (not isinstance(point, (list, tuple)) or len(point) != 2 or
                any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v)
                    for v in point)):
            raise ValueError('ROI points must be finite [x, y] pairs.')
        x, y = map(float, point)
        if not 0 <= x < width or not 0 <= y < height:
            raise ValueError('ROI point lies outside the registered original image.')
        normalized.append((x, y))
    return normalized


def _roi_mask(roi, image_size):
    width, height = image_size
    if not isinstance(roi, dict) or roi.get('coordinate_space') != 'original':
        raise ValueError('ROI coordinate_space must explicitly be original.')
    if roi.get('source_wh') != [width, height]:
        raise ValueError('Photo dimensions differ from the registered ROI source_wh.')
    polygons = roi.get('polygons')
    if not isinstance(polygons, list) or not polygons:
        raise ValueError('ROI requires at least one confirmed polygon.')
    image = Image.new('L', (width, height), 0)
    draw = ImageDraw.Draw(image)
    for polygon in polygons:
        if not isinstance(polygon, dict):
            raise ValueError('ROI polygon entry is malformed.')
        exterior = _ring(polygon.get('exterior'), width, height)
        draw.polygon(exterior, outline=1, fill=1)
        holes = polygon.get('holes', [])
        if not isinstance(holes, list):
            raise ValueError('ROI polygon holes must be a list.')
        for hole in holes:
            draw.polygon(_ring(hole, width, height), outline=0, fill=0)
    exclusions = roi.get('exclusions', [])
    if not isinstance(exclusions, list):
        raise ValueError('ROI exclusions must be a list.')
    for exclusion in exclusions:
        if not isinstance(exclusion, dict):
            raise ValueError('ROI exclusion entry is malformed.')
        draw.polygon(_ring(exclusion.get('points'), width, height), outline=0, fill=0)
    return np.asarray(image, dtype=np.uint8).astype(bool)


def transform_target_rois(target_map, image_size, transform, apply_mask):
    """Rasterize disjoint, human-confirmed original-space ROIs; apply model geometry."""
    if not isinstance(target_map, list) or not 1 <= len(target_map) <= 100:
        raise ValueError('Approved target map must contain 1 to 100 targets.')
    original, transformed = {}, {}
    occupied = None
    for target in target_map:
        if not isinstance(target, dict):
            raise ValueError('Approved target entry is malformed.')
        key = target.get('target_key')
        if not isinstance(key, str) or not key or key in original:
            raise ValueError('Approved target keys must be nonempty and unique.')
        if target.get('surface_type') not in SURFACE_STATE_IDS:
            raise ValueError(f'Target {key} needs a wall, ceiling, or floor surface_type.')
        if target.get('roi_confirmed') is not True:
            raise ValueError(f'Target {key} ROI is not explicitly confirmed.')
        source_mask = _roi_mask(target.get('roi'), image_size)
        if not source_mask.any():
            raise ValueError(f'Target {key} ROI is empty.')
        model_mask = np.asarray(apply_mask(source_mask.astype(np.uint8), transform, 0)).astype(bool)
        if model_mask.ndim != 2 or not model_mask.any():
            raise ValueError(f'Target {key} ROI became empty after model transformation.')
        if occupied is not None and occupied.shape != model_mask.shape:
            raise ValueError('Transformed target ROIs use different model canvases.')
        if occupied is not None and np.any(occupied & model_mask):
            raise ValueError('Approved target ROIs overlap after model transformation.')
        occupied = model_mask.copy() if occupied is None else occupied | model_mask
        original[key], transformed[key] = source_mask, model_mask
    return {key: (original[key], transformed[key]) for key in original}


def _quality_metrics(rgb, original_roi, installed_px, not_installed_px,
                     occluded_px, other_surface_px, invalid_px, roi_px, mean_confidence):
    original_roi = np.asarray(original_roi, dtype=bool)
    pixels = int(original_roi.sum())
    if rgb.ndim != 3 or rgb.shape[:2] != original_roi.shape or rgb.shape[2] != 3 or pixels == 0:
        raise ValueError('Original photo and ROI dimensions do not match.')
    gray = np.asarray(rgb, dtype=np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    mean_luma = float(gray[original_roi].mean())
    extreme_luma_fraction = float(np.mean((gray[original_roi] <= 16) | (gray[original_roi] >= 245)))
    padded = np.pad(gray, 1, mode='edge')
    laplacian = (4 * padded[1:-1, 1:-1] - padded[:-2, 1:-1] - padded[2:, 1:-1]
                 - padded[1:-1, :-2] - padded[1:-1, 2:])
    sharpness_score = float(np.var(laplacian[original_roi], dtype=np.float64))
    observed_fraction = (installed_px + not_installed_px) / roi_px if roi_px else 0.0
    occlusion_fraction = occluded_px / roi_px if roi_px else 1.0
    other_invalid_fraction = (other_surface_px + invalid_px) / roi_px if roi_px else 1.0
    checks = (
        roi_px >= MIN_ROI_PX,
        observed_fraction >= V2_MIN_OBSERVED_FRACTION,
        occlusion_fraction <= V2_MAX_OCCLUDED_FRACTION,
        other_invalid_fraction <= V2_MAX_OTHER_OR_INVALID_FRACTION,
        mean_confidence >= V2_MIN_MEAN_CONFIDENCE,
        sharpness_score >= V2_MIN_SHARPNESS_SCORE,
        V2_LUMA_RANGE[0] <= mean_luma <= V2_LUMA_RANGE[1],
        extreme_luma_fraction <= V2_MAX_EXTREME_LUMA_FRACTION,
    )
    return {
        'observed_fraction': observed_fraction,
        'mean_confidence': float(mean_confidence),
        'sharpness_score': sharpness_score,
        'mean_luma': mean_luma,
        'extreme_luma_fraction': extreme_luma_fraction,
        'review_required': not all(checks),
    }


def measure_target(target, original_roi, model_roi, semantic, state, confidence,
                   content_mask, rgb):
    """Produce a lossless six-way pixel partition and bounded image-quality metrics."""
    model_roi = np.asarray(model_roi, dtype=bool)
    semantic = np.asarray(semantic)
    state = np.asarray(state)
    confidence = np.asarray(confidence, dtype=np.float32)
    content_mask = np.asarray(content_mask, dtype=bool)
    if (model_roi.ndim != 2 or semantic.shape != model_roi.shape or state.shape != model_roi.shape or
            confidence.shape != model_roi.shape or content_mask.shape != model_roi.shape):
        raise ValueError('Model mask and confidence arrays must share the ROI canvas.')
    surface = target.get('surface_type')
    if surface not in SURFACE_STATE_IDS:
        raise ValueError('Unsupported target surface.')
    not_id, installed_id = SURFACE_STATE_IDS[surface]
    all_surface_semantics = set().union(*SURFACE_SEMANTIC_IDS.values())
    all_surface_states = {value for ids in SURFACE_STATE_IDS.values() for value in ids}
    sem_valid = np.isin(semantic, range(8))
    state_valid = np.isin(state, range(8))
    conf_valid = np.isfinite(confidence) & (confidence >= 0) & (confidence <= 1)
    valid = model_roi & content_mask & sem_valid & state_valid & conf_valid
    own_semantic = np.isin(semantic, tuple(SURFACE_SEMANTIC_IDS[surface]))
    other_semantic = np.isin(semantic, tuple(all_surface_semantics - SURFACE_SEMANTIC_IDS[surface]))
    other_state = np.isin(state, tuple(all_surface_states - set(SURFACE_STATE_IDS[surface])))

    other = valid & (other_semantic | other_state)
    remaining = valid & ~other
    occluded = remaining & (state == OCCLUDED_STATE_ID)
    remaining &= ~occluded
    installed = remaining & own_semantic & (state == installed_id)
    not_installed = remaining & own_semantic & (state == not_id)
    not_target = remaining & (state == NOT_TARGET_STATE_ID)
    assigned = other | occluded | installed | not_installed | not_target
    invalid = model_roi & ~assigned
    roi_px = int(model_roi.sum())
    installed_px = int(installed.sum())
    not_installed_px = int(not_installed.sum())
    occluded_px = int(occluded.sum())
    not_target_px = int(not_target.sum())
    other_surface_px = int(other.sum())
    invalid_px = int(invalid.sum())
    if sum((installed_px, not_installed_px, occluded_px, not_target_px,
            other_surface_px, invalid_px)) != roi_px:
        raise AssertionError('Six-way prediction pixel counts do not partition the target ROI.')
    classified = installed | not_installed
    mean_confidence = float(confidence[classified].mean()) if classified.any() else 0.0
    result = {
        'target_key': target['target_key'],
        'roi_px': roi_px,
        'installed_px': installed_px,
        'not_installed_px': not_installed_px,
        'occluded_px': occluded_px,
        'not_target_px': not_target_px,
        'other_surface_px': other_surface_px,
        'invalid_px': invalid_px,
        'installed_ratio': (installed_px / (installed_px + not_installed_px)
                            if installed_px + not_installed_px else None),
    }
    result.update(_quality_metrics(rgb, original_roi, installed_px, not_installed_px,
                                   occluded_px, other_surface_px, invalid_px, roi_px,
                                   mean_confidence))
    return result
