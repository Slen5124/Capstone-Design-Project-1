import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))

from project_vision_selection import rank_candidates


def candidate(candidate_id, observed, occluded, confidence, installed_ratio, captured_at,
              *, sharpness=150.0, mean_luma=120.0, extreme_luma_fraction=0.0,
              other_surface_px=50, invalid_px=0, policy='ranking-v1'):
    observed_px = round(observed * 1000)
    installed_px = round(installed_ratio * observed_px)
    not_installed_px = observed_px - installed_px
    return {
        "id": candidate_id,
        "captured_at": captured_at,
        "site_code": "brea",
        "location_id": "loc-1",
        "observation_date": "2025-02-20",
        "view_key": "front-wall",
        "mapping_version": "mapping-v1",
        "model_fingerprint": "model-sha",
        "roi_fingerprint": "roi-sha",
        "quality_policy_version": policy,
        "view_confirmed": True,
        "targets": [{
            "target_key": "wall-board-1",
            "roi_px": 1000,
            "installed_px": installed_px,
            "not_installed_px": not_installed_px,
            "observed_fraction": observed,
            "occluded_px": occluded,
            "not_target_px": 1000 - observed_px - occluded - other_surface_px - invalid_px,
            "mean_confidence": confidence,
            "installed_ratio": installed_ratio,
            "roi_confirmed": True,
            "sharpness_score": sharpness,
            "mean_luma": mean_luma,
            "extreme_luma_fraction": extreme_luma_fraction,
            "other_surface_px": other_surface_px,
            "invalid_px": invalid_px,
            "review_required": False,
        }],
    }


def test_candidate_quality_wins_over_installed_ratio():
    blurry_high_install = candidate(
        "candidate-a", 0.65, 320, 0.62, 0.95, "2025-02-20T08:00:00-08:00"
    )
    clear_lower_install = candidate(
        "candidate-b", 0.92, 50, 0.91, 0.60, "2025-02-20T09:00:00-08:00"
    )

    ranked = rank_candidates(
        [blurry_high_install, clear_lower_install],
        required_targets=["wall-board-1"],
        policy_version="ranking-v1",
    )

    assert ranked[0]["id"] == "candidate-b"


def test_candidate_without_mapping_fingerprint_is_rejected():
    item = candidate(
        "candidate-a", 0.90, 50, 0.91, 0.60, "2025-02-20T09:00:00-08:00"
    )
    item["roi_fingerprint"] = ""

    try:
        rank_candidates([item], required_targets=["wall-board-1"], policy_version="ranking-v1")
    except ValueError as exc:
        assert "fingerprint" in str(exc)
    else:
        raise AssertionError("candidate without an approved ROI fingerprint was accepted")


def test_equal_quality_candidates_have_stable_id_tiebreak_and_accept_db_datetime():
    first = candidate("candidate-b", 0.8, 100, 0.8, 0.4, "2025-02-20T09:00:00-08:00")
    second = candidate("candidate-a", 0.8, 100, 0.8, 0.9, "2025-02-20T09:00:00-08:00")
    first['captured_at'] = datetime(2025, 2, 20, 17, tzinfo=timezone.utc)
    second['captured_at'] = datetime(2025, 2, 20, 17, tzinfo=timezone.utc)

    ranked = rank_candidates([first, second], ['wall-board-1'], 'ranking-v1')

    assert [row['id'] for row in ranked] == ['candidate-a', 'candidate-b']


def test_context_mismatch_and_all_held_are_not_selected():
    first = candidate("candidate-a", 0.1, 800, 0.2, 0.9, "2025-02-20T09:00:00-08:00")
    second = candidate("candidate-b", 0.9, 50, 0.9, 0.4, "2025-02-20T10:00:00-08:00")
    second['roi_fingerprint'] = 'different-roi'
    try:
        rank_candidates([first, second], ['wall-board-1'], 'ranking-v1')
    except ValueError as exc:
        assert 'different' in str(exc)
    else:
        raise AssertionError('candidates with different ROI mapping were compared')

    held = rank_candidates([first], ['wall-board-1'], 'ranking-v1')
    assert held[0]['eligible'] is False
    assert held[0]['selection_reason'] == 'no_target_passes_quality_thresholds'


def test_latest_photo_wins_among_candidates_that_pass_every_quality_threshold():
    older = candidate(
        'candidate-a', 0.95, 50, 0.95, 0.2, '2025-02-20T08:00:00-08:00',
        sharpness=250.0, other_surface_px=0, policy='quality-latest-v2-draft',
    )
    newer = candidate(
        'candidate-b', 0.75, 180, 0.72, 0.9, '2025-02-20T09:00:00-08:00',
        sharpness=105.0, policy='quality-latest-v2-draft',
    )
    latest_but_blurry = candidate(
        'candidate-c', 0.95, 20, 0.95, 0.2, '2025-02-20T10:00:00-08:00',
        sharpness=99.0, other_surface_px=0, policy='quality-latest-v2-draft',
    )

    ranked = rank_candidates(
        [older, newer, latest_but_blurry], ['wall-board-1'], 'quality-latest-v2-draft'
    )

    assert [row['id'] for row in ranked] == ['candidate-b', 'candidate-a', 'candidate-c']
    assert [row['eligible'] for row in ranked] == [True, True, False]
