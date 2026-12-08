import json
import os
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest

from copilot_intent import QueryPlan, QuestionPlan
from copilot_request import add_task_choices, confirmed_task_selection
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


def fit(task_id, target, activity, *, target_fit='same_target', activity_fit='same_activity',
        work_role='build_or_finish_component'):
    return {'task_id':task_id, 'target_quote':target, 'activity_quote':activity,
            'target_fit':target_fit, 'activity_fit':activity_fit,'work_role':work_role}


def fit_review(messages, submitted, scope='specific_operation', requested_role='unspecified'):
    assessed = {row['task_id']:row for row in submitted}
    for row in json.loads(messages[1]['content'])['tasks']:
        assessed.setdefault(row['id'],fit(row['id'],'','',target_fit='unknown',activity_fit='unknown',work_role='other'))
    return {'work_scope':scope,'requested_role':requested_role,'candidates':list(assessed.values())}


WORK_UNSPECIFIED = {'role':'unspecified','scope':'unspecified','activity_quote':''}
COMPONENT_INSTALLATION = {'role':'build_or_finish_component','scope':'whole_component_construction','activity_quote':'설치'}


def ask(app, message, query, *, lookup=None, review=(), language='ko', week=None):
    plan = QuestionPlan(language=language, queries=[query])
    def classify(_config, messages, tools):
        schema = tools[0]['function']['parameters']['title']
        if schema == 'TaskFitReview':
            reply = fit_review(messages,review)
        else:
            reply = WORK_UNSPECIFIED if schema == 'RequestedWork' else lookup
        return {'content':json.dumps(reply)} if reply else {}
    with patch('copilot_request.resolve_request', return_value=(plan, {})), \
         patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
         patch('project_copilot.call_qwen', side_effect=classify) as match:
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
                        review=[fit('4','In-Wall','Inspection',activity_fit='unspecified' if purpose == 'identify_task' else 'different'),
                                fit('9999','Wall','Installation'), fit('1','Drywall','installation'),
                                fit('2','Floor','installation',target_fit='different')],
                        language=language)
    assert calls == 4
    assert ('In-Wall Inspection (ID 4)' in result['answer']) == (purpose == 'identify_task')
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
        if schema['title'] == 'RequestedWork':
            return {'content':json.dumps(WORK_UNSPECIFIED)}
        if schema['title'] == 'TaskFitReview':
            return {'content':json.dumps(fit_review(messages,[fit('1','Door','hardware'),fit('2','Door','frames')]))}
        return {'content': json.dumps({'purpose':'read_task_record', 'surfaces':[], 'candidate_ids':['1','2']})}
    actual = add_task_choices(plan, question, analysis, rows, classify).queries[0]
    assert (actual.operation, actual.task, actual.candidate_task_ids, actual.weeks) == ('clarify', None, ['1','2'], [2])

    inherited = QuestionPlan(queries=[QueryPlan(operation='progress', task='1', weeks=[3])])
    def unexpected_model_call(*_):
        pytest.fail('A period-only follow-up cannot enter task discovery.')
    actual = add_task_choices(inherited, '그럼 3주차는?', analysis, rows, unexpected_model_call).queries[0]
    assert (actual.operation, actual.task, actual.weeks) == ('progress', '1', [3])


@pytest.mark.parametrize('message, subject, period', [
    ('7주차 벽 설치율을 알려줘', '벽 설치', 7),
    ('6주차 벽 설치율을 알려줘', '벽 설치', 6),
    ('벽 시공 진척을 묻는 거야', '벽 시공', 5),
    ('How much ceiling work was installed in week seven?', 'ceiling work', 7),
])
def test_a_specific_task_progress_request_repairs_an_incorrect_weekly_summary(message, subject, period):
    rows = [{'source_task_id':key, 'task_name':title,'start':None,'finish':None}
            for key, title in [('12','Wall Framing'), ('17','Hang Wall Gypsum Board'),
                               ('28','Hang Ceiling'), ('29','Ceiling Paint')]]
    candidates = ['28','29'] if subject=='ceiling work' else ['12','17']
    plan = QuestionPlan(queries=[QueryPlan(operation='schedule', list_mode='summary',
                                           semantic_target='weekly_work_summary', weeks=[5])])
    def classify(messages, schema):
        assert messages[-1]['content'] == message
        if schema['title'] == 'RequestedWork':
            return {'content':json.dumps(WORK_UNSPECIFIED)}
        if schema['title'] == 'TaskFitReview':
            supported = [fit('28','Ceiling','Hang'),fit('29','Ceiling','Paint',activity_fit='direct_phase')]
            if subject!='ceiling work':
                supported = [fit('12','Wall','Framing'),fit('17','Wall Gypsum Board','Hang')]
            return {'content':json.dumps(fit_review(messages,supported))}
        result = {'purpose':'read_task_record', 'surfaces':[], 'record_answer':'recorded_progress'}
        if schema['title'] == 'ScheduleScopeMatch':
            result['subject_quote'] = subject
        else:
            result['candidate_ids'] = candidates
        return {'content':json.dumps(result)}
    actual = add_task_choices(plan, message, {}, rows, classify).queries[0]
    assert (actual.operation, actual.needs, actual.semantic_target, actual.candidate_task_ids, actual.weeks) == (
        'clarify', 'task', 'recorded_progress', candidates, [period])


def test_a_weekly_summary_is_not_narrowed_using_a_model_invented_task_description():
    rows = [{'source_task_id':'12','task_name':'Wall Framing','start':None,'finish':None}]
    query = QueryPlan(operation='schedule', list_mode='summary', weeks=[7])
    plan = QuestionPlan(queries=[query])
    for subject in ('Wall Framing', '7주차'):
        match = {'purpose':'read_task_record', 'subject_quote':subject, 'surfaces':[],
                 'record_answer':'recorded_progress'}
        resolved = add_task_choices(plan, '7주차 전체 작업 상태를 요약해줘', {}, rows,
                                    lambda *_: {'content':json.dumps(match)})
        assert resolved.queries == [query]


@pytest.mark.parametrize('message, subject, answer_quote, purpose, record_answer', [
    ('Which jobs newly start next week on the current schedule?',
     'jobs newly start next week', 'Which jobs', 'identify_task', None),
    ('List the IDs of work starting in week seven.',
     'work starting in week seven', 'IDs', 'identify_task', None),
    ('다가오는 주에 첫 착수 예정인 공정들을 보여줘.',
     '공정들을', '첫 착수', 'read_task_record', 'planned_task_dates'),
    ('For next week, which jobs start and which are already underway?',
     'jobs', 'which jobs start', 'read_task_record', 'planned_task_dates'),
])
def test_weekly_list_is_preserved_when_scope_review_mislabels_population_as_one_job(
        message, subject, answer_quote, purpose, record_answer):
    rows = [{'source_task_id':'18','task_name':'Finish Walls','start':None,'finish':None}]
    planned = QueryPlan(operation='schedule', scope='starting', weeks=['next'],
                        semantic_target='scheduled_task_list')
    def review(messages, schema):
        assert schema['title'] == 'ScheduleScopeMatch', 'Population must not enter task candidate lookup.'
        return {'content':json.dumps({'purpose':purpose,'subject_quote':subject,'answer_quote':answer_quote,
                                     'record_answer':record_answer,'surfaces':[]})}
    result = add_task_choices(QuestionPlan(queries=[planned]),message,{},rows,review)
    assert result.queries == [planned]


@pytest.mark.parametrize('message,purpose,answer_quote,record_answer,expected', [
    ('7주차에 벽체 골조 작업 번호가 뭐야?', 'identify_task', '작업 번호', None, 'task_identity'),
    ('What is the start date for Wall Framing in week seven?',
     'read_task_record', 'start date', 'planned_task_dates', 'planned_task_dates'),
])
def test_verified_individual_lookup_still_recovers_from_a_weekly_plan(
        message, purpose, answer_quote, record_answer, expected):
    rows = [{'source_task_id':'12','task_name':'Wall Framing','start':None,'finish':None}]
    replies = iter([
        {'purpose':purpose,'surfaces':['wall'],'subject_quote':'벽체 골조' if '골조' in message else 'Wall Framing',
         'answer_quote':answer_quote,'record_answer':record_answer},
        {'purpose':purpose,'surfaces':['wall'],'candidate_ids':['12'],'record_answer':record_answer},
        WORK_UNSPECIFIED,
        {'work_scope':'specific_operation','requested_role':'build_or_finish_component',
         'candidates':[fit('12','Wall','Framing')]},
    ])
    planned = QueryPlan(operation='schedule',weeks=[7])
    actual = add_task_choices(QuestionPlan(queries=[planned]),message,{},rows,
                              lambda *_:{'content':json.dumps(next(replies))}).queries[0]
    assert actual.semantic_target == expected and actual.weeks == [7]
    assert actual.task == '12' or actual.candidate_task_ids == ['12']


def test_candidates_require_both_the_work_target_and_the_actual_activity():
    rows = [{'source_task_id':key, 'task_name':title,'start':None,'finish':None}
            for key,title in [('1','Wall Framing'), ('2','Rough Wall Electrical'),
                              ('3','Wall Inspection'), ('4','Finish Walls'), ('5','Install Wall Fixtures')]]
    plan = QuestionPlan(queries=[QueryPlan(operation='clarify', needs='task', weeks=[7])])
    def classify(messages, schema):
        if schema['title'] == 'RequestedWork':
            result = COMPONENT_INSTALLATION
        elif schema['title'] != 'TaskFitReview':
            result = {'purpose':'read_task_record','surfaces':['wall'],
                      'record_answer':'recorded_progress','candidate_ids':['1','2','3','5']}
        else:
            result = fit_review(messages,[
                fit('1','Wall','Framing',activity_fit='direct_phase'),
                fit('2','Wall','Electrical',target_fit='location_only',activity_fit='different',work_role='separate_system'),
                fit('3','Wall','Inspection',activity_fit='same_activity',work_role='inspect_or_test'),
                fit('4','Walls','Finish',activity_fit='different'),
                fit('5','Walls','Masonry'),
            ],scope='unspecified',requested_role='unspecified')
        return {'content':json.dumps(result)}
    result = add_task_choices(plan,'7주차 벽 설치율을 알려줘',{},rows,classify).queries[0]
    assert result.candidate_task_ids == ['1','4']
    assert result.weeks == [7]


def test_a_shared_surface_alone_is_not_used_as_a_fallback_candidate():
    rows = [{'source_task_id':'3','task_name':'Wall Inspection','start':None,'finish':None}]
    plan = QuestionPlan(queries=[QueryPlan(operation='schedule', weeks=[7])])
    replies = iter([
        {'purpose':'read_task_record','subject_quote':'벽 설치','surfaces':['wall'],'record_answer':'recorded_progress'},
        {'purpose':'other','surfaces':['wall'],'candidate_ids':[]},
        {'role':'inspect_or_test','scope':'specific_operation','activity_quote':'설치율이 어떻게 돼'},
        {'work_scope':'whole_component_construction','requested_role':'build_or_finish_component',
         'candidates':[fit('3','Wall','Inspection',activity_fit='different',work_role='inspect_or_test')]},
    ])
    result = add_task_choices(plan, '7주차 벽 설치율이 어떻게 돼?', {}, rows,
                             lambda *_:{'content':json.dumps(next(replies))}).queries[0]
    assert (result.operation,result.needs,result.candidate_task_ids) == ('clarify','task',[])


def test_work_omitted_from_initial_shortlist_is_reviewed_and_current_week_is_prioritized():
    rows = [
        {'source_task_id':'1','task_name':'Site setup','start':'2030-08-12','finish':'2030-08-12'},
        {'source_task_id':'2','task_name':'Wall Framing','start':'2030-08-27','finish':'2030-09-03'},
        {'source_task_id':'3','task_name':'Rough Wall Electrical','start':'2030-09-16','finish':'2030-09-20',
         'category_codes':['wall','mep']},
        {'source_task_id':'4','task_name':'Finish Walls','start':'2030-09-12','finish':'2030-09-18'},
    ]
    initial = QueryPlan(operation='clarify', needs='task', weeks=[6], semantic_target='recorded_progress')
    plan = QuestionPlan(queries=[initial])
    replies = iter([
        {'purpose':'read_task_record','surfaces':['wall'],'record_answer':'recorded_progress','candidate_ids':['2','3']},
        {'role':'inspect_or_test','scope':'specific_operation','activity_quote':'벽 설치율을 알려달라고'},
        {'work_scope':'unspecified','requested_role':'unspecified',
         'candidates':[fit('2','Wall','Framing')]},
        {'work_scope':'unspecified','requested_role':'unspecified','candidates':[
            fit('3','Wall','Electrical',activity_fit='different'),
            fit('4','Walls','Finish',activity_fit='different'),
            fit('2','Walls','Framing'),
        ]},
    ])
    result = add_task_choices(plan,'아니 6주차에 벽 설치율을 알려달라고',{},rows,
                             lambda *_:{'content':json.dumps(next(replies))}).queries[0]
    assert result.candidate_task_ids == ['4','2']
    assert (result.semantic_target,result.weeks) == ('recorded_progress',[6])


def test_short_candidate_selection_executes_the_saved_progress_lookup(app):
    app.submit(progress=100)
    previous = QueryPlan(operation='clarify', needs='task', weeks=[1], bindings_resolved=True)
    result, calls = ask(app, '벽 속 설비 검사 진행률을 알려줘.', previous,
                        lookup={'purpose':'read_task_record','surfaces':['wall'],
                                'record_answer':'recorded_progress','candidate_ids':['1','4']},
                        review=[fit('4','In-Wall','Inspection')])
    assert calls == 3 and 'In-Wall Inspection (ID 4)' in result['answer']
    with patch('project_copilot.call_qwen', side_effect=AssertionError('Known candidate needs no model call')):
        response = app.request('POST', app.base+'/copilot/ask', {'message':'4번', 'week_start':str(app.start)})
    assert response.status_code == 200, response.text
    assert '1주차' in response.json()['answer'] and '100%' in response.json()['answer']


def test_answer_language_applies_after_task_and_week_resolution(app):
    app.submit(progress=100)
    question = '1주차 4번 작업 진행률은?'
    query = QueryPlan(operation='progress', task='4', weeks=[1],
                      semantic_target='recorded_progress', bindings_resolved=True)
    endpoint = app.base+'/copilot/ask'
    params = {'message':question, 'week_start':str(app.start)}
    plan = QuestionPlan(language='ko', queries=[query])
    with patch('copilot_request.resolve_request', return_value=(plan, {})) as resolved:
        ko = app.request('POST', endpoint, params)
        en = app.request('POST', endpoint, {**params,'answer_language':'en'})
    assert ko.status_code == en.status_code == 200, (ko.text, en.text)
    assert [call.args[0] for call in resolved.call_args_list] == [question,question]
    original, translated = ko.json(), en.json()
    assert original['answer_language'] == 'ko' and translated['answer_language'] == 'en'
    assert '1주차' in original['answer'] and 'Week 1' in translated['answer']
    assert '100%' in original['answer'] and '100%' in translated['answer']
    assert original['source_records'] == translated['source_records']
    assert translated['sources'] == ['AI observations and field evidence']
    assert all(not any('가' <= letter <= '힣' for letter in text) for text in translated['suggestions'])
    saved = app.request('GET', app.base+'/copilot/history?week_start='+str(app.start)).json()
    assert saved['turns'][-1]['answer_language'] == 'en'
    assert saved['turns'][-1]['answer'] == translated['answer']


def test_candidate_selection_does_not_ignore_extra_actions_or_accept_unlisted_tasks():
    catalog = [('18','Wall finish',None,()), ('28','Ceiling finish',None,())]
    query = QueryPlan(operation='clarify', needs='task', semantic_target='recorded_progress',
                      weeks=[7], candidate_task_ids=['18'])
    history = [{'role':'assistant','query_plan':QuestionPlan(queries=[query]).model_dump()}]
    selected = confirmed_task_selection('Wall finish', history, catalog).queries[0]
    assert (selected.operation, selected.task, selected.weeks) == ('progress','18',[7])
    for question in ('28번', '18번 기록을 삭제해', '8주차 18번', 'that task'):
        assert confirmed_task_selection(question, history, catalog) is None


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
