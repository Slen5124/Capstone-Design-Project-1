import json,unittest,os
from datetime import date
from unittest.mock import patch
from copilot_context import resolve,executed_state

class ContextTests(unittest.TestCase):
    catalog=[('10','Door hardware',None,()),('20','Ceiling finish',None,())]
    def run_plan(self,q,queries,history=(),relation='followup'):
        return resolve(q,history,self.catalog,date(2025,2,17),date(2025,1,6),{'name':'Demo','role':'viewer'},
          lambda _: {'content':json.dumps({'language':'en','relation':relation,'queries':queries})})[0]
    def history(self,frames):return [{'role':'user','content':'earlier request'},
      {'role':'assistant','content':'verified answer','dialogue_state':{'version':1,'frames':frames}}]
    def test_context_task_and_period_are_owned_by_server(self):
        h=self.history([{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}])
        p=self.run_plan('What supports that reading?',[{'operation':'progress','task_ref':'context','time_ref':'context','answer_detail':'evidence'}],h)
        self.assertEqual(('10',['2025-02-24'],'evidence'),(p.queries[0].task,p.queries[0].weeks,p.queries[0].answer_detail))
    def test_explicit_week_overrides_inherited_period(self):
        h=self.history([{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}])
        p=self.run_plan('Check week 4.',[{'operation':'progress','task_ref':'context','time_ref':'context'}],h)
        self.assertEqual([4],p.queries[0].weeks)
    def test_compound_frames_do_not_mix_task_and_time(self):
        h=self.history([{'operation':'schedule','task_ids':[],'weeks':['2025-02-24']},
          {'operation':'progress','task_ids':['20'],'weeks':['2025-02-17']}])
        p=self.run_plan('And the evidence for that reading?',[{'operation':'progress','task_ref':'context','time_ref':'context','context_index':1}],h)
        self.assertEqual(('20',['2025-02-17']),(p.queries[0].task,p.queries[0].weeks))
    def test_ambiguous_task_list_does_not_choose_arbitrary_task(self):
        p=self.run_plan('That work?', [{'operation':'progress','task_ref':'context','time_ref':'context'}],self.history([{'task_ids':['10','20'],'weeks':['2025-02-24']}]))
        self.assertEqual(('clarify','task'),(p.queries[0].operation,p.queries[0].needs))
    def test_compare_never_invents_second_period(self):
        p=self.run_plan('Compare door hardware progress.',[{'operation':'compare_progress','task_ref':'named','task':'10','task_mention':'door hardware','time_ref':'missing'}])
        self.assertEqual(('clarify','week'),(p.queries[0].operation,p.queries[0].needs))
    def test_reporting_week_is_not_submission_attempt(self):
        p=self.run_plan('Week 4 Door hardware rejection?', [{'operation':'rejection_reason','task_ref':'named','task':'10','task_mention':'Door hardware','time_ref':'explicit','weeks':[4],'period_mention':'Week 4','submission_attempt':4,'attempt_mention':'Week 4'}])
        self.assertIsNone(p.queries[0].submission_attempt)
    def test_unknown_explicit_id_is_retained_not_silently_resolved(self):
        p=self.run_plan('Progress of ID 999?', [{'operation':'progress','task_ref':'named','task':'999','task_mention':'ID 999'}])
        self.assertEqual('999',p.queries[0].task)
    def test_missing_named_task_does_not_inherit_unrelated_task(self):
        p=self.run_plan('Other work progress?', [{'operation':'progress','task_ref':'none'}],self.history([{'task_ids':['10'],'weeks':['2025-02-24']}]),relation='new')
        self.assertIsNone(p.queries[0].task)
    def test_period_extent_cannot_override_explicit_numeric_week(self):
        p=self.run_plan('Week 4 report?', [{'operation':'report_status','time_ref':'all','weeks':[4],'period_mention':'Week 4'}])
        self.assertEqual(('weeks',[4]),(p.queries[0].report_scope,p.queries[0].weeks))
    def test_executed_state_contains_absolute_week_not_ui_symbol(self):
        p=self.run_plan('next week tasks',[{'operation':'schedule','time_ref':'next'}])
        s=executed_state(p,[],date(2025,1,6),date(2025,2,17),self.catalog,'next week tasks')
        self.assertEqual(['2025-02-24'],s['frames'][0]['weeks'])
    def test_goal_resolver_can_stop_a_bare_topic_before_tool_selection(self):
        calls=[]
        def ask(messages):
            calls.append(messages);return {'content':json.dumps({'purpose':'topic','subject':'task','relation':'new','standalone':'Door hardware'})}
        p,a=resolve('Door hardware',[],self.catalog,date(2025,2,17),date(2025,1,6),{},ask)
        self.assertEqual(1,len(calls));self.assertEqual(('clarify','10'),(p.queries[0].operation,p.queries[0].task))
    def test_coarse_action_label_cannot_overwrite_a_readonly_lookup(self):
        responses=iter([{'purpose':'action','subject':'reports','standalone':'Open the saved report'},
                        {'queries':[{'operation':'report_open','time_ref':'selected'}]}])
        p,_=resolve('Open the saved report',[],self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _: {'content':json.dumps(next(responses))})
        self.assertEqual('report_open',p.queries[0].operation)
    def test_verified_context_id_survives_wrong_new_relation_without_repeated_name(self):
        h=self.history([{'operation':'task_status','task_ids':['10'],'weeks':['2025-02-24']}])
        replies=iter([{'purpose':'fact','subject':'submission','relation':'new','standalone':'Door hardware reported percentage','outcome':'value'},
                      {'queries':[{'operation':'progress','task':'10','task_ref':'named','time_ref':'context'}]}])
        p,_=resolve('Its recorded percentage?',h,self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _: {'content':json.dumps(next(replies))})
        self.assertEqual('10',p.queries[0].task)
    def test_failed_planner_retains_verified_named_entity_for_next_turn(self):
        s=executed_state(None,[],date(2025,1,6),date(2025,2,17),self.catalog,'Door hardware in week 4')
        self.assertEqual(['10'],s['frames'][0]['task_ids']);self.assertEqual(['2025-01-27'],s['frames'][0]['weeks'])
    def test_function_arguments_are_validated_and_compiled(self):
        replies=iter([{'purpose':'fact','subject':'task','relation':'new','standalone':'Door hardware percentage','outcome':'value'},
                     {'queries':[{'operation':'progress','task':'10','task_ref':'named','task_mention':'Door hardware'}]}])
        def structured(messages,schema):
            self.assertIn('properties',schema)
            return {'tool_calls':[{'function':{'name':'resolve_request','arguments':json.dumps(next(replies))}}]}
        p,_=resolve('Door hardware percentage?',[],self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _:None,structured)
        self.assertEqual(('progress','10'),(p.queries[0].operation,p.queries[0].task))
    def test_single_frame_cannot_be_lost_to_one_based_index(self):
        p=self.run_plan('Its reading?', [{'operation':'progress','task_ref':'context','time_ref':'context','context_index':1}],
                        self.history([{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}]))
        self.assertEqual(('10',['2025-02-24']),(p.queries[0].task,p.queries[0].weeks))

class BindingContractTests(unittest.TestCase):
    catalog=ContextTests.catalog
    history=ContextTests.history
    run_plan=ContextTests.run_plan
    def test_verified_ledger_period_is_not_lost_to_a_wrong_new_label(self):
        h=self.history([{'operation':'schedule','task_ids':['10','20'],'weeks':['2025-02-24']}])
        p=self.run_plan('Count those starting in that period.',[{'operation':'schedule','time_ref':'explicit','weeks':['2025-02-24'],'period_mention':'week 8','scope':'starting','list_mode':'count'}],h,relation='new')
        self.assertEqual(['2025-02-24'],p.queries[0].weeks)
    def test_unverified_model_period_cannot_override_ui(self):
        h=self.history([{'operation':'schedule','task_ids':[],'weeks':['2025-02-24']}])
        p=self.run_plan('List scheduled work.',[{'operation':'schedule','time_ref':'explicit','weeks':['2025-06-02'],'period_mention':'week 22'}],h,relation='new')
        self.assertEqual(['2025-02-17'],p.queries[0].weeks)
    def test_new_subject_does_not_inherit_another_subject_period(self):
        h=self.history([{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}])
        p=self.run_plan('Ceiling finish progress?', [{'operation':'progress','task_ref':'named','task':'20','task_mention':'Ceiling finish','time_ref':'explicit','weeks':['2025-02-24'],'period_mention':'week 8'}],h,relation='new')
        self.assertEqual(['2025-02-17'],p.queries[0].weeks)
    def test_explicit_missing_period_cannot_silently_become_ui_week(self):
        p=self.run_plan('Compare door hardware; periods not chosen.',[{'operation':'progress','task':'10','task_ref':'named','task_mention':'door hardware','time_ref':'missing'}])
        self.assertEqual(('clarify','week',[]),(p.queries[0].operation,p.queries[0].needs,p.queries[0].weeks))
        state=executed_state(p,[],date(2025,1,6),date(2025,2,17),self.catalog,'Compare door hardware; periods not chosen.')
        self.assertEqual([],state['frames'][0]['weeks'])
    def test_planned_period_contract_is_distinct_from_actual_dates(self):
        replies=iter([{'purpose':'fact','subject':'project','outcome':'planned_period','standalone':'Full planned project dates'}, {'queries':[{'operation':'project_actual_dates','time_ref':'selected'}]}])
        p,_=resolve('Full planned project dates?',[],self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _: {'content':json.dumps(next(replies))})
        self.assertEqual('project_period',p.queries[0].operation)
    def test_all_period_scope_is_not_lost_when_model_omits_the_quote(self):
        p=self.run_plan('Search saved PDFs over every reporting period.',[{'operation':'report_open','time_ref':'all','report_scope':'all'}])
        self.assertEqual(('all',[]),(p.queries[0].report_scope,p.queries[0].weeks))
    def test_task_link_does_not_imply_a_photo_exists(self):
        from copilot_facts import task_location_answer
        text=task_location_answer({'task_name':'Door hardware','source_task_id':'10','source_records':[{'type':'task_schedule'}]},None,True,True)
        self.assertIn('no submitted photo',text)
    def test_progress_definition_does_not_invent_a_reading(self):
        from copilot_context_guides import focused_guide
        self.assertIn('not 0%',focused_guide('progress','definitions','viewer',True))

class RepresentationContractTests(unittest.TestCase):
    def test_reporting_number_representations_are_equivalent(self):
        from copilot_intent import explicit_week_numbers
        for text,expected in [('week eight',[8]),('the seventh week',[7]),('weeks twenty-one and twenty-second',[21,22]),('weeks 7 and 8',[7,8]),('제7주',[7]),('8주차',[8])]:
            self.assertEqual(expected,explicit_week_numbers(text),text)
    def test_number_words_without_reporting_label_are_not_week_slots(self):
        from copilot_intent import explicit_week_numbers
        self.assertEqual([],explicit_week_numbers('eight percent of the second wall'))
    def test_a_duration_or_indefinite_week_is_not_a_reporting_index(self):
        from copilot_intent import explicit_week_numbers
        self.assertEqual([],explicit_week_numbers('Search all periods, not just that one week.'))
        self.assertEqual([],explicit_week_numbers('It takes one week.'))
        self.assertEqual([1],explicit_week_numbers('Open the first week.'))
        self.assertEqual([1],explicit_week_numbers('Open week one.'))
    def test_literal_word_week_overrides_selected_and_prior_frame(self):
        c=ContextTests();h=c.history([{'operation':'progress','task_ids':['10'],'weeks':['2025-02-17']}])
        p=c.run_plan('Check the reading in week eight.',[{'operation':'progress','task':'10','task_ref':'named','time_ref':'explicit','weeks':[8],'period_mention':'8주차'}],h)
        self.assertEqual([8],p.queries[0].weeks)
    def test_duplicate_semantic_calls_are_rendered_once(self):
        c=ContextTests();p=c.run_plan('Door hardware dates?',[{'operation':'task_status','task':'10','task_ref':'named','task_mention':'Door hardware','request':'first restatement'}, {'operation':'task_status','task':'10','task_ref':'named','task_mention':'Door hardware','request':'second restatement'}])
        self.assertEqual(1,len(p.queries))
    def test_manager_narrative_contract_is_distinct_from_pdf(self):
        c=ContextTests();h=c.history([{'operation':'task_status','task_ids':['10'],'weeks':['2025-02-17']}])
        replies=iter([{'purpose':'fact','subject':'submission','outcome':'manager_note','standalone':'Door hardware site manager narrative'}, {'queries':[{'operation':'report_open','task':'10','task_ref':'named','time_ref':'context'}]}])
        p,_=resolve('Its manager narrative?',h,c.catalog,date(2025,2,17),date(2025,1,6),{},lambda _: {'content':json.dumps(next(replies))})
        self.assertEqual(('progress','note','10'),(p.queries[0].operation,p.queries[0].answer_detail,p.queries[0].task))

class CompactPlanContractTests(unittest.TestCase):
    def plan(self,question,queries,history=(),relation='new'):
        calls=[]
        def ask(messages,schema):
            calls.append(messages)
            return {'content':json.dumps({'language':'en','relation':relation,'queries':queries})}
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1'}):
            p,_=resolve(question,history,ContextTests.catalog,date(2025,2,17),date(2025,1,6),{},lambda _:None,ask)
        return p,calls
    def test_one_planning_call_contains_no_previous_answer_prose(self):
        h=[{'role':'user','content':'earlier question'}, {'role':'assistant','content':'old response body','dialogue_state':{'frames':[{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}]}}]
        p,calls=self.plan('Its provenance?', [{'operation':'progress','task_ref':'context','time_ref':'context','answer_detail':'provenance'}],h,'followup')
        self.assertEqual(1,len(calls));data=json.loads(calls[0][-1]['content'])
        self.assertNotIn('recent_dialogue',data['context']);self.assertNotIn('old response body',calls[0][-1]['content'])
        self.assertEqual(('10',['2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_carryover_population_does_not_require_one_task_from_list(self):
        h=ContextTests().history([{'operation':'schedule','task_ids':['10','20'],'weeks':['2025-02-24']}])
        p,_=self.plan('Only continuing items.',[{'operation':'schedule','task_ref':'none','time_ref':'context','scope':'continuing'}],h,'followup')
        self.assertEqual(('schedule','continuing'),(p.queries[0].operation,p.queries[0].scope))
    def test_unrequested_final_filter_is_removed(self):
        p,_=self.plan('Inspect saved report photos.',[{'operation':'report_task_photos','report_mode':'final','mode_ref':'unspecified'}])
        self.assertEqual(('all',False),(p.queries[0].report_mode,p.queries[0].report_mode_verified))
    def test_explicit_mode_is_verified_before_inheritance(self):
        p,_=self.plan('Open the final PDF.',[{'operation':'report_open','report_mode':'final','mode_ref':'explicit','report_mode_mention':'final'}])
        self.assertTrue(p.queries[0].report_mode_verified)
        h=ContextTests().history([{'operation':'report_open','report_mode':'final','report_mode_verified':True,'weeks':['2025-02-17'],'task_ids':[]}])
        q,_=self.plan('The same for week eight.',[{'operation':'report_open','time_ref':'explicit','weeks':[8],'mode_ref':'context'}],h,'followup')
        self.assertEqual(('final',True,[8]),(q.queries[0].report_mode,q.queries[0].report_mode_verified,q.queries[0].weeks))
    def test_legacy_unverified_mode_does_not_turn_into_a_constraint(self):
        h=ContextTests().history([{'operation':'report_open','report_mode':'final','weeks':['2025-02-17'],'task_ids':[]}])
        p,_=self.plan('Inspect that report.',[{'operation':'report_open','mode_ref':'context','time_ref':'context'}],h,'followup')
        self.assertEqual('all',p.queries[0].report_mode)

class ContextIntegrationTests(unittest.TestCase):
    def test_resolved_frame_is_saved_and_used_in_next_model_request(self):
        from aloha_fixture import Fixture
        f=Fixture();self.addCleanup(f.close);f.observe(value=.5,index=4)
        def response(messages):
            data=json.loads(messages[-1]['content']);frames=data['context']['frames']
            if not frames:q={'operation':'progress','task_ref':'named','task':'1','task_mention':'Drywall installation','time_ref':'selected'}
            else:
                self.assertEqual(['1'],frames[0]['task_ids']);q={'operation':'progress','task_ref':'context','time_ref':'context','answer_detail':'evidence'}
            return {'content':json.dumps({'language':'en','queries':[q]})}
        with patch.dict(os.environ,{'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0'}),patch('project_copilot.qwen_config',return_value={'provider':'gpu'}),patch('project_copilot.call_qwen',side_effect=lambda config,messages,tools:response(messages)):
            a=f.request('POST',f.base+'/copilot/ask',{'message':'Drywall installation progress?','week_start':str(f.start)})
            self.assertEqual(200,a.status_code,a.text)
            b=f.request('POST',f.base+'/copilot/ask',{'message':'What supports that reading?','week_start':str(f.start)})
            self.assertEqual(200,b.status_code,b.text);self.assertIn('50%',b.json()['answer'])

class ConversationalBindingTests(unittest.TestCase):
    def resolve(self,question,query,history):
        calls=[]
        def ask(messages,schema):
            calls.append(messages)
            return {'content':json.dumps({'language':'en','relation':'followup','queries':[query]})}
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_DIALOGUE_MESSAGES':'1'}):
            plan,_=resolve(question,history,ContextTests.catalog,date(2025,2,17),date(2025,1,6),{},lambda _:None,ask)
        return plan,calls
    def history(self):
        return [
          {'role':'user','content':'Door hardware in week eight: recorded percentage?'},
          {'role':'assistant','content':'The recorded figure is 50%.','dialogue_state':{'frames':[{'operation':'progress','task_ids':['10'],'weeks':['2025-02-24']}]}},
          {'role':'user','content':'What is the difference between missing and zero?'},
          {'role':'assistant','content':'Missing does not mean zero.','dialogue_state':{'frames':[{'operation':'guide','task_ids':[],'weeks':['2025-02-17']}]}}]
    def test_actual_dialogue_roles_and_final_request_are_delivered(self):
        h=self.history();p,calls=self.resolve('Who supplied the earlier figure?',{'operation':'progress','task_ref':'context','time_ref':'context','answer_detail':'provenance'},h)
        messages=calls[0]
        self.assertEqual(h[0]['content'],messages[3]['content'])
        self.assertEqual(h[1]['content'],messages[4]['content'])
        self.assertEqual({'role':'user','content':'Who supplied the earlier figure?'},messages[-1])
        self.assertEqual(['system','user','assistant','user','assistant','user','assistant','user'],[m['role'] for m in messages])
        self.assertEqual(('10',['2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_explicit_new_week_replaces_older_subject_period_after_help_detour(self):
        p,_=self.resolve('And week seven for that task?',{'operation':'progress','task_ref':'context','time_ref':'context'},self.history())
        self.assertEqual(('10',[7]),(p.queries[0].task,p.queries[0].weeks))
    def test_multitask_list_stays_ambiguous_even_with_older_single_subject(self):
        h=self.history()+[{'role':'user','content':'List this week.'},{'role':'assistant','content':'Door hardware and Ceiling finish.', 'dialogue_state':{'frames':[{'operation':'schedule','task_ids':['10','20'],'weeks':['2025-02-17']}]}}]
        p,_=self.resolve('What progress for that one?',{'operation':'progress','task_ref':'context','time_ref':'context'},h)
        self.assertEqual(('clarify','task'),(p.queries[0].operation,p.queries[0].needs))
    def test_older_task_reference_selects_its_verified_period(self):
        h=self.history()+[{'role':'user','content':'Ceiling finish dates?'},{'role':'assistant','content':'Dates here.','dialogue_state':{'frames':[{'operation':'task_status','task_ids':['20'],'weeks':['2025-02-17']}]}}]
        p,_=self.resolve('The earlier door task percentage again?',{'operation':'progress','task':'10','task_ref':'context','time_ref':'context'},h)
        self.assertEqual(('10',['2025-02-24']),(p.queries[0].task,p.queries[0].weeks))
    def test_schedule_period_cannot_bind_to_an_unrelated_task_frame(self):
        h=self.history()+[{'role':'user','content':'List week eight.'},{'role':'assistant','content':'The weekly tasks.','dialogue_state':{'frames':[{'operation':'schedule','task_ids':['10','20'],'weeks':['2025-02-24']}]}}]
        p,_=self.resolve('Only its carry-over work.',{'operation':'schedule','time_ref':'explicit','weeks':['2025-02-24'],'context_index':2,'scope':'continuing'},h)
        self.assertEqual(['2025-02-24'],p.queries[0].weeks)
