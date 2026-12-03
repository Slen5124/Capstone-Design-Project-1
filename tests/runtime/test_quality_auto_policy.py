from copy import deepcopy

from test_vision_approval_gate import approved_mapping
from project_vision_approval import mapping_allows_auto_finalize, mapping_config_digest


def policy_mapping():
    row = approved_mapping()
    row.update(approval_mode='quality_auto', auto_finalize_enabled=False,
               auto_finalize_config_digest=None, auto_finalize_validation_sha256=None,
               auto_finalize_approved_by=None, auto_finalize_approved_at=None)
    row['policy_authorization'] = {
        'policy_id': 'quality-auto-v1', 'source': 'conversation_user',
        'authorized_at': '2026-12-01T20:00:00+09:00',
        'authorization_sha256': 'd' * 64,
        'config_digest': mapping_config_digest(row),
    }
    return row


def test_quality_auto_policy_allows_user_policy_without_fabricated_accuracy_evidence():
    row = policy_mapping()
    assert mapping_allows_auto_finalize(row) is True
    assert row['auto_finalize_validation_sha256'] is None
    assert row['auto_finalize_approved_by'] is None


def test_quality_auto_policy_is_bound_to_exact_model_targets_and_policy():
    original = policy_mapping()
    for change in ({'model_fingerprint': 'f' * 64}, {'target_map': []},
                   {'quality_policy_version': 'changed'}, {'status': 'draft'}):
        row = deepcopy(original)
        row.update(change)
        assert mapping_allows_auto_finalize(row) is False
    for change in ({'source': 'ingress'}, {'policy_id': 'unknown'},
                   {'authorization_sha256': 'bad'}, {'authorized_at': 'yesterday'},
                   {'authorized_at': '2026-12-01T20:00:00'}):
        row = deepcopy(original)
        row['policy_authorization'].update(change)
        assert mapping_allows_auto_finalize(row) is False


def test_unknown_mode_never_falls_through_to_legacy_accuracy_approval():
    row = approved_mapping()
    row['approval_mode'] = 'typo'
    assert mapping_allows_auto_finalize(row) is False
