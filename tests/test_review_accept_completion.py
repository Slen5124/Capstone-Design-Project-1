"""Evidence acceptance must not consume the separate completion decision."""
from uuid import uuid4

from test_operating_project_api import api, base, headers, submit


def test_accepted_full_evidence_can_be_completed_once(api):
    client, ids, _, _, _ = api
    submission = submit(client, ids).json()
    root = base(ids) + '/tasks/' + str(ids['task'])
    accepted = client.post(root + '/reviews', json={
        'id': str(uuid4()), 'target_event_id': submission['id'], 'outcome': 'accept',
    }, headers=headers('hq'))
    assert accepted.status_code == 201, accepted.text
    completion = {'id': str(uuid4()), 'target_event_id': submission['id'], 'outcome': 'complete'}
    result = client.post(root + '/reviews', json=completion, headers=headers('hq'))
    assert result.status_code == 201, result.text
    assert result.json()['event_type'] == 'completion_confirm'
    replay = client.post(root + '/reviews', json=completion, headers=headers('hq'))
    assert replay.status_code == 200 and replay.json()['id'] == result.json()['id']
    duplicate = client.post(root + '/reviews', json={**completion, 'id': str(uuid4())}, headers=headers('hq'))
    assert duplicate.status_code == 409
    assert client.get(root, headers=headers('hq')).json()['status'] == 'confirmed'
    events = client.get(root + '/history', headers=headers('hq')).json()['items']
    assert [event['event_type'] for event in events] == ['submission', 'review_accept', 'completion_confirm']


def test_rejected_full_evidence_cannot_be_completed(api):
    client, ids, _, _, _ = api
    submission = submit(client, ids).json()
    root = base(ids) + '/tasks/' + str(ids['task'])
    rejected = client.post(root + '/reviews', json={
        'id': str(uuid4()), 'target_event_id': submission['id'], 'outcome': 'reject', 'body': '사진 보완 필요',
    }, headers=headers('hq'))
    assert rejected.status_code == 201
    result = client.post(root + '/reviews', json={
        'id': str(uuid4()), 'target_event_id': submission['id'], 'outcome': 'complete',
    }, headers=headers('hq'))
    assert result.status_code == 409
