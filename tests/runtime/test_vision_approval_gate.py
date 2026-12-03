import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/runtime_api'))

from project_vision_approval import mapping_config_digest, mapping_allows_auto_finalize


def approved_mapping():
    row = {
        'id': '8ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'status': 'approved',
        'location_id': '4ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'schedule_id': '5ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'model_version_id': '6ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'view_key': 'front-wall',
        'mapping_version': 'mapping-v1',
        'model_fingerprint': 'a' * 64,
        'roi_fingerprint': 'b' * 64,
        'quality_policy_version': 'quality-latest-v2-draft',
        'target_map': [{'target_key': 'wall-board-1', 'task_id': '2ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
                        'surface': 'wall', 'roi': {'x': 0.1, 'y': 0.2, 'width': 0.5, 'height': 0.6}}],
        'auto_finalize_enabled': True,
        'auto_finalize_validation_sha256': 'c' * 64,
        'auto_finalize_approved_by': '3ac5dd0f-8e9b-4a32-9e69-8618b9081ba7',
        'auto_finalize_approved_at': '2026-11-30T12:00:00+00:00',
    }
    row['auto_finalize_config_digest'] = mapping_config_digest(row)
    return row


def test_auto_finalize_requires_explicit_validation_evidence_and_matching_config():
    row = approved_mapping()
    assert mapping_allows_auto_finalize(row) is True

    row['target_map'][0]['roi']['x'] = 0.11
    assert mapping_allows_auto_finalize(row) is False


def test_auto_finalize_is_off_by_default_and_requires_audit_evidence():
    row = approved_mapping()
    row['auto_finalize_enabled'] = False
    assert mapping_allows_auto_finalize(row) is False

    row['auto_finalize_enabled'] = True
    row['auto_finalize_validation_sha256'] = None
    assert mapping_allows_auto_finalize(row) is False
