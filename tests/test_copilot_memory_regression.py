import json
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

import copilot_history
import copilot_search
from copilot_intent import standalone_reporting_period
from copilot_request import resolve_request
from aloha_fixture import Fixture, create_app
from project_copilot_models import CopilotQuestion


def intent(question, *, goal='lookup', domain='history', basis='private_history', relation='new', target='unspecified'):
    return {'handling':'assist','language':'ko','site':'selected','relation':relation,'requests':[{
        'request':question,'current_clause':question,'goal':goal,'goal_source':'current','goal_quote':question,
        'domain':domain,'answer_basis':basis,'task_source':'context','task_text':'','context_index':0,
        'time_source':'selected','weeks':[],'time_text':'','filters':[],'target_scope':target,
    }]}


class DialogueContinuationTests(unittest.TestCase):
    question = '이번 주에 예정된 전체 작업의 진행 상태를 한눈에 보여줘.'

    def route(self, question, replies, history, site):
        calls = []
        def ask(messages, schema):
            calls.append(messages)
            return {'content':json.dumps(replies.pop(0))}
        plan, _ = resolve_request(question, history, [('26','Test Sprinkler Trim',None,()),('27','Ceiling finish',None,())],
                                  date(2030,9,16),date(2030,8,12),site,ask)
        self.assertFalse(replies)
        return plan.queries[0], calls

    def test_localized_site_reply_resumes_original_request_after_wrong_general_route(self):
        name = '예시플라자'
        history = [{'role':'user','content':self.question}, {'role':'assistant','content':'어느 작업인지 알려주세요.',
                   'query_plan':{'queries':[{'operation':'clarify'}]}}]
        scope = {'name':'Example Plaza','code':'example-plaza'}
        summary = intent(name, domain='schedule', basis='project_records', target='weekly_tasks')['requests'][0]
        summary.update(request=self.question,goal_source='context',goal_quote='',task_source='none')
        confirmations = [intent(name,goal='general_knowledge',domain='general',basis='model_knowledge'),
                         self.reply(summary,relation='clarification')]
        query, calls = self.route(name,[*confirmations,{'r0':{'answer':'weekly_work_summary'}}],history,scope)
        self.assertEqual(('schedule','summary',None,['selected']), (query.operation,query.list_mode,query.task,query.weeks))
        self.assertEqual(name,calls[1][-1]['content'])

    def reply(self, request, *, relation='followup', offset=0, reference='', site='selected'):
        return {'language':'ko','purpose':'contextual_reply','continuation':{'turn_offset':offset,
            'relation':relation,'site':site,'reference_quote':reference,'request':request}}

    def test_week_fragment_preserves_the_previous_report_question_and_replaces_only_the_period(self):
        history=[{'role':'user','content':'7주차 보고서에서 사진 빠진 작업이 있어?'},
                 {'role':'assistant','content':'Here is the saved PDF count.','dialogue_state':{'frames':[
                     {'operation':'report_task_photos','semantic_target':'photos_missing_from_saved_pdf',
                      'report_mode':'draft','report_mode_verified':True,'weeks':['2030-09-23']}]}}]
        for question, period in [('그럼 8주차는?',8), ('And the eighth reporting week?',8),
                                 ('2030-10-02는요?', '2030-10-02')]:
            with self.subTest(question=question):
                query,calls=self.route(question,[],history,{'name':'Example Plaza'})
                self.assertEqual(('report_task_photos',[period],None,'draft',True),
                    (query.operation,query.weeks,query.task,query.report_mode,query.report_mode_verified))
                self.assertEqual([],calls)

    def test_older_task_cannot_override_the_scope_of_the_immediately_previous_question(self):
        history=[{'role':'user','content':'How far along is Test Sprinkler Trim?'},
                 {'role':'assistant','content':'Recorded progress.','dialogue_state':{'frames':[
                     {'operation':'progress','semantic_target':'recorded_progress','task_ids':['26'],'weeks':['2030-09-09']}]}},
                 {'role':'user','content':self.question},
                 {'role':'assistant','content':'Overall work status.','dialogue_state':{'frames':[
                     {'operation':'schedule','semantic_target':'weekly_work_summary','list_mode':'summary','scope':'starting',
                      'task_ids':['26','27'],'weeks':['2030-09-16']}]}}]
        for question in ['그럼 7주차는?', 'And in the seventh week?', '제7주는요?']:
            with self.subTest(question=question):
                query,calls=self.route(question,[],history,{'name':'Example Plaza'})
                self.assertEqual(('schedule','summary','starting',None,[7]),
                    (query.operation,query.list_mode,query.scope,query.task,query.weeks))
                self.assertEqual([],calls)

    def test_week_fragment_without_an_immediate_lookup_does_not_guess_a_task(self):
        history = [{'role':'user','content':'Show the week’s status.'},
                   {'role':'assistant','content':'Here is the schedule.', 'query_plan':{'queries':[{'operation':'schedule'}]}},
                   {'role':'user','content':'What was my previous question?'},
                   {'role':'assistant','content':'Show the week’s status.', 'query_plan':{'queries':[{'operation':'history'}]}}]
        query,calls=self.route('How about week eight?',[],history,{'name':'Example Plaza'})
        self.assertEqual(('clarify','week_goal',[8],[],[]),
                         (query.operation,query.needs,query.weeks,query.candidate_task_ids,calls))

    def test_period_grammar_leaves_new_goals_entities_and_multi_week_questions_for_interpretation(self):
        for question in ['Week 8 progress?', '7주차 문 설치는?', '8주차 보고서 만들어 줘',
                         'weeks 7 and 8?', 'And week 7 at another site?', '2025-02-30?']:
            with self.subTest(question=question):
                self.assertIsNone(standalone_reporting_period(question))

    def test_a_period_in_a_complete_request_cannot_preserve_the_previous_goal(self):
        history=[{'role':'user','content':self.question},
                 {'role':'assistant','content':'Overall work status.','dialogue_state':{'frames':[
                     {'operation':'schedule','semantic_target':'weekly_work_summary','list_mode':'summary',
                      'weeks':['2030-09-16']}]}}]
        question='일곱째 주에 천장 마감이 얼마나 진행됐어?'
        first=intent(question,domain='schedule',basis='project_records',relation='followup',target='weekly_tasks')
        first['requests'][0].update(goal_source='context',goal_quote='',task_source='none',
                                    time_source='explicit',time_text='일곱째 주',weeks=[7])
        checked={'language':'ko','purpose':'read','record_domain':'task'}
        query,calls=self.route(question,[first,checked,{'r0':{'answer':'recorded_progress'}}],
                               history,{'name':'Example Plaza'})
        self.assertEqual(('clarify','task','recorded_progress',[7]),
                         (query.operation,query.needs,query.semantic_target,query.weeks))
        self.assertEqual(question,calls[1][-1]['content'])

    def test_short_answer_supplies_the_missing_goal_and_keeps_verified_task(self):
        question='검토 상태요.'
        history=[{'role':'user','content':'Ceiling finish 확인하고 싶어.'},
                 {'role':'assistant','content':'어떤 내용을 확인할까요?','clarification':{'needs':'goal'},
                  'dialogue_state':{'frames':[{'operation':'clarify','task_ids':['27'],'weeks':['2030-09-16']}]}}]
        summary=intent(question,goal='acknowledge',domain='scope',basis='unspecified')
        spec=intent(question,domain='task',basis='project_records')['requests'][0]
        spec.update(task_source='context',task_text='Ceiling finish',time_source='context')
        query,_=self.route(question,[summary,self.reply(spec,relation='clarification'),
                                {'r0':{'answer':'hq_completion_state'}}],history,{'name':'Example Plaza'})
        self.assertEqual(('task_status','27',['2030-09-16']),(query.operation,query.task,query.weeks))

    def test_explicit_new_format_replaces_the_previous_result_instead_of_repeating_it(self):
        question='Could I download that as a PDF?'
        history=[{'role':'user','content':'Show this week’s construction schedule.'},
                 {'role':'assistant','content':'The schedule list.','dialogue_state':{'frames':[
                     {'operation':'schedule','semantic_target':'scheduled_task_list','weeks':['2030-09-16']}]}}]
        initial=intent(question,goal='clarify',domain='scope',basis='unspecified')
        spec=intent(question,domain='schedule',basis='project_records')['requests'][0]
        spec.update(time_source='context',task_source='none')
        query,_=self.route(question,[initial,self.reply(spec),{'r0':{'answer':'original_schedule_pdf'}}],history,{'name':'Example Plaza'})
        self.assertEqual('schedule_document',query.operation)

    def test_unrelated_prior_topic_cannot_supply_a_project_goal(self):
        question='예시플라자'
        history=[{'role':'user','content':'What is a solar eclipse?'},
                 {'role':'assistant','content':'A general answer.','query_plan':{'queries':[{'operation':'general_knowledge'}]}}]
        initial=intent(question,goal='clarify',domain='scope',basis='unspecified')
        unsupported=intent(question,domain='schedule',basis='project_records')['requests'][0]
        unsupported.update(goal_source='context',goal_quote='')
        query,_=self.route(question,[initial,self.reply(unsupported)],history,{'name':'Example Plaza'})
        self.assertEqual('clarify',query.operation)

    def test_other_site_continuation_still_cannot_read_the_wrong_site(self):
        question='What about the Riverside location?'
        history=[{'role':'user','content':'What is the status of the schedule this week?'},
                 {'role':'assistant','content':'A summary.','query_plan':{'queries':[{'operation':'schedule'}]}}]
        spec=intent(question,domain='schedule',basis='project_records')['requests'][0]
        spec.update(goal_source='context',goal_quote='')
        query,_=self.route(question,[intent(question,goal='clarify',domain='scope',basis='unspecified'),
                                self.reply(spec,site='other')],history,{'name':'Example Plaza'})
        self.assertEqual('unsupported',query.operation)

    def test_new_weekly_request_does_not_adopt_an_older_individual_task(self):
        history = [{'role':'user','content':'What about Test Sprinkler Trim?'}, {'role':'assistant','content':'A reading.',
                    'dialogue_state':{'frames':[{'operation':'progress','task_ids':['26'],'weeks':['2030-09-09']}]}}]
        summary = intent(self.question, domain='task', basis='project_records')
        query, calls = self.route(self.question, [summary,{'r0':{'answer':'weekly_work_summary'}}], history, {'name':'Example Plaza'})
        choice = json.loads(calls[1][-1]['content'])['requests']['r0']
        self.assertIsNone(choice['verified_task'])
        self.assertEqual(('schedule','summary',None,['selected']), (query.operation,query.list_mode,query.task,query.weeks))

    def test_complete_geography_question_does_not_replay_an_earlier_project_question(self):
        question = '예시플라자는 미국 어느 주에 있어?'
        history = [{'role':'user','content':self.question}, {'role':'assistant','content':'Earlier answer.',
                    'query_plan':{'queries':[{'operation':'schedule'}]}}]
        first = intent(question,goal='general_knowledge',domain='general',basis='model_knowledge')
        query, _ = self.route(question, [first,{'language':'ko','purpose':'general_knowledge'}], history, {'name':'Example Plaza'})
        self.assertEqual('general_knowledge',query.operation)

    def test_explicit_history_request_cannot_replay_a_project_lookup(self):
        history = [
            {'role':'user','content':'How far along is Test Sprinkler Trim?'},
            {'role':'assistant','content':'The recorded progress is 64%.','dialogue_state':{'frames':[
                {'operation':'progress','semantic_target':'recorded_progress','task_ids':['26'],'weeks':['2030-09-09']}]}},
            {'role':'user','content':'What about the entire week?'},
            {'role':'assistant','content':'Five scheduled tasks.','dialogue_state':{'frames':[
                {'operation':'schedule','semantic_target':'weekly_work_summary','weeks':['2030-09-16']}]}}
        ]
        for question, source, kind, language in [
            ('그 바로 앞에 내가 물어본 게 뭐였어?', 'context', 'recent_user_question', 'ko'),
            ('Could you quote your preceding response?', 'current', 'recent_assistant_answer', 'en'),
        ]:
            with self.subTest(question=question):
                first = intent(question, domain='task', basis='project_records', relation='followup')
                first['language'] = language
                first['requests'][0].update(goal_source=source, goal_quote=question if source=='current' else '',
                    task_text='Test Sprinkler Trim', context_index=1, time_source='context')
                checked = {'language':language,'purpose':'read','record_domain':'history','history_kind':kind}
                query, calls = self.route(question, [first, checked], history, {'name':'Example Plaza'})
                self.assertEqual(('history', kind, None, True, 1),
                    (query.operation, query.semantic_target, query.task, query.history_reference_only, query.history_match))
                self.assertEqual(question, calls[1][-1]['content'])

    def test_history_search_uses_a_literal_topic_from_the_current_question(self):
        question = '이전에 대한민국 수도를 물었던 대화를 보여줘.'
        for proposed, retained in [('대한민국 수도','대한민국 수도'),('8주차 보고서','')]:
            with self.subTest(topic=proposed):
                query,_ = self.route(question,[intent(question),{'r0':{'answer':'past_conversation',
                    'history_topic':proposed}}],[],{'name':'Example Plaza'})
                self.assertEqual(('history',retained,False),(query.operation,query.history_topic,query.history_reference_only))


class StoredMemoryTests(unittest.TestCase):
    def setUp(self):
        enable = patch.dict(os.environ, {"ALO_ENABLE_COPILOT": "1"})
        enable.start()
        self.addCleanup(enable.stop)
        self.f = Fixture()
        self.addCleanup(self.f.close)
        self.service = self.f.app.state.project_service
        self.actor = self.service.identities[1]
        env = patch.dict(os.environ,{'ALO_COPILOT_REQUEST_CONTRACT':'1','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0',
                                    'ALO_COPILOT_SEMANTIC_SEARCH':'1','ALO_COPILOT_LEXICAL_BACKEND':'sqlite'})
        env.start()
        self.addCleanup(env.stop)

    def seed(self, question, answer=None, *, week=None):
        _, document, _, _, _, _ = copilot_history.begin(self.service, self.f.code, self.actor,
            self.f.schedule, week or self.f.start, CopilotQuestion(message=question))
        result = {'answer':answer,'sources':[],'suggestions':[]} if answer is not None else None
        return copilot_history.finish(self.service,self.actor,document,result=result)[0]

    def recall(self, question, kind, *, first='lookup', actor='hq', week=None, offset=1, client=None):
        initial = intent(question, goal=first, domain='scope' if first=='acknowledge' else 'history',
                         basis='unspecified' if first=='acknowledge' else 'private_history')
        verify = ({'language':'ko','purpose':'read','record_domain':'history','history_kind':kind,'history_offset':offset}
                  if first=='acknowledge' else {'r0':{'answer':kind,'history_offset':offset}})
        replies = [{'content':json.dumps(x)} for x in (initial,verify)]
        path = self.f.base+'/copilot/ask'
        payload = {'message':question,'week_start':str(week or self.f.start)}
        with patch('project_copilot.qwen_config',return_value={'provider':'gpu'}), \
             patch('project_copilot.call_qwen',side_effect=replies) as model, \
             patch('project_copilot.chat_search.search',side_effect=AssertionError('Exact turn must not use topic search')):
            if client:
                response = client.post(path,json=payload,headers={'Authorization':'Bearer '+self.f.tokens[actor]})
            else:
                response = self.f.request('POST',path,payload,actor=actor)
        self.assertEqual(200,response.status_code,response.text)
        self.assertEqual(2,model.call_count)
        return response.json()['answer']

    def test_latest_question_returns_the_exact_saved_text_even_after_a_failed_reply(self):
        self.seed('Earlier unrelated question?', 'An earlier response.')
        expected = '기록 원문 — 마감 시간: 16:20?'
        self.seed(expected)
        question = '내가 방금 앞에서 뭐라고 물었지?'
        answer = self.recall(question,'recent_user_question',first='acknowledge')
        self.assertIn(expected, answer)
        self.assertNotIn(question, answer)

    def test_latest_assistant_answer_skips_unanswered_messages(self):
        self.seed('What did the record say?', 'Exact previous answer: 72%.')
        self.seed('This question has no recorded answer.')
        answer = self.recall('What did you last answer?', 'recent_assistant_answer')
        self.assertIn('Exact previous answer: 72%.',answer)
        self.assertNotIn('This question has no recorded answer.',answer)

    def test_reconnect_reads_persisted_turns_without_crossing_the_account_or_week(self):
        expected = 'Preserved first question'
        self.seed(expected,'Preserved answer')
        user = uuid4()
        self.f.add('users',id=user,display_name='Second HQ',auth_provider='test',auth_subject='second',is_active=True)
        self.f.add('site_memberships',site_id=self.f.site,user_id=user,organization_id=self.f.hq_org,role='hq',is_active=True)
        self.f.tokens['hq2'] = 'second-fixture-hq'
        self.service.identities.append({'token_sha256':self.f.hash(self.f.tokens['hq2'].encode()),
                                        'user_id':str(user),'organization_id':str(self.f.hq_org)})
        reopened = create_app(engine=self.f.engine,tables=self.f.tables,identities=self.service.identities,
                              storage_root=self.f.root,clock=lambda: self.f.now)
        with TestClient(reopened) as client:
            self.assertIn(expected,self.recall('Repeat my previous question.', 'recent_user_question',client=client))
            for actor,week in [('hq2',self.f.start),('hq',self.f.start+timedelta(days=7))]:
                with self.subTest(actor=actor,week=week):
                    actual=self.recall('Repeat my previous question.', 'recent_user_question',actor=actor,week=week,client=client)
                    self.assertNotIn(expected,actual)
                    self.assertRegex(actual,r'이전 기록이 없|no earlier')

    def test_more_than_eight_failed_replies_do_not_erase_context(self):
        first = self.seed('Keep this verified completed turn.', 'An actual answer.')
        for n in range(9):
            self.seed(f'Intervening failed turn {n}')
        _, _, history, recent_ids, _, _ = copilot_history.begin(self.service,self.f.code,self.actor,self.f.schedule,
            self.f.start,CopilotQuestion(message='New question on the same scope.'))
        self.assertEqual(['Keep this verified completed turn.','An actual answer.'],[message['content'] for message in history])
        self.assertEqual([first['request_id']],recent_ids)
        with self.f.engine.connect() as connection:
            self.assertEqual(11,len(connection.execute(select(self.f.tables['question_archives'].c.id)).all()))

    def test_named_history_topic_filters_unrelated_neighbours_and_keeps_cross_language_fallback(self):
        related = self.seed('대한민국 수도가 어디야?', '대한민국의 수도는 서울입니다.')
        unrelated = self.seed('8주차 보고서 원문 보여줘.', '저장된 초안을 찾았어요.')
        archives = self.f.tables['question_archives']
        with self.f.engine.connect() as connection:
            ctx = self.service.scope(connection,self.f.code,self.actor,self.f.schedule)
            files = {str(turn):str(file) for turn,file in connection.execute(select(archives.c.id,archives.c.archive_file_id))}
        known = (related['request_id'],files[related['request_id']],str(self.f.start))
        other = (unrelated['request_id'],files[unrelated['request_id']],str(self.f.start))
        with patch('copilot_search.text_candidates',return_value=[known]), \
             patch('copilot_search.copilot_vector.candidates',return_value=[other,known]):
            hits = copilot_search.search(self.service,ctx,'대한민국 수도를',[],exact_topic=True)
        self.assertEqual([related['request_id']],[hit['request_id'] for hit in hits])
        with patch('copilot_search.text_candidates',return_value=[]), \
             patch('copilot_search.copilot_vector.candidates',return_value=[known]):
            hits = copilot_search.search(self.service,ctx,'capital of South Korea',[],exact_topic=True)
        self.assertEqual([related['request_id']],[hit['request_id'] for hit in hits])
