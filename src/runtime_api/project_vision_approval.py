"""Accuracy-evidence gate for official daily vision writes."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import re
from uuid import UUID


_SHA256 = re.compile(r'^[0-9a-f]{64}$')


def mapping_config_digest(mapping) -> str:
    """Bind a validation approval to the exact model, ROI, policy and target map."""
    value = {
        'mapping_id': str(mapping['id']),
        'mapping_version': mapping['mapping_version'],
        'view_key': mapping['view_key'],
        'location_id': str(mapping['location_id']),
        'schedule_id': str(mapping['schedule_id']),
        'model_version_id': str(mapping['model_version_id']),
        'model_fingerprint': mapping['model_fingerprint'],
        'roi_fingerprint': mapping['roi_fingerprint'],
        'quality_policy_version': mapping['quality_policy_version'],
        'target_map': mapping['target_map'],
    }
    if mapping.get('approval_mode') == 'quality_auto':
        value.update(approval_mode='quality_auto', policy_id='quality-auto-v1')
    encoded = json.dumps(value, sort_keys=True, separators=(',', ':'),
                         ensure_ascii=False, allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def mapping_allows_auto_finalize(mapping) -> bool:
    """Allow exact user policy or legacy accuracy evidence, without mixing them."""
    if not mapping or mapping.get('status') != 'approved':
        return False
    mode = mapping.get('approval_mode') or 'manual_validation'
    if mode == 'quality_auto':
        policy = mapping.get('policy_authorization')
        if not isinstance(policy, dict):
            return False
        if (policy.get('policy_id') != 'quality-auto-v1' or
                policy.get('source') != 'conversation_user' or
                not _SHA256.fullmatch(str(policy.get('authorization_sha256') or ''))):
            return False
        try:
            approved_at = datetime.fromisoformat(policy['authorized_at'])
            return (approved_at.utcoffset() is not None and
                    policy.get('config_digest') == mapping_config_digest(mapping))
        except (KeyError, TypeError, ValueError):
            return False
    if mode != 'manual_validation':
        return False
    if mapping.get('auto_finalize_enabled') is not True:
        return False
    if not _SHA256.fullmatch(str(mapping.get('auto_finalize_validation_sha256') or '')):
        return False
    if not _SHA256.fullmatch(str(mapping.get('auto_finalize_config_digest') or '')):
        return False
    try:
        UUID(str(mapping.get('auto_finalize_approved_by')))
    except (TypeError, ValueError, AttributeError):
        return False
    approved_at = mapping.get('auto_finalize_approved_at')
    if not isinstance(approved_at, (datetime, str)) or not approved_at:
        return False
    try:
        expected = mapping_config_digest(mapping)
    except (KeyError, TypeError, ValueError):
        return False
    return mapping['auto_finalize_config_digest'] == expected
