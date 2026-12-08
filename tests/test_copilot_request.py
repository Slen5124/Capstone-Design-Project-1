import json,os,unittest
from datetime import date
from unittest.mock import patch
from copilot_request import resolve_request

class RequestContractTests(unittest.TestCase):
    catalog=[('10','Door hardware',None,()),('20','Ceiling finish',None,())]
    def spec(self,**values):
        return dict(request='Desired result',current_clause='',goal='lookup',goal_source='context',goal_quote='',domain='task',task_source='context',task_text='',context_index=0,time_source='context',weeks=[],time_text='',filters=[])|values
    def history(self,task_ids=('10',),weeks=('2025-02-17',),operation='progress'):
        return [{'role':'user','content':'Earlier question'},{'role':'assistant','content':'Earlier factual answer',
          'dialogue_state':{'frames':[{'operation':operation,'task_ids':list(task_ids),'weeks':list(weeks)}]}}]
    def plan(self,question,specs,choices=None,history=None,relation='followup'):
        calls=[]
        specs=[dict(x,current_clause=x.get('current_clause') or question) for x in specs]
        responses=[{'handling':'assist','language':'en','relation':relation,'site':'selected','requests':specs}]
        if choices is not None:responses.append(choices)
        def ask(messages,schema):
            calls.append((messages,schema));return {'content':json.dumps(responses.pop(0))}
        p,a=resolve_request(question,self.history() if history is None else history,self.catalog,date(2025,2,17),date(2025,1,6),{'role':'viewer'},ask)
        self.assertFalse(responses)
        return p,a,calls
    def test_narrative_selection_cannot_choose_a_weekly_pdf(self):
        p,_,calls=self.plan('Read the sentence for that task.',[self.spec(request='Manager narrative for Door hardware')],{'r0':{'answer':'manager_report_text'}})
        self.assertEqual(('progress','note','10'),(p.queries[0].operation,p.queries[0].answer_detail,p.queries[0].task))
        self.assertNotIn('stored_report_pdf',json.dumps(calls[1][1]));self.assertEqual(2,len(calls))
    def test_individual_task_dates_do_not_offer_whole_project_dates(self):
        p,_,calls=self.plan('Its planned dates?',[self.spec()],{'r0':{'answer':'planned_task_dates'}})
        self.assertEqual(('task_status','10'),(p.queries[0].operation,p.queries[0].task))
        self.assertNotIn('planned_project_period',json.dumps(calls[1][1]))
        self.assertNotIn('weekly_work_summary',json.dumps(calls[1][1]))

    def test_weekly_scope_drops_a_task_from_an_earlier_turn(self):
        previous = self.history(weeks=('2025-02-10',))
        for question, scope in [('이번 주 작업 진행 상태를 전체적으로 요약해 줘', 'weekly_tasks'),
                                ('Give me an overview of work states this week', 'unspecified')]:
            with self.subTest(question=question):
                query_plan, _, calls = self.plan(question, [self.spec(
                    goal_source='current', goal_quote=question, target_scope=scope, time_text='',
                )], {'r0': {'answer': 'weekly_work_summary'}}, previous, relation='new')
                actual = query_plan.queries[0]
                self.assertEqual(('schedule', 'summary', None, ['selected']),
                                 (actual.operation, actual.list_mode, actual.task, actual.weeks))
                if scope == 'weekly_tasks':
                    self.assertNotIn('recorded_progress', json.dumps(calls[1][1]))

    def test_inclusion_does_not_turn_the_full_week_into_the_carryover_subset(self):
        for question, quote, expected_scope in (
            ('8주차 전체 작업을 세어 줘. 이전 주부터 계속되는 작업도 포함해 줘.', '계속되는 작업도 포함해 줘', 'all'),
            ('Count all jobs in week eight, including those that were already underway.', 'including those that were already underway', 'all'),
            ('Of all jobs in week eight, count only those already underway.', 'count only those already underway', 'continuing'),
            ('8주차에 앞선 주부터 계속되는 작업만 몇 개인지 알려줘.', '계속되는 작업만', 'continuing'),
        ):
            with self.subTest(question=question):
                proposed = 'carried_from_before_period'
                result, _, _ = self.plan(question, [self.spec(
                    goal_source='current', goal_quote=question, domain='schedule', target_scope='weekly_tasks',
                    task_source='none', time_source='explicit', weeks=[8],
                    filters=[{'field':'population','value':proposed,'quote':quote}],
                )], {'r0':{'answer':'scheduled_task_count','population':proposed}}, history=[], relation='new')
                query = result.queries[0]
                self.assertEqual(('schedule', 'count', expected_scope, None, [8]),
                                 (query.operation, query.list_mode, query.scope, query.task, query.weeks))

    def test_site_name_only_resumes_a_project_question(self):
        prior_question = 'Give me an overview of work states this week'
        understanding = {'handling': 'assist', 'language': 'en', 'relation': 'new', 'site': 'selected',
                         'requests': [self.spec(current_clause=prior_question, goal_quote=prior_question,
                                                goal_source='current', domain='schedule', task_source='none',
                                                target_scope='weekly_tasks', time_source='selected')]}
        history = [{'role': 'user', 'content': prior_question}, {'role': 'assistant', 'content': 'Which site?',
                    'query_plan': {'queries': [{'operation': 'clarify'}]}}]
        for question, site in [('테스트리버 매장', {'name': '테스트리버', 'code': 'test-river'}),
                               ('Example Plaza', {'name': 'Example Plaza', 'code': 'example-plaza'}),
                               ('예시플라자', {'name': 'Example Plaza', 'code': 'example-plaza'})]:
            with self.subTest(site=site, question=question):
                fragment = self.spec(current_clause=question,goal='clarify',goal_source='missing',domain='scope')
                continued = {**understanding['requests'][0],'current_clause':question,'goal_source':'context','goal_quote':''}
                model_turns = [(question, {**understanding,'requests':[fragment]}),
                               (question, {'language':'en','purpose':'contextual_reply','continuation':{
                                   'turn_offset':0,'relation':'clarification','site':'selected','request':continued}}),
                               (None, {'r0': {'answer': 'weekly_work_summary'}})]
                def ask(messages, _schema):
                    expected, answer = model_turns.pop(0)
                    if expected is not None:
                        self.assertEqual(expected, messages[-1]['content'])
                    return {'content': json.dumps(answer)}
                resolved, _ = resolve_request(question, history, self.catalog, date(2025, 2, 17),
                                              date(2025, 1, 6), site, ask)
                self.assertFalse(model_turns)
                self.assertEqual('weekly_work_summary', resolved.queries[0].semantic_target)

    def test_unrelated_history_does_not_give_a_standalone_site_name_a_goal(self):
        history = self.history(operation='general_knowledge')
        responses=iter([{'handling':'assist','language':'en','relation':'new','site':'selected',
                         'requests':[self.spec(goal='clarify',goal_source='missing',domain='scope')]},
                        {'language':'en','purpose':'uncertain'}])
        plan, _ = resolve_request('Example Plaza', history, self.catalog, date(2025, 2, 17),
                                  date(2025, 1, 6), {'name':'Example Plaza'}, lambda *_:{'content':json.dumps(next(responses))})
        self.assertEqual('clarify', plan.queries[0].operation)
    def test_new_entity_and_old_comparison_periods_are_independent(self):
        h=self.history(weeks=('2025-02-17','2025-02-24'),operation='compare_progress')
        p,_,_=self.plan('Same periods, compare Ceiling finish.',[self.spec(task_source='current',task_text='Ceiling finish')],{'r0':{'answer':'progress_comparison'}},h)
        self.assertEqual(('20',['2025-02-17','2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_current_period_still_overrides_bad_model_inheritance(self):
        p,_,_=self.plan('For week eight instead.',[self.spec()],{'r0':{'answer':'manager_progress'}})
        self.assertEqual([8],p.queries[0].weeks)
    def test_a_named_week_in_the_question_survives_a_rewrite_that_omits_it(self):
        p, _, _ = self.plan('첫째 주 Door hardware 진행률을 알려 줘.', [
            self.spec(current_clause='진행률을 알려 줘', task_text='Door hardware',
                      time_source='explicit', weeks=[7], time_text='2025-02-17'),
        ], {'r0': {'answer': 'recorded_progress'}})
        self.assertEqual(('progress', '10', [1]), (p.queries[0].operation, p.queries[0].task, p.queries[0].weeks))

    def test_the_requested_clause_beats_a_week_mentioned_as_screen_context(self):
        question = '2주차 화면인데, 첫 주에 시작한 작업만 보여 줘.'
        p, _, _ = self.plan(question, [
            self.spec(current_clause='첫 주에 시작한 작업만 보여 줘.', domain='schedule',
                      task_source='none', time_source='context', weeks=[2], time_text='2주차'),
        ], {'r0': {'answer': 'scheduled_task_list', 'population': 'first_start_in_period'}}, history=[], relation='new')
        self.assertEqual(('schedule', 'starting', [1]), (p.queries[0].operation, p.queries[0].scope, p.queries[0].weeks))

    def test_purpose_recovery_does_not_widen_the_period_to_include_the_screen_week(self):
        question = '2주차 화면인데, 첫 주에 시작한 작업만 보여 줘.'
        request = self.spec(
            current_clause='첫 주에 시작한 작업만 보여 주세요.', goal_source='current',
            goal_quote='첫 주에 시작한 작업만 보여 주세요.', domain='schedule', task_source='none',
            time_source='context', weeks=[2], time_text='2주차',
            filters=[{'field': 'population', 'value': 'first_start_in_period', 'quote': '첫 주에 시작한 작업만'}],
        )
        draft = {'handling': 'assist', 'language': 'ko', 'relation': 'new', 'site': 'selected', 'requests': [request]}
        replies = iter([draft, draft, {'language': 'ko', 'purpose': 'read'},
                        {'r0': {'answer': 'scheduled_task_list', 'population': 'first_start_in_period'}}])
        plan, _ = resolve_request(question, [], self.catalog, date(2025, 1, 13), date(2025, 1, 6), {},
                                  lambda *_: {'content': json.dumps(next(replies))})
        self.assertEqual([1], plan.queries[0].weeks)

    def test_each_request_uses_the_period_in_its_own_clause(self):
        first = 'Show week one Door hardware progress'
        second = 'open the saved PDF for the second week'
        p, _, _ = self.plan(f'{first} and {second}.', [
            self.spec(current_clause=first, task_text='Door hardware', weeks=[2], time_source='selected'),
            self.spec(current_clause=second, domain='reports', task_source='none', weeks=[1], time_source='all'),
        ], {'r0': {'answer': 'recorded_progress'}, 'r1': {'answer': 'stored_report_pdf'}}, history=[], relation='new')
        self.assertEqual([('progress', [1]), ('report_open', [2])],
                         [(q.operation, q.weeks) for q in p.queries])

    def test_a_new_followup_week_can_keep_the_verified_task(self):
        def unexpected_model_call(*_):
            self.fail('A period-only follow-up must reuse the verified task without a model call.')
        p, _ = resolve_request('And for the second week?', self.history(), self.catalog,
                               date(2025, 2, 17), date(2025, 1, 6), {}, unexpected_model_call)
        self.assertEqual(('10', [2]), (p.queries[0].task, p.queries[0].weeks))

    def test_an_ordinal_weekend_is_not_a_numbered_reporting_period(self):
        from copilot_intent import explicit_week_numbers
        self.assertEqual([], explicit_week_numbers('첫 주말 일정'))
        self.assertEqual([2, 7], explicit_week_numbers('두 번째 주에서 제7주차까지'))
    def test_canonical_task_name_from_prior_singleton_is_not_a_current_quote(self):
        h=self.history(task_ids=('20',),operation='schedule')
        p,_,_=self.plan('When does that ceiling job finish?', [self.spec(task_source='current',task_text='Ceiling finish')],{'r0':{'answer':'planned_task_dates'}},h)
        self.assertEqual('20',p.queries[0].task)
    def test_original_photo_remains_an_evidence_request(self):
        p,_,calls=self.plan('Open that rejected original photo.',[self.spec()],{'r0':{'answer':'original_task_evidence','attempt':1,'attempt_quote':'original photo'}})
        self.assertEqual(('open_record','10'),(p.queries[0].operation,p.queries[0].task))
        self.assertNotIn('photos_missing_from_saved_pdf',json.dumps(calls[1][1]))
    def test_app_navigation_does_not_require_a_task(self):
        p,_,calls=self.plan('Where can HQ review evidence?',[self.spec(goal='instruct',domain='review',task_source='none')],{'r0':{'answer':'usage_instructions','help_topic':'review'}})
        self.assertEqual(('guide','review','steps'),(p.queries[0].operation,p.queries[0].guide_topic,p.queries[0].guide_focus))
        self.assertEqual(2,len(calls))
    def test_optional_input_question_is_a_concept_not_a_record(self):
        p,_,_=self.plan('Is the manager sentence mandatory?',[self.spec(goal='requirements',domain='submission',task_source='none')])
        self.assertEqual(('guide','submission_fields','submission'),(p.queries[0].operation,p.queries[0].guide_focus,p.queries[0].guide_topic))
    def test_report_topic_with_no_outcome_is_not_a_status_lookup(self):
        p,_,_=self.plan('Week 12 report.',[self.spec(goal='clarify',domain='reports',task_source='none',time_source='explicit',weeks=[12],time_text='Week 12')],{'language':'en','purpose':'uncertain'})
        self.assertEqual(('clarify','goal',[12]),(p.queries[0].operation,p.queries[0].needs,p.queries[0].weeks))
    def test_all_period_extent_and_draft_filter_are_separate_bindings(self):
        p,_,_=self.plan('Across every week, keep draft PDFs only.',[self.spec(domain='reports',task_source='none',time_source='all',filters=[{'field':'report_mode','value':'draft','quote':'draft PDFs only'}])],{'r0':{'answer':'stored_report_inventory'}})
        self.assertEqual(('all',[],'draft',True),(p.queries[0].report_scope,p.queries[0].weeks,p.queries[0].report_mode,p.queries[0].report_mode_verified))
    def test_unknown_explicit_name_is_not_replaced_with_an_old_known_task(self):
        p,_,_=self.plan('Quartz polish progress?', [self.spec(task_source='current',task_text='Quartz polish')],{'r0':{'answer':'recorded_progress'}})
        self.assertEqual('Quartz polish',p.queries[0].task)
    def test_two_task_clauses_keep_separate_capabilities(self):
        p,_,_=self.plan('Door hardware progress and Ceiling finish dates.',[self.spec(task_source='current',task_text='Door hardware'),self.spec(task_source='current',task_text='Ceiling finish')],{'r0':{'answer':'manager_progress'},'r1':{'answer':'planned_task_dates'}})
        self.assertEqual([('10','progress'),('20','task_status')],[(q.task,q.operation) for q in p.queries])
    def test_multi_task_reference_does_not_select_one_arbitrarily(self):
        p,_,_=self.plan('Its percentage?',[self.spec()],{'r0':{'answer':'recorded_progress','population':'all_scheduled_in_period'}},self.history(task_ids=('10','20'),operation='schedule'))
        self.assertEqual(('clarify','task'),(p.queries[0].operation,p.queries[0].needs))
    def test_social_goal_skips_all_business_capability_selection(self):
        p,_,calls=self.plan('Thank you.',[self.spec(goal='thanks',domain='scope',task_source='none',time_source='selected')],{'language':'en','purpose':'thanks'})
        self.assertEqual('thanks',p.queries[0].operation);self.assertEqual(2,len(calls))
    def test_viewer_write_gets_a_permission_explanation_not_a_pdf_read(self):
        p,_,_=self.plan('Create a new report.',[self.spec(goal='write',domain='reports',task_source='none')])
        self.assertEqual(('write_redirect','reports','permissions'),(p.queries[0].operation,p.queries[0].guide_topic,p.queries[0].guide_focus))
    def test_coarse_instruction_label_cannot_override_a_requested_pdf(self):
        p,_,_=self.plan('Give me the link to that PDF.',[self.spec(goal='instruct',domain='reports',task_source='none')],{'r0':{'answer':'stored_report_pdf','help_topic':'reports'}})
        self.assertEqual('report_open',p.queries[0].operation)
    def test_schema_repair_keeps_the_original_final_request(self):
        spec=self.spec(goal='thanks',domain='scope',task_source='none');calls=[]
        responses=iter([{'handling':'assist','language':'en','relation':'followup','site':'selected','requests':[spec|{'goal':'invalid'}]},
                        {'handling':'assist','language':'en','relation':'followup','site':'selected','requests':[spec]},
                        {'language':'en','purpose':'thanks'}])
        def ask(messages,schema):
            calls.append(messages);return {'content':json.dumps(next(responses))}
        p,_=resolve_request('Thanks.',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual('thanks',p.queries[0].operation);self.assertEqual(3,len(calls))
        self.assertTrue(all(c[-1]['content']=='Thanks.' for c in calls))
    def test_polite_record_request_is_not_forced_to_a_role_explanation(self):
        p,_,_=self.plan('Can I open its actual submitted photo?', [self.spec(goal='permission')],{'r0':{'answer':'original_task_evidence','help_topic':'review'}})
        self.assertEqual(('open_record','10'),(p.queries[0].operation,p.queries[0].task))
    def test_missing_outcome_is_not_invented_for_any_domain(self):
        for domain in ['task','reports','schedule','changes']:
            p,_,calls=self.plan('This topic.',[self.spec(goal_source='missing',domain=domain,task_source='none')])
            self.assertEqual(('clarify','goal'),(p.queries[0].operation,p.queries[0].needs));self.assertEqual(1,len(calls))
    def test_numeric_model_hints_keep_verified_current_clause_entities(self):
        p,_,_=self.plan('Door hardware progress and Ceiling finish dates.',
            [self.spec(request='Door hardware progress',task_text='10'),self.spec(request='Ceiling finish dates',task_text='20')],
            {'r0':{'answer':'manager_progress'},'r1':{'answer':'planned_task_dates'}},history=[],relation='new')
        self.assertEqual([('10','progress'),('20','task_status')],[(q.task,q.operation) for q in p.queries])
    def test_project_label_cannot_exclude_a_requested_work_population_count(self):
        p,_,_=self.plan('How many jobs start in week seven?', [self.spec(domain='project',task_source='none',time_source='explicit',weeks=[7],time_text='week seven')],
            {'r0':{'answer':'scheduled_task_count','population':'first_start_in_period'}})
        self.assertEqual(('schedule','count','starting'),(p.queries[0].operation,p.queries[0].list_mode,p.queries[0].scope))
    def test_verified_newer_period_wins_over_an_inconsistent_frame_pointer(self):
        h=self.history(operation='report_task_photos',task_ids=())+[
            {'role':'user','content':'A later report period.'},
            {'role':'assistant','content':'Later report audited.','dialogue_state':{'frames':[{'operation':'report_task_photos','task_ids':[],'weeks':['2025-02-24']}]}}]
        p,_,_=self.plan('Open the file we just checked.',[self.spec(domain='reports',task_source='none',context_index=1,time_source='explicit',weeks=['2025-02-24'],time_text='week eight')],{'r0':{'answer':'stored_report_pdf'}},h)
        self.assertEqual(['2025-02-24'],p.queries[0].weeks)
    def test_period_from_a_report_frame_does_not_erase_a_verified_task(self):
        h=self.history()+[{'role':'user','content':'The later report.'},{'role':'assistant','content':'Report audited.','dialogue_state':{'frames':[{'operation':'report_task_photos','task_ids':[],'weeks':['2025-02-24']}]}}]
        p,_,_=self.plan('Use that later period for the earlier door job.',[self.spec(task_text='10',context_index=1,time_source='explicit',weeks=['2025-02-24'],time_text='week eight')],{'r0':{'answer':'manager_progress'}},h)
        self.assertEqual(('10',['2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_a_copied_old_goal_quote_is_repaired_before_selecting_a_lookup(self):
        first=self.spec(request='Compare the old progress.',goal_quote='Compare the old progress.')
        second=self.spec(request='Explain whether absence equals zero.',goal='explain',goal_source='current',goal_quote='absent reading equal zero',task_source='none',time_source='selected')
        replies=iter([{'handling':'assist','language':'en','relation':'followup','site':'selected','requests':[first]},
                      {'handling':'assist','language':'en','relation':'followup','site':'selected','requests':[second]},
                      {'r0':{'help_topic':'progress'}}])
        def ask(messages,schema):return {'content':json.dumps(next(replies))}
        p,_=resolve_request('Does an absent reading equal zero?',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual(('guide','definitions','progress'),(p.queries[0].operation,p.queries[0].guide_focus,p.queries[0].guide_topic))
    def test_prose_interpretation_is_kept_as_a_hint_not_a_factual_answer(self):
        messages_seen=[];spec=self.spec(goal='explain',goal_source='current',goal_quote='absent value',task_source='none',time_source='selected')
        replies=iter([{'content':'A missing reading does not establish zero.'},
                      {'content':json.dumps({'handling':'assist','language':'en','relation':'new','site':'selected','requests':[spec]})},
                      {'content':json.dumps({'r0':{'help_topic':'progress'}})}])
        def ask(messages,schema):messages_seen.append(messages);return next(replies)
        p,a=resolve_request('Explain an absent value.',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        repair=json.loads(messages_seen[1][1]['content'])
        self.assertEqual('A missing reading does not establish zero.',repair['untrusted_current_interpretation'])
        self.assertNotIn('Earlier factual answer',json.dumps(messages_seen[1]))
        self.assertEqual('guide',p.queries[0].operation);self.assertTrue(a['validation'])
    def test_general_explanation_cannot_select_a_task_record_without_a_task(self):
        _,_,calls=self.plan('Explain the concept.',[self.spec(goal='explain',goal_source='current',goal_quote='Explain',current_clause='Explain the concept.',domain='task',task_source='none')],{'r0':{'help_topic':'progress'}})
        props=calls[1][1]['$defs']['Choice0']['properties']
        self.assertNotIn('answer',props);self.assertIn('help_topic',props)

    def test_app_steps_are_recovered_after_an_incorrect_general_knowledge_route(self):
        question = '저장된 주간 보고서를 화면에서 어디로 들어가서 열어요?'
        draft = self.spec(goal='general_knowledge', domain='general', answer_basis='model_knowledge',
                          current_clause=question, goal_quote=question, goal_source='current')
        plan, audit, calls = self.plan(question, [draft], {'language':'ko','purpose':'guide',
                                   'help_topic':'reports','guide_goal':'instruct'}, relation='new')
        query = plan.queries[0]
        self.assertEqual(('guide','reports','steps',None), (query.operation,query.guide_topic,query.guide_focus,query.task))
        self.assertEqual('guide', audit['basis_decisions']['r0']['purpose'])
        self.assertEqual(2,len(calls))

    def test_capability_selection_recovers_stable_knowledge_misidentified_as_app_guidance(self):
        question = 'How does a critical path work in construction planning?'
        draft = self.spec(goal='explain', domain='schedule', answer_basis='app_guidance',
                          current_clause=question, goal_quote=question, goal_source='current', task_source='none')
        plan, _, calls = self.plan(question, [draft], {'r0':{'answer':'general_knowledge'}}, relation='new')
        self.assertEqual('general_knowledge', plan.queries[0].operation)
        self.assertIn('general_knowledge', json.dumps(calls[1][1]))

    def test_wrong_general_classification_can_recover_a_stored_record(self):
        question = 'Could I see the approved report from week two?'
        draft = self.spec(goal='general_knowledge', domain='general', answer_basis='project_records',
                          current_clause=question, goal_quote=question, goal_source='current', task_source='none',
                          weeks=[2], time_source='explicit', time_text='week two')
        first = {'handling':'assist', 'language':'en', 'relation':'new', 'site':'selected', 'requests':[draft]}
        replies = iter([first, {'language':'en','purpose':'read','record_domain':'reports'},
                        {'r0':{'answer':'stored_report_pdf'}}])
        plan, audit = resolve_request(question, [], self.catalog, date(2025,2,17),date(2025,1,6),{},
                                      lambda *_: {'content':json.dumps(next(replies))})
        self.assertEqual(('report_open',[2]), (plan.queries[0].operation,plan.queries[0].weeks))
        self.assertEqual('reports',audit['basis_decisions']['r0']['record_domain'])

    def test_compound_message_keeps_live_information_out_of_the_project_lookup(self):
        a = '현지 날씨 지금 어때?'
        b = '그리고 8주차에 시작하는 작업은 몇 개야?'
        first = self.spec(goal='lookup', domain='project', answer_basis='live_external',
                          current_clause=a, goal_quote=a, goal_source='current', task_source='none')
        second = self.spec(goal='lookup', domain='schedule', answer_basis='project_records', target_scope='weekly_tasks',
                           current_clause=b, goal_quote=b, goal_source='current', task_source='none',
                           weeks=[8], time_source='explicit', time_text='8주차')
        understanding={'handling':'assist','language':'ko','relation':'new','site':'selected','requests':[first,second]}
        replies=iter([understanding, {'language':'ko','purpose':'live_information'},
                      {'r1':{'answer':'scheduled_task_count','population':'first_start_in_period'}}])
        checked=[]
        def ask(messages,_schema):
            checked.append(messages[-1]['content'])
            return {'content':json.dumps(next(replies))}
        plan,_=resolve_request(a+' '+b, [],self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual(a,checked[1])
        self.assertEqual(['unsupported','schedule'],[query.operation for query in plan.queries])
        self.assertEqual(('count','starting',[8]),(plan.queries[1].list_mode,plan.queries[1].scope,plan.queries[1].weeks))

    def test_inconclusive_second_classification_asks_for_the_goal(self):
        question='이번 주 보고서 쪽이요'
        draft=self.spec(goal='general_knowledge',domain='general',current_clause=question,
                        goal_quote=question,goal_source='current',answer_basis='model_knowledge')
        plan,_,_=self.plan(question,[draft],{'language':'ko','purpose':'uncertain'},history=[],relation='new')
        self.assertEqual(('clarify','goal'),(plan.queries[0].operation,plan.queries[0].needs))

    def test_city_knowledge_does_not_enable_lookups_for_a_different_project(self):
        question='Why is the Example Plaza climate so dry?'
        draft=self.spec(goal='general_knowledge',domain='general',current_clause=question,
                        goal_quote=question,goal_source='current',answer_basis='model_knowledge')
        first={'handling':'assist','language':'en','relation':'new','site':'other','requests':[draft]}
        for purpose,domain,expected in [('general_knowledge',None,'general_knowledge'),
                                        ('read','project','unsupported')]:
            with self.subTest(expected=expected):
                replies=iter([first,{'language':'en','purpose':purpose,'record_domain':domain}])
                plan,_=resolve_request(question,[],self.catalog,date(2025,2,17),date(2025,1,6),{},
                                       lambda *_:{'content':json.dumps(next(replies))})
                self.assertEqual(expected,plan.queries[0].operation)

    def test_repeated_citation_paraphrase_does_not_discard_verified_task(self):
        spec=self.spec(request='Get the planned task dates.',goal_quote='start and finish dates')
        first={'handling':'assist','language':'en','relation':'followup','site':'selected','requests':[spec]}
        replies=iter([first,first,{'r0':{'answer':'planned_task_dates'}}])
        def ask(messages,schema):return {'content':json.dumps(next(replies))}
        p,a=resolve_request('When does that job start and finish?',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual(('task_status','10'),(p.queries[0].operation,p.queries[0].task))
        self.assertEqual('',a['understanding']['requests'][0]['goal_quote'])
        self.assertTrue(a['validation'][-1]['nonfatal_citation_warning'])

class ReportFilterRenderingTests(unittest.TestCase):
    def test_confirmed_mode_is_visible_in_the_inventory_summary(self):
        from copilot_facts import report_catalogue_answer
        data={'available_count':1,'week_count':1,'unavailable_count':0,'items':[
            {'week_start':'2025-02-17','mode':'draft','revision':2}]}
        draft=report_catalogue_answer(data|{'mode':'draft'},date(2025,1,6),True)
        final=report_catalogue_answer(data|{'mode':'final','items':[]},date(2025,1,6),False)
        self.assertIn('saved draft PDFs',draft);self.assertNotIn('draft and final',draft)
        self.assertIn('주차별 최종본의 최신 버전',final)

class RequestIntegrationTests(unittest.TestCase):
    def test_new_route_uses_two_planning_calls_and_no_contradictory_self_review(self):
        from aloha_fixture import Fixture
        f=Fixture();self.addCleanup(f.close);f.observe(value=.5,index=4)
        spec=RequestContractTests().spec(task_source='current',task_text='Drywall installation',time_source='selected')
        replies=iter([{'handling':'assist','language':'en','relation':'new','site':'selected','requests':[spec]}, {'r0':{'answer':'vision_progress'}}])
        def qwen(*args):return {'content':json.dumps(next(replies))}
        with patch.dict(os.environ,{'ALO_COPILOT_REQUEST_CONTRACT':'1','ALO_COPILOT_REVIEW_PLAN':'1','ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0'}),patch('project_copilot.qwen_config',return_value={'provider':'gpu'}),patch('project_copilot.call_qwen',side_effect=qwen) as model:
            r=f.request('POST',f.base+'/copilot/ask',{'message':'Drywall installation progress?','week_start':str(f.start)})
        self.assertEqual(200,r.status_code,r.text);self.assertIn('50%',r.json()['answer']);self.assertEqual(2,model.call_count)

    def test_weekly_overview_and_site_continuation_use_the_whole_authorized_schedule(self):
        enable = patch.dict(os.environ, {"ALO_ENABLE_COPILOT": "1"})
        enable.start()
        self.addCleanup(enable.stop)
        from aloha_fixture import Fixture

        make_spec = RequestContractTests().spec
        roles = {'ALO_COPILOT_REQUEST_CONTRACT': '1', 'ALO_COPILOT_GROUNDED_FOLLOWUPS': '0'}
        for code, name, language, inquiry, total in [
            ('test-river', '테스트리버', 'ko', '이번 주 작업 상태를 전체적으로 브리핑해 줘.', '4개'),
            ('example-plaza', 'Example Plaza', 'en', 'How is the work looking across the whole week?', '5'),
        ]:
            with self.subTest(site=code):
                f = Fixture()
                self.addCleanup(f.close)
                f.observe(value=.5, index=4)
                table = f.tables['sites']
                with f.engine.begin() as connection:
                    connection.execute(table.update().where(table.c.id == f.site).values(code=code, name=name))
                if code == 'example-plaza':
                    from uuid import uuid4
                    f.add('schedule_tasks', id=uuid4(), schedule_id=f.schedule, source_task_id='5', display_order=5,
                          task_name='Test fixture lighting', start=f.start, finish=f.start, category_codes=['other'],
                          processing_route='field')
                base = f'/api/v1/sites/{code}/schedules/{f.schedule}/copilot/ask'
                individual = 'Drywall installation progress?'
                common = {'handling':'assist', 'language':language, 'relation':'new', 'site':'selected'}
                single = {**common, 'requests': [make_spec(current_clause=individual, task_source='current',
                            task_text='Drywall installation', time_source='selected')]}
                full_week = {**common, 'requests': [make_spec(current_clause=inquiry, goal_source='current',
                            goal_quote=inquiry, target_scope='weekly_tasks', time_source='selected')]}
                fragment = {**common,'requests':[make_spec(current_clause=name,goal='clarify',goal_source='missing',domain='scope')]}
                continued = {**full_week['requests'][0],'current_clause':name,'goal_source':'context','goal_quote':'',
                             'time_source':'context','task_source':'none'}
                metadata={'language':language,'purpose':'contextual_reply','continuation':{
                    'turn_offset':0,'relation':'followup','site':'selected','request':continued}}
                whole_week = {'purpose':'other', 'subject_quote':'', 'surfaces':[]}
                plan_steps = iter([single, {'r0': {'answer': 'vision_progress'}},
                                   full_week, {'r0': {'answer': 'weekly_work_summary'}}, whole_week,
                                   fragment, metadata, whole_week])
                def ask_model(*_):
                    return {'content': json.dumps(next(plan_steps))}
                payload = {'week_start': str(f.start)}
                with patch.dict(os.environ, roles), patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
                     patch('project_copilot.call_qwen', side_effect=ask_model) as model:
                    progress, summary, resumed = [f.request('POST', base, {**payload, 'message': message})
                                                  for message in (individual, inquiry, name)]
                for response in (progress, summary, resumed):
                    self.assertEqual(200, response.status_code, response.text)
                self.assertIn('50%', progress.json()['answer'])
                self.assertIn('작업은 '+total if language == 'ko' else total+' scheduled', summary.json()['answer'])
                self.assertGreaterEqual(summary.json()['answer'].count('• '), 2)
                self.assertEqual(summary.json()['answer'], resumed.json()['answer'])
                self.assertEqual(8, model.call_count)
