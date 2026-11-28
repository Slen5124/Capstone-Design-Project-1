import json,os,unittest
from datetime import date
from unittest.mock import patch
from copilot_request import resolve_request

class RequestContractTests(unittest.TestCase):
    catalog=[('10','Door hardware',None,()),('20','Ceiling finish',None,())]
    def spec(self,**values):
        return dict(request='Desired result',goal='lookup',goal_source='context',goal_quote='',domain='task',task_source='context',task_text='',context_index=0,time_source='context',weeks=[],time_text='',filters=[])|values
    def history(self,task_ids=('10',),weeks=('2025-02-17',),operation='progress'):
        return [{'role':'user','content':'Earlier question'},{'role':'assistant','content':'Earlier factual answer',
          'dialogue_state':{'frames':[{'operation':operation,'task_ids':list(task_ids),'weeks':list(weeks)}]}}]
    def plan(self,question,specs,choices=None,history=None,relation='followup'):
        calls=[]
        responses=[{'language':'en','relation':relation,'site':'selected','requests':specs}]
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
    def test_new_entity_and_old_comparison_periods_are_independent(self):
        h=self.history(weeks=('2025-02-17','2025-02-24'),operation='compare_progress')
        p,_,_=self.plan('Same periods, compare Ceiling finish.',[self.spec(task_source='current',task_text='Ceiling finish')],{'r0':{'answer':'progress_comparison'}},h)
        self.assertEqual(('20',['2025-02-17','2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_current_period_still_overrides_bad_model_inheritance(self):
        p,_,_=self.plan('For week eight instead.',[self.spec()],{'r0':{'answer':'manager_progress'}})
        self.assertEqual([8],p.queries[0].weeks)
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
        p,_,_=self.plan('Week 12 report.',[self.spec(goal='clarify',domain='reports',task_source='none',time_source='explicit',weeks=[12],time_text='Week 12')])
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
        p,_,calls=self.plan('Thank you.',[self.spec(goal='thanks',domain='scope',task_source='none',time_source='selected')])
        self.assertEqual('thanks',p.queries[0].operation);self.assertEqual(1,len(calls))
    def test_viewer_write_gets_a_permission_explanation_not_a_pdf_read(self):
        p,_,_=self.plan('Create a new report.',[self.spec(goal='write',domain='reports',task_source='none')])
        self.assertEqual(('write_redirect','reports','permissions'),(p.queries[0].operation,p.queries[0].guide_topic,p.queries[0].guide_focus))
    def test_coarse_instruction_label_cannot_override_a_requested_pdf(self):
        p,_,_=self.plan('Give me the link to that PDF.',[self.spec(goal='instruct',domain='reports',task_source='none')],{'r0':{'answer':'stored_report_pdf','help_topic':'reports'}})
        self.assertEqual('report_open',p.queries[0].operation)
    def test_schema_repair_keeps_the_original_final_request(self):
        spec=self.spec(goal='thanks',domain='scope',task_source='none');calls=[]
        responses=iter([{'language':'en','relation':'followup','site':'selected','requests':[spec|{'goal':'invalid'}]},
                        {'language':'en','relation':'followup','site':'selected','requests':[spec]}])
        def ask(messages,schema):
            calls.append(messages);return {'content':json.dumps(next(responses))}
        p,_=resolve_request('Thanks.',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual('thanks',p.queries[0].operation);self.assertEqual(2,len(calls))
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
        replies=iter([{'language':'en','relation':'followup','site':'selected','requests':[first]},
                      {'language':'en','relation':'followup','site':'selected','requests':[second]},
                      {'r0':{'help_topic':'progress'}}])
        def ask(messages,schema):return {'content':json.dumps(next(replies))}
        p,_=resolve_request('Does an absent reading equal zero?',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual(('guide','definitions','progress'),(p.queries[0].operation,p.queries[0].guide_focus,p.queries[0].guide_topic))
    def test_prose_interpretation_is_kept_as_a_hint_not_a_factual_answer(self):
        messages_seen=[];spec=self.spec(goal='explain',goal_source='current',goal_quote='absent value',task_source='none',time_source='selected')
        replies=iter([{'content':'A missing reading does not establish zero.'},
                      {'content':json.dumps({'language':'en','relation':'new','site':'selected','requests':[spec]})},
                      {'content':json.dumps({'r0':{'help_topic':'progress'}})}])
        def ask(messages,schema):messages_seen.append(messages);return next(replies)
        p,a=resolve_request('Explain an absent value.',self.history(),self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        repair=json.loads(messages_seen[1][1]['content'])
        self.assertEqual('A missing reading does not establish zero.',repair['untrusted_current_interpretation'])
        self.assertNotIn('Earlier factual answer',json.dumps(messages_seen[1]))
        self.assertEqual('guide',p.queries[0].operation);self.assertTrue(a['validation'])
    def test_general_explanation_cannot_select_a_task_record_without_a_task(self):
        _,_,calls=self.plan('Explain the concept.',[self.spec(goal='explain',goal_source='current',domain='task',task_source='none')],{'r0':{'help_topic':'progress'}})
        props=calls[1][1]['$defs']['Choice0']['properties']
        self.assertNotIn('answer',props);self.assertIn('help_topic',props)

    def test_repeated_citation_paraphrase_does_not_discard_verified_task(self):
        spec=self.spec(request='Get the planned task dates.',goal_quote='start and finish dates')
        first={'language':'en','relation':'followup','site':'selected','requests':[spec]}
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
        replies=iter([{'language':'en','relation':'new','site':'selected','requests':[spec]}, {'r0':{'answer':'vision_progress'}}])
        def qwen(*args):return {'content':json.dumps(next(replies))}
        with patch.dict(os.environ,{'ALO_COPILOT_REQUEST_CONTRACT':'1','ALO_COPILOT_REVIEW_PLAN':'1','ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0'}),patch('project_copilot.qwen_config',return_value={'provider':'gpu'}),patch('project_copilot.call_qwen',side_effect=qwen) as model:
            r=f.request('POST',f.base+'/copilot/ask',{'message':'Drywall installation progress?','week_start':str(f.start)})
        self.assertEqual(200,r.status_code,r.text);self.assertIn('50%',r.json()['answer']);self.assertEqual(2,model.call_count)
