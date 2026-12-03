"""Deterministic daily photo ranking; installation progress is not a quality score."""
from copy import deepcopy
from datetime import datetime
import math


# Provisional operating thresholds copied from final_model/config.json.
MIN_ROI_PX = 500
MIN_OBSERVED_FRACTION = 0.30
MIN_MEAN_CONFIDENCE = 0.60
QUALITY_LATEST_V2 = 'quality-latest-v2-draft'
V2_MIN_OBSERVED_FRACTION = 0.70
V2_MAX_OCCLUDED_FRACTION = 0.20
V2_MAX_OTHER_OR_INVALID_FRACTION = 0.10
V2_MIN_MEAN_CONFIDENCE = 0.70
V2_MIN_SHARPNESS_SCORE = 100.0
V2_LUMA_RANGE = (40.0, 220.0)
V2_MAX_EXTREME_LUMA_FRACTION = 0.20
_CONTEXT_FIELDS = (
    'site_code', 'location_id', 'observation_date', 'view_key', 'mapping_version',
    'model_fingerprint', 'roi_fingerprint', 'quality_policy_version',
)


def _finite_ratio(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        return None
    return float(value)


def _finite_number(value, minimum, maximum):
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    value = float(value)
    return value if minimum <= value <= maximum else None


def _captured_at(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
        except ValueError as exc:
            raise ValueError('captured_at must be a timezone-aware timestamp') from exc
    else:
        raise ValueError('captured_at must be a timezone-aware timestamp')
    if parsed.utcoffset() is None:
        raise ValueError('captured_at must be a timezone-aware timestamp')
    return parsed


def rank_candidates(candidates, required_targets, policy_version):
    """Rank only comparable candidates and put quality-qualified candidates first.

    The thresholds are provisional. The ranking deliberately ignores installed_ratio
    so a photo cannot win merely because it reports more installed work.
    """
    targets = list(required_targets)
    if not targets or any(not isinstance(x, str) or not x.strip() for x in targets):
        raise ValueError('required_targets must contain nonempty target keys')
    if len(set(targets)) != len(targets):
        raise ValueError('required_targets must be unique')
    if not isinstance(policy_version, str) or not policy_version:
        raise ValueError('policy_version is required')

    rows = list(candidates)
    if not rows:
        return []
    ids = [str(row.get('id', '')) for row in rows]
    if any(not value for value in ids) or len(set(ids)) != len(ids):
        raise ValueError('candidate IDs must be nonempty and unique')

    for row in rows:
        for field in _CONTEXT_FIELDS:
            value = row.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f'{field} fingerprint is required for candidate comparison')

    context = tuple(rows[0].get(field) for field in _CONTEXT_FIELDS)
    if rows[0].get('quality_policy_version') != policy_version:
        raise ValueError('candidate policy version does not match the finalization policy')

    latest_policy = policy_version == QUALITY_LATEST_V2
    ranked = []
    for row in rows:
        if tuple(row.get(field) for field in _CONTEXT_FIELDS) != context:
            raise ValueError('candidates with different site/date/view/mapping/model/ROI policies cannot be compared')
        if row.get('quality_policy_version') != policy_version:
            raise ValueError('candidate policy version does not match the finalization policy')

        captured = _captured_at(row.get('captured_at'))
        measurements = row.get('targets')
        if not isinstance(measurements, list):
            raise ValueError('candidate targets must be a list')
        by_key = {}
        for item in measurements:
            key = item.get('target_key') if isinstance(item, dict) else None
            if not isinstance(key, str) or key in by_key:
                raise ValueError('candidate target keys must be unique strings')
            if key not in targets:
                raise ValueError('candidate contains a target outside the approved target set')
            by_key[key] = item

        usable_count = 0
        observed_values, occlusion_values, confidence_values = [], [], []
        target_failures = []
        ranked_targets = []
        for key in targets:
            item = by_key.get(key)
            if item is None:
                observed_values.append(0.0)
                occlusion_values.append(1.0)
                confidence_values.append(0.0)
                continue
            roi_px = item.get('roi_px')
            observed = _finite_ratio(item.get('observed_fraction'))
            confidence = _finite_ratio(item.get('mean_confidence'))
            occluded = item.get('occluded_px')
            other_surface = item.get('other_surface_px', 0)
            invalid = item.get('invalid_px', 0)
            roi_valid = type(roi_px) is int and roi_px > 0
            occlusion_valid = (roi_valid and type(occluded) is int and
                               0 <= occluded <= roi_px)
            segment_counts_valid = (roi_valid and
                all(type(value) is int and 0 <= value <= roi_px
                    for value in (item.get('installed_px'), item.get('not_installed_px'),
                                  occluded, item.get('not_target_px', 0), other_surface, invalid)) and
                item.get('installed_px', 0) + item.get('not_installed_px', 0) + occluded +
                item.get('not_target_px', 0) + other_surface + invalid == roi_px)
            observed_values.append(observed if observed is not None else 0.0)
            occlusion_values.append(occluded / roi_px if occlusion_valid else 1.0)
            confidence_values.append(confidence if confidence is not None else 0.0)
            if latest_policy:
                sharpness = _finite_number(item.get('sharpness_score'), 0, 1_000_000_000)
                mean_luma = _finite_number(item.get('mean_luma'), 0, 255)
                extreme_luma = _finite_ratio(item.get('extreme_luma_fraction'))
                other_or_invalid_fraction = ((other_surface + invalid) / roi_px
                                             if segment_counts_valid else 1.0)
                checks = {
                    'view_unconfirmed': row.get('view_confirmed') is True,
                    'roi_unconfirmed': item.get('roi_confirmed') is True,
                    'roi_too_small': roi_valid and roi_px >= MIN_ROI_PX,
                    'invalid_pixel_counts': segment_counts_valid,
                    'insufficient_observation': observed is not None and observed >= V2_MIN_OBSERVED_FRACTION,
                    'excessive_occlusion': occlusion_valid and occluded / roi_px <= V2_MAX_OCCLUDED_FRACTION,
                    'other_surface_or_invalid': other_or_invalid_fraction <= V2_MAX_OTHER_OR_INVALID_FRACTION,
                    'low_confidence': confidence is not None and confidence >= V2_MIN_MEAN_CONFIDENCE,
                    'blurred': sharpness is not None and sharpness >= V2_MIN_SHARPNESS_SCORE,
                    'lighting_out_of_range': mean_luma is not None and V2_LUMA_RANGE[0] <= mean_luma <= V2_LUMA_RANGE[1],
                    'extreme_lighting': extreme_luma is not None and extreme_luma <= V2_MAX_EXTREME_LUMA_FRACTION,
                    'review_required': item.get('review_required') is False,
                }
                target_passes = all(checks.values())
                current_failures = [key for key, passed in checks.items() if not passed]
                target_failures.extend(f'{key}:{item["target_key"]}' for key in current_failures)
            else:
                target_passes = (
                    row.get('view_confirmed') is True and item.get('roi_confirmed') is True and
                    roi_valid and roi_px >= MIN_ROI_PX and observed is not None and
                    observed >= MIN_OBSERVED_FRACTION and confidence is not None and
                    confidence >= MIN_MEAN_CONFIDENCE and occlusion_valid
                )
                current_failures = [] if target_passes else ['quality_threshold_not_met']
            if target_passes:
                usable_count += 1
            target_result = deepcopy(item)
            target_result.update(
                quality_pass=target_passes,
                hold_reason=None if target_passes else ';'.join(current_failures),
            )
            ranked_targets.append(target_result)

        metrics = {
            'usable_target_count': usable_count,
            'minimum_observed_fraction': min(observed_values),
            'maximum_occlusion_fraction': max(occlusion_values),
            'minimum_mean_confidence': min(confidence_values),
            'minimum_sharpness_score': min(
                (_finite_number(item.get('sharpness_score'), 0, 1_000_000_000) or 0.0
                 for item in measurements if isinstance(item, dict)), default=0.0),
        }
        eligible = (usable_count == len(targets)) if latest_policy else usable_count > 0
        result = deepcopy(row)
        result.update(
            rank_metrics=metrics,
            targets=ranked_targets,
            eligible=eligible,
            selection_reason=('quality_thresholds_passed' if eligible else
                              ';'.join(sorted(set(target_failures)))[:256] if latest_policy else
                              'no_target_passes_quality_thresholds'),
        )
        ranked.append((result, captured, str(row['id'])))

    if latest_policy:
        ranked.sort(key=lambda item: (not item[0]['eligible'], -item[1].timestamp(), item[2]))
    else:
        ranked.sort(key=lambda item: (
            -item[0]['rank_metrics']['usable_target_count'],
            -item[0]['rank_metrics']['minimum_observed_fraction'],
            item[0]['rank_metrics']['maximum_occlusion_fraction'],
            -item[0]['rank_metrics']['minimum_mean_confidence'],
            -item[1].timestamp(),
            item[2],
        ))
    for rank, (row, _, _) in enumerate(ranked, start=1):
        row['rank'] = rank
    return [row for row, _, _ in ranked]
