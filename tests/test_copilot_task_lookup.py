import json
import os
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest

from copilot_intent import QueryPlan, QuestionPlan
from copilot_request import add_task_choices
from aloha_fixture import Fixture


@pytest.fixture
def app():
    with patch.dict(os.environ, {'ALO_ENABLE_COPILOT':'1', 'ALO_COPILOT_REQUEST_CONTRACT': '1',
                                'ALO_COPILOT_GROUNDED_FOLLOWUPS': '0',
                                'ALO_COPILOT_SEMANTIC_SEARCH': '0',
                                'ALO_COPILOT_LEXICAL_BACKEND': 'sqlite'}):
        fixture = Fixture()
        try:
            yield fixture
        finally:
            fixture.close()


def ask(app, message, query, *, lookup=None, language='ko', week=None):
    plan = QuestionPlan(language=language, queries=[query])
    with patch('copilot_request.resolve_request', return_value=(plan, {})), \
         patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
         patch('project_copilot.call_qwen', return_value={'content': json.dumps(lookup)} if lookup else {}) as match:
        response = app.request('POST', app.base+'/copilot/ask', {
            'message': message, 'week_start': str(week or app.start),
        })
    assert response.status_code == 200, response.text
    return response.json(), match.call_count


@pytest.mark.parametrize('message, operation, purpose, language', [
    ('벽 시공 진행률 좀 알려줘.', 'progress', 'read_task_record', 'ko'),
    ('What is the task ID for the wall work?', 'clarify', 'identify_task', 'en'),
])
def test_ambiguous_question_lists_only_catalog_tasks(app, message, operation, purpose, language):
    query = QueryPlan(operation=operation, bindings_resolved=True,
                      needs='week' if purpose == 'identify_task' else 'scope')
    if operation == 'clarify':
        query.task = '4'
    result, calls = ask(app, message, query,
                        lookup={'purpose': purpose, 'surfaces': ['wall'], 'candidate_ids': ['4', '9999', '1', '2']},
                        language=language)
    assert calls == 1
    assert 'In-Wall Inspection (ID 4)' in result['answer']
    assert 'Drywall installation (ID 1)' in result['answer']
    assert '9999' not in result['answer']
    assert 'Floor installation' not in result['answer']
    assert result['sources'] == ['Current schedule' if language == 'en' else '현재 공정표']


def test_real_missing_period_is_kept_for_progress(app):
    result, calls = ask(app, '어떤 주차끼리 비교할까?',
                        QueryPlan(operation='clarify', needs='week', bindings_resolved=True),
                        lookup={'purpose':'read_task_record', 'surfaces':['wall'], 'candidate_ids':['1']})
    assert calls == 1
    assert '어느 주차를 확인할까요?' in result['answer']


def test_new_description_is_checked_before_using_an_inherited_task():
    rows = [{'source_task_id': key, 'task_name': title, 'start': None, 'finish': None}
            for key, title in [('1', 'Door hardware'), ('2', 'Door frames')]]
    analysis = {'binding_audit': {'resolved': {'queries': [{'task_ref': 'context'}]}}}
    question = '문 설치 진행률은?'
    plan = QuestionPlan(queries=[QueryPlan(operation='progress', task='1', weeks=[2])])
    def classify(messages, schema):
        assert messages[-1]['content'] == question
        return {'content': json.dumps({'purpose':'read_task_record', 'surfaces':[], 'candidate_ids':['1','2']})}
    actual = add_task_choices(plan, question, analysis, rows, classify).queries[0]
    assert (actual.operation, actual.task, actual.candidate_task_ids, actual.weeks) == ('clarify', None, ['1','2'], [2])

    inherited = QuestionPlan(queries=[QueryPlan(operation='progress', task='1', weeks=[3])])
    actual = add_task_choices(inherited, '그럼 3주차는?', analysis, rows, lambda *_: {
        'content': '{"purpose":"other","surfaces":[],"candidate_ids":[]}'
    }).queries[0]
    assert (actual.operation, actual.task, actual.weeks) == ('progress', '1', [3])


def test_known_task_identity_is_verified_without_replacing_the_task(app):
    result, calls = ask(app, 'What is the ID for Drywall installation?',
                        QueryPlan(operation='task_status', task='1', semantic_target='task_identity',
                                  bindings_resolved=True), language='en',
                        lookup={'purpose':'identify_task', 'surfaces':['wall'], 'candidate_ids':['1']})
    assert result['answer'] == 'In the current schedule, the task ID for Drywall installation is 1.'
    assert calls == 1


def test_task_id_in_input_cannot_replace_a_requested_progress_reading(app):
    app.submit(progress=100)
    result, calls = ask(app, '1주차에 4번 작업이 얼마나 진행됐어?',
                        QueryPlan(operation='task_status', task='4', semantic_target='task_identity',
                                  bindings_resolved=True),
                        lookup={'purpose':'read_task_record', 'record_answer':'recorded_progress',
                                'surfaces':[], 'candidate_ids':['4']})
    assert calls == 1
    assert '1주차' in result['answer'] and '100%' in result['answer']
    assert '현장 관리자가 보고한' in result['answer']


def test_other_site_or_mutation_does_not_trigger_task_discovery():
    rows = [{'source_task_id':'4', 'task_name':'Sample', 'start':None, 'finish':None}]
    def forbidden(*_):
        pytest.fail('An out of scope request sent to task discovery')
    for operation, analysis in [('clarify', {'understanding':{'site':'other'}}), ('write_redirect', {})]:
        plan = QuestionPlan(queries=[QueryPlan(operation=operation)])
        assert add_task_choices(plan, 'Please remove the task.', analysis, rows, forbidden) is plan


def test_explicit_missing_task_id_is_reported_without_substituting_another_task(app):
    result, calls = ask(app, '작업 ID 999의 진행률은?',
                        QueryPlan(operation='progress', task='999', bindings_resolved=True))
    assert '현재 매장의 공정표에서 해당 작업을 찾을 수 없습니다' in result['answer']
    assert calls == 0


def test_missing_week_uses_last_same_task_submission_with_actual_source(app):
    app.submit(progress=100)
    app.add('task_events', id=uuid4(), site_id=app.site, schedule_id=app.schedule, task_id=app.tasks['manager'],
            actor_id=app.field, event_type='submission', occurred_at=app.now, body='Future fixture',
            details={'captured_at': '2025-03-12T12:00:00-07:00', 'progress_percent': 14, 'attempt': 2})
    week = app.start + timedelta(days=7)
    result, calls = ask(app, '2주차 4번 작업의 진행률은?',
                        QueryPlan(operation='progress', task='4', weeks=[2], progress_source='manager',
                                  bindings_resolved=True), week=week)
    assert calls == 0
    assert '2주차' in result['answer']
    assert '1주차' in result['answer']
    assert '100%' in result['answer']
    assert '2025-02-21' in result['answer']
    assert '현장 관리자 제출' in result['answer']
    assert '14%' not in result['answer']
    records = [source for source in result['source_records'] if source['type'] == 'manager_submission']
    assert [(source['task_id'], source['week_start']) for source in records] == [(str(app.tasks['manager']), str(app.start))]


def test_ai_falls_back_only_to_available_ai_reading_for_similar_task(app):
    app.submit(progress=100)
    oid = app.observe('wall', index=2, value=.58)
    app.observe('floor', index=3, value=.92)
    result, _ = ask(app, 'Week two AI installation progress for task 1?',
                    QueryPlan(operation='progress', task='1', weeks=[2], progress_source='ai',
                              bindings_resolved=True), language='en')
    assert '58%' in result['answer']
    assert '2025-02-19' in result['answer']
    assert 'AI observation' in result['answer']
    assert '100%' not in result['answer'] and '92%' not in result['answer']
    sources = [source['record_id'] for source in result['source_records'] if source['type'] == 'ai_observation']
    assert sources == [str(oid)]


def test_available_week_value_skips_prior_fallback(app):
    app.submit(progress=75)
    result, _ = ask(app, '작업 4의 이번 주 진행률은?',
                    QueryPlan(operation='progress', task='4', weeks=[1], bindings_resolved=True))
    assert '75%' in result['answer']
    assert '마지막으로 확인된 수치' not in result['answer']
