"""Surface context is display evidence, never a task observation or progress update."""
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from test_operating_project_api import api, headers
from test_daily_evidence_review import seed, _eligible_surface_quality
from test_surface_daily_api import surface_mapping


def prepare(api):
    surface_mapping(api)
    _, body = seed(api)
    client, ids, engine, tables, _ = api
    quality = _eligible_surface_quality(body['raw_result_sha256'])
    quality['generated_utc'] = '2025-02-20T08:59:55+00:00'
    quality['related_task_context'] = [{
        'task_id': str(ids['task']), 'task_name': 'Finish Walls',
        'surface_type': 'wall', 'mapping_role': 'surface_context',
        'is_task_progress': False,
    }]
    with engine.begin() as connection:
        connection.execute(update(tables['vision_photo_candidates']).where(
            tables['vision_photo_candidates'].c.id == UUID(body['candidate_id'])).values(
                quality_summary=quality, finished_at=client.app.state.project_service.clock()))
    return body, quality


def listing(api):
    client, ids, *_ = api
    response = client.get('/api/v1/sites/brea/daily-records', headers=headers('hq'), params={
        'schedule_id': str(ids['schedule']), 'task_id': str(ids['task']),
        'date_from': '2025-02-20', 'date_to': '2025-02-20',
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_surface_context_task_filter_returns_daily_without_faking_target_or_progress(api):
    _, quality = prepare(api)
    client, ids, engine, tables, _ = api
    with engine.connect() as connection:
        before = dict(connection.execute(select(tables['schedule_tasks'])).mappings().one())
    result = listing(api)
    assert result['total'] == 1
    assert result['items'][0]['daily_record_id'] == str(ids['daily'])
    assert result['items'][0]['targets'] == []
    assert result['items'][0]['analyzed_at'] == quality['generated_utc']
    assert result['items'][0]['related_task_context'][0]['is_task_progress'] is False
    with engine.connect() as connection:
        assert dict(connection.execute(select(tables['schedule_tasks'])).mappings().one()) == before
        assert connection.execute(select(func.count()).select_from(tables['task_observations'])).scalar_one() == 0


@pytest.mark.parametrize('change', ['unrelated_task', 'wrong_surface', 'task_progress',
    'wrong_role', 'foreign_candidate', 'foreign_daily', 'foreign_schedule',
    'unapproved_mapping', 'manual_task'])
def test_surface_context_filter_excludes_unrelated_or_cross_scope_evidence(api, change):
    body, quality = prepare(api)
    _, ids, engine, tables, _ = api
    with engine.begin() as connection:
        if change in {'unrelated_task', 'wrong_surface', 'task_progress', 'wrong_role'}:
            key, value = {
                'unrelated_task': ('task_id', str(uuid4())),
                'wrong_surface': ('surface_type', 'ceiling'),
                'task_progress': ('is_task_progress', True),
                'wrong_role': ('mapping_role', 'fixed_target_roi'),
            }[change]
            quality['related_task_context'][0][key] = value
            connection.execute(update(tables['vision_photo_candidates']).where(
                tables['vision_photo_candidates'].c.id == UUID(body['candidate_id'])).values(
                    quality_summary=quality))
        elif change == 'foreign_candidate':
            connection.execute(update(tables['vision_photo_candidates']).values(site_id=ids['other']))
        elif change == 'foreign_daily':
            connection.execute(update(tables['daily_records']).values(site_id=ids['other']))
        elif change == 'foreign_schedule':
            connection.execute(update(tables['daily_records']).values(schedule_id=uuid4()))
        elif change == 'unapproved_mapping':
            connection.execute(update(tables['vision_location_mappings']).values(status='draft'))
        elif change == 'manual_task':
            connection.execute(update(tables['schedule_tasks']).values(processing_route='manual'))
    assert listing(api)['items'] == []
    assert listing(api)['total'] == 0


def test_surface_context_filter_paginates_after_matching_and_does_not_rescope_tasks(api):
    prepare(api)
    client, ids, *_ = api
    params = {'schedule_id': str(ids['schedule']), 'task_id': str(ids['task']),
              'date_from': '2025-02-20', 'date_to': '2025-02-20', 'offset': 1, 'limit': 1}
    response = client.get('/api/v1/sites/brea/daily-records', params=params, headers=headers('hq'))
    assert response.status_code == 200
    assert response.json()['total'] == 1
    assert response.json()['items'] == []
    response = client.get('/api/v1/sites/other/daily-records', params=params, headers=headers('hq'))
    assert response.status_code == 403
