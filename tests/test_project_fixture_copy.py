"""Fixture presentation reads must not rewrite genuine text or raw history."""
import copy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import event as sql_event, insert, select, update

from test_operating_project_api import api, base, change, headers, submit

WARNING = '[시연·합성 자료] DEMO / 합성 자료. 수동 현장 보고용 예시이며 실제 시공 증거가 아닙니다.'
BATCH = 'photoreal-20261202'


def test_public_fixture_submission_copy_is_natural_but_raw_history_is_unchanged(api):
    client, ids, engine, tables, _ = api
    result = submit(client, ids, progress_percent=50, body=WARNING)
    assert result.status_code == 201
    event_id = UUID(result.json()['id'])
    url = base(ids) + '/tasks/' + str(ids['task'])
    assert client.get(url, headers=headers('hq')).json()['latest_submission']['body'] == WARNING
    with engine.begin() as connection:
        table = tables['task_events']
        old = dict(connection.execute(select(table).where(table.c.id == event_id)).mappings().one())
        connection.execute(update(table).where(table.c.id == event_id).values(
            details={**old['details'], 'fixture_batch': BATCH}))
        before = dict(connection.execute(select(table).where(table.c.id == event_id)).mappings().one())
    item = client.get(url, headers=headers('hq')).json()['latest_submission']
    assert '벽체 보드 설치' in item['body'] and '50%' in item['body']
    assert 'DEMO' not in item['body'] and '[시연' not in item['body']
    assert item['id'] == str(event_id) and item['details']['fixture_batch'] == BATCH
    with engine.connect() as connection:
        after = dict(connection.execute(select(table).where(table.c.id == event_id)).mappings().one())
    assert after == before and after['body'] == WARNING


def test_public_fixture_request_list_matches_detail_and_batches_origin_lookup(api):
    client, ids, engine, tables, _ = api
    substance = '관통부 사진을 보완하고 검사 기관 재방문에 3일이 필요합니다.'
    reason = '[시연·합성 자료] ' + substance
    tagged = change(client, ids, reason=reason).json()
    genuine_reason = '[시연·합성 자료] 실제 용어인 DEMO 표기는 원문 그대로 둡니다.'
    genuine = change(client, ids, reason=genuine_reason).json()
    with engine.begin() as connection:
        events = tables['task_events']
        opened = dict(connection.execute(select(events).where(
            events.c.request_id == UUID(tagged['id']))).mappings().one())
        connection.execute(update(events).where(events.c.id == opened['id']).values(
            details={**opened['details'], 'fixture_batch': BATCH}))
        # A later fixture-labelled reply must not relabel a genuine request.
        connection.execute(insert(events).values(id=uuid4(), site_id=ids['site'],
            schedule_id=ids['schedule'], task_id=ids['task'], actor_id=ids['field'],
            event_type='message', request_id=UUID(genuine['id']),
            occurred_at=datetime(2025, 2, 20, 10, tzinfo=timezone.utc),
            body='[시연·합성 자료] 답변 기록', details={'fixture_batch': BATCH}))
    lookups = []
    def count_lookup(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT') and 'FROM task_events' in statement:
            lookups.append(statement)
    sql_event.listen(engine, 'before_cursor_execute', count_lookup)
    try:
        response = client.get(base(ids) + '/change-requests', headers=headers('hq'))
    finally:
        sql_event.remove(engine, 'before_cursor_execute', count_lookup)
    assert response.status_code == 200
    listed = {row['id']: row for row in response.json()['items']}
    assert listed[tagged['id']]['reason'] == substance
    assert listed[genuine['id']]['reason'] == genuine_reason
    assert len(lookups) == 1, 'visible request origins must be fetched in one batch'
    detail = client.get(base(ids) + '/change-requests/' + tagged['id'], headers=headers('hq')).json()
    assert detail['reason'] == listed[tagged['id']]['reason']
    assert detail['messages'][0]['body'] == substance
    with engine.connect() as connection:
        requests = tables['change_requests']
        raw = connection.execute(select(requests.c.reason).where(
            requests.c.id == UUID(tagged['id']))).scalar_one()
    assert raw == reason


def test_public_fixture_history_reads_event_rows_once(api):
    client, ids, engine, tables, _ = api
    submit(client, ids, body=WARNING)
    submit(client, ids, progress_percent=50, body=WARNING)
    with engine.begin() as connection:
        events = tables['task_events']
        for row in connection.execute(select(events)).mappings().all():
            connection.execute(update(events).where(events.c.id == row['id']).values(
                details={**row['details'], 'fixture_batch': BATCH}))
    reads = []
    def count_read(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith('SELECT') and 'FROM task_events' in statement:
            reads.append(statement)
    sql_event.listen(engine, 'before_cursor_execute', count_read)
    try:
        response = client.get(base(ids) + '/tasks/' + str(ids['task']) + '/history', headers=headers('hq'))
    finally:
        sql_event.remove(engine, 'before_cursor_execute', count_read)
    assert response.status_code == 200 and response.json()['total'] == 2
    assert len(reads) == 1, 'cosmetic event copy must reuse cached context or use a generic fallback'


def test_fixture_copy_keeps_substance_and_never_mutates_input():
    from project_fixture_copy import event_body, request_reason
    event = {'id': 's1', 'event_type': 'submission', 'body': WARNING,
             'details': {'fixture_batch': BATCH, 'progress_percent': 50}}
    old = copy.deepcopy(event)
    assert '50%' in event_body(event, '천장 배선')
    assert event == old
    reject = {'event_type': 'review_reject',
              'body': '[시연·합성 자료] [시연·합성 자료] 관통부 사진이 가려져 있습니다. 다시 제출해 주세요.',
              'details': {'fixture_batch': BATCH}}
    assert event_body(reject, '천장 배선') == '관통부 사진이 가려져 있습니다. 다시 제출해 주세요.'
    real = {**reject, 'details': {}}
    assert event_body(real, '천장 배선') == real['body']
    assert request_reason(real['body'], '천장 배선', fixture=False) == real['body']
    assert event_body({'event_type': 'message', 'body': None, 'details': {}}, '천장 배선') is None
    midpoint = {**event, 'details': {**event['details'], 'fixture_batch': 'midpoint-20261202'}}
    assert '50%' in event_body(midpoint, '천장 배선')
