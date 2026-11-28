import json
import unittest
from unittest.mock import patch
from copilot_related import generate, candidates


class RelatedTests(unittest.TestCase):
    def result(self):
        return {'answer':'Fitting Room Lights 진행률은 100%입니다.',
                'query_plan':{'queries':[{'operation':'progress'}]},
                'source_records':[{'type':'manager_submission','task_name':'Fitting Room Lights'}]}

    def test_model_selects_supported_questions_after_seeing_actual_answer(self):
        result=self.result()
        def ask(messages):
            data=json.loads(messages[-1]['content'])
            self.assertEqual(result['answer'],data['verified_answer'])
            self.assertGreaterEqual(sum('Fitting Room Lights' in q for q in data['candidates']),2)
            return {'content':'{"indices":[0,1]}'}
        output=generate('Fitting Room Lights 진행률은?',result,ask)
        self.assertEqual('qwen_ranked',output['suggestion_source'])
        self.assertEqual(2,len(output['suggestions']))
        self.assertEqual('Fitting Room Lights 진행률은 100%입니다.',result['answer'])

    def test_model_cannot_invent_questions_numbers_or_features(self):
        result=self.result()
        pool=candidates(result,'ko')
        for response in ('{"indices":[99,0]}','{"indices":[0,0]}','{"indices":[true,1]}','{"suggestions":["Floor 진행률은 88%인가요?"]}'):
            output=generate('조명 진행률은?',result,lambda _: {'content':response})
            self.assertEqual('grounded_fallback',output['suggestion_source'])
            self.assertTrue(all(q in pool for q in output['suggestions']))
            self.assertTrue(all('Floor' not in q and '88' not in q for q in output['suggestions']))

    def test_model_failure_preserves_subject_not_answer_keywords(self):
        result=self.result();result['answer']+=' 보고서에도 기록되어 있습니다.'
        output=generate('진행률은?',result,lambda _: (_ for _ in ()).throw(RuntimeError('offline')))
        self.assertTrue(all('Fitting Room Lights' in q for q in output['suggestions']))
        self.assertNotIn('보고서',output['suggestions'][0])

    def test_report_missing_does_not_presuppose_approval_or_pdf(self):
        r={'answer':'전체 주차에 저장된 보고서 PDF가 없어요.', 'query_plan':{'queries':[{'operation':'report_status','report_scope':'all'}]}}
        out=generate('저장된 보고서 있어?',r,lambda _: {'content':'{"indices":[0,1]}'})
        self.assertIn('초안',out['suggestions'][0])
        self.assertIn('필요한 자료',out['suggestions'][1])
        self.assertFalse(any('승인' in q for q in candidates(r,'ko')))

    def test_submission_guide_recommendations_continue_after_instructions(self):
        r={'answer':'사진과 진행률은 현장 제출 화면에서 입력합니다.', 'query_plan':{'queries':[{'operation':'guide','guide_topic':'submission'}]}}
        out=generate('사진과 진행률은 어떻게 제출해?',r,lambda _: {'content':'{"indices":[0,1]}'})
        self.assertIn('제출한 사진',out['suggestions'][0])
        self.assertIn('사유',out['suggestions'][1])
        self.assertNotIn('resubmit_ui',out['suggestion_audit']['selected_facets'])

    def test_source_only_stays_with_archive_capabilities_and_language(self):
        result={'answer':'There is a vision JSON archive.'}
        out=generate('What files are stored?',result,lambda _: {'content':'{"indices":[0,1]}'},language='en',source_only=True)
        self.assertEqual(2,len(out['suggestions']))
        self.assertTrue(all('progress' not in q.lower() for q in out['suggestions']))

    def test_known_state_excludes_confirmed_and_absent_evidence_questions(self):
        from copilot_related import supported_options
        state={'tasks':[{'name':'Fitting Room Lights','completion_confirmed':True,'has_evidence':False,'has_rejection':False}]}
        options,_=supported_options('조명 진행률?',self.result(),'ko',False,[],state)
        self.assertTrue({'completion_status','evidence_access','rejection_history'}.isdisjoint({o['facet'] for o in options}))

    def test_recent_answered_facets_only_apply_to_same_task_and_period(self):
        from copilot_related import supported_options
        r=self.result();r['query_plan']['queries'][0].update(task='39',weeks=[7])
        state={'selected_week_start':'2025-02-17','week_one_start':'2025-01-06'}
        recent=[{'role':'user','content':'조명 일정과 검토 상태는?'},{'role':'assistant','content':'이미 안내함',
                 'query_plan':{'queries':[{'operation':'task_status','task':'39','weeks':[7]}]}}]
        options,_=supported_options('진행률?',r,'ko',False,recent,state)
        self.assertTrue({'planned_dates','completion_status'}.isdisjoint({o['facet'] for o in options}))
        recent[1]['query_plan']['queries'][0]['weeks']=[8]
        options,_=supported_options('진행률?',r,'ko',False,recent,state)
        self.assertIn('planned_dates',{o['facet'] for o in options})

    def test_viewer_missing_report_does_not_get_creation_or_nonexistent_pdf(self):
        from copilot_related import supported_options
        r={'answer':'저장 PDF 없음','query_plan':{'queries':[{'operation':'report_status','report_scope':'all'}]}}
        options,_=supported_options('전체 보고서?',r,'ko',False,[],{'has_report_pdf':False,'can_generate_report':False})
        self.assertTrue({'report_create_ui','photo_audit','report_status_ui'}.isdisjoint({o['facet'] for o in options}))

    def test_recent_dialogue_and_resolved_state_reach_the_same_model_call(self):
        recent=[{'role':'user','content':'이전 질문'},{'role':'assistant','content':'이전 답변'}]
        def ask(messages):
            data=json.loads(messages[-1]['content'])
            self.assertEqual(recent,data['recent_dialogue'])
            self.assertTrue(data['availability']['tasks'][0]['completion_confirmed'])
            return {'content':'{"indices":[0,1]}'}
        out=generate('진행률?',self.result(),ask,recent_history=recent,availability={'tasks':[{'name':'Fitting Room Lights','completion_confirmed':True}]})
        self.assertNotIn('completion_status',out['suggestion_audit']['selected_facets'])

    def test_unresolved_entity_offers_identity_recovery_not_made_up_task_details(self):
        out=generate('Unknown task?',self.result(),lambda _: {'content':'{"indices":[0,1]}'},
                     language='en',availability={'task_query_resolved':False})
        self.assertEqual(['schedule_all','task_identity_ui'],out['suggestion_audit']['selected_facets'])
        self.assertTrue(all('Fitting Room Lights' not in q for q in out['suggestions']))

    def test_completed_rejection_history_does_not_request_another_submission(self):
        from copilot_related import supported_options
        r={'answer':'Historical rejection; work is now confirmed.',
           'query_plan':{'queries':[{'operation':'weekly_rejections'}]}}
        state={'tasks':[{'task':'a','completion_confirmed':True},{'task':'b','completion_confirmed':True}]}
        opts,_=supported_options('Rejected?',r,'en',False,[],state)
        self.assertNotIn('resubmit_ui',{o['facet'] for o in opts})

    def test_recommendations_do_not_bypass_change_request_rights(self):
        from copilot_related import supported_options
        r={'answer':'Access unavailable.', 'query_plan':{'queries':[{'operation':'change_requests'}]}}
        opts,_=supported_options('Requests?',r,'en',False,[],{'can_view_change_requests':False})
        self.assertTrue({'changes_ui','change_attachments_ui','change_submit_ui'}.isdisjoint({o['facet'] for o in opts}))

    def test_open_record_does_not_recommend_the_same_location_again(self):
        from copilot_related import supported_options
        r={'answer':'Open this record using the source button.', 'query_plan':{'queries':[{'operation':'open_record'}]}}
        opts,_=supported_options('Where is the record?',r,'en',False,[],{})
        self.assertTrue({'evidence_ui','information_ui','evidence_access'}.isdisjoint({o['facet'] for o in opts}))

    def test_week_bound_schedule_recommendations_are_standalone(self):
        r={'answer':'Week 8 tasks.', 'query_plan':{'queries':[{'operation':'schedule','weeks':[8]}]}}
        out=generate('Week 8?',r,lambda _: {'content':'{"indices":[0,1]}'},language='en',
                     availability={'week_start':'2025-02-24'})
        self.assertTrue(all('2025-02-24' in q for q in out['suggestions']))

    def test_multi_report_inventory_does_not_select_arbitrary_photo_audit_or_readiness(self):
        from copilot_related import supported_options
        r={'answer':'Several report periods.', 'query_plan':{'queries':[{'operation':'report_status','report_scope':'all'}]},
           'source_records':[{'type':'report_pdf'},{'type':'report_pdf'}]}
        opts,_=supported_options('All reports?',r,'en',False,[],{'pdf_count':2})
        self.assertTrue({'photo_audit','readiness'}.isdisjoint({o['facet'] for o in opts}))


class RelatedIntegrationTests(unittest.TestCase):
    def test_actual_rendered_answer_is_used_and_recommendations_are_saved(self):
        import os
        from aloha_fixture import Fixture
        from test_copilot import plan
        f=Fixture();self.addCleanup(f.close)
        f.observe(value=.5,index=4)
        with patch.dict(os.environ,{'ALO_COPILOT_GROUNDED_FOLLOWUPS':'1'}), \
                patch('project_copilot.qwen_config',return_value={'provider':'gpu'}), \
                patch('project_copilot.check_question_goal',return_value=None), \
                patch('project_copilot.call_qwen',side_effect=[plan('progress',task='1'),{'content':'{"indices":[0,1]}'}]) as qwen:
            r=f.request('POST',f.base+'/copilot/ask',{'message':'Drywall installation 진행률은?','week_start':str(f.start)})
        self.assertEqual(200,r.status_code,r.text)
        body=r.json();self.assertIn('50%',body['answer'])
        self.assertEqual('qwen_ranked',body['suggestion_source'])
        data=json.loads(qwen.call_args.args[1][-1]['content'])
        self.assertEqual(body['answer'],data['verified_answer'])
        saved=f.request('GET',f.base+'/copilot/history?week_start='+str(f.start)).json()
        self.assertEqual(body['suggestions'],saved['turns'][-1]['suggestions'])

class ConversationalRelatedTests(unittest.TestCase):
    def options(self,result,state,history=()):
        import os
        from copilot_related import supported_options
        with patch.dict(os.environ,{'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_DIALOGUE_MESSAGES':'1'}):
            return supported_options('Latest request',result,'en',False,history,state)[0]
    def test_compound_tasks_keep_unanswered_facets_per_subject(self):
        r={'answer':'Door percentage and ceiling dates.', 'query_plan':{'queries':[{'operation':'progress','task':'10','weeks':['2025-02-17']},{'operation':'task_status','task':'20','weeks':['2025-02-17']}]}}
        s={'selected_week_start':'2025-02-17','tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','has_progress':True},{'task':'20','name':'Ceiling finish','week_start':'2025-02-17','has_progress':False}]}
        opts=self.options(r,s)
        self.assertTrue(any(o.get('subject')=='10' and o['facet']=='planned_dates' for o in opts))
        self.assertTrue(any(o.get('subject')=='20' and o['facet']=='progress' for o in opts))
        self.assertFalse(any(o.get('subject')=='10' and o['facet']=='progress' for o in opts))
        self.assertTrue(all(o.get('subject') and ('Door hardware' in o['question'] or 'Ceiling finish' in o['question']) for o in opts))
    def test_missing_reading_does_not_offer_its_provenance(self):
        r={'answer':'No reading.','query_plan':{'queries':[{'operation':'progress','task':'10','weeks':['2025-02-17']}]}}
        opts=self.options(r,{'tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','has_progress':False}]})
        self.assertNotIn('progress_provenance',{o['facet'] for o in opts})
    def test_confirmed_hq_state_is_readable_when_user_has_only_seen_progress(self):
        r={'answer':'100%.','query_plan':{'queries':[{'operation':'progress','task':'10','weeks':['2025-02-17']}]}}
        opts=self.options(r,{'tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','completion_confirmed':True,'has_progress':True}]})
        self.assertIn('completion_status',{o['facet'] for o in opts})
    def test_exhausted_subject_does_not_get_unrelated_padding(self):
        import os
        r={'answer':'No more details.','query_plan':{'queries':[{'operation':'progress','task':'10','weeks':['2025-02-17']}]}}
        h=[{'role':'assistant','content':'Done','query_plan':{'queries':[{'operation':'task_status','task':'10','weeks':['2025-02-17']},{'operation':'open_record','task':'10','weeks':['2025-02-17']},{'operation':'progress','task':'10','weeks':['2025-02-17'],'answer_detail':'provenance'},{'operation':'progress','task':'10','weeks':['2025-02-17'],'answer_detail':'note'}]}}]
        with patch.dict(os.environ,{'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_DIALOGUE_MESSAGES':'1'}), patch('copilot_related.supported_options',return_value=([],set())):
            out=generate('Latest request',r,lambda _: (_ for _ in ()).throw(AssertionError('No unrelated rank call')),language='en',recent_history=h,availability={'selected_week_start':'2025-02-17','tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','has_progress':False,'has_evidence':False,'has_rejection':False,'has_manager_report':False}]})
        self.assertLess(len(out['suggestions']),2)
        self.assertFalse(any('history' in q.lower() or 'capabilities' in q.lower() for q in out['suggestions']))

class RequestRelatedTests(unittest.TestCase):
    def options(self,q,state=None,history=()):
        import os
        from copilot_related import supported_options
        result={'answer':'Verified response','query_plan':{'queries':[q]}}
        with patch.dict(os.environ,{'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_DIALOGUE_MESSAGES':'1','ALO_COPILOT_REQUEST_CONTRACT':'1'}):
            return supported_options('latest',result,'en',False,history,state or {})[0]
    def test_provider_named_in_reading_is_not_recommended_again(self):
        opts=self.options({'operation':'progress','semantic_target':'manager_progress','task':'10','weeks':['2025-02-17']},
            {'tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','has_progress':True,'has_manager_report':True}]})
        self.assertTrue({'progress_provenance','guide_submission'}.isdisjoint({o['facet'] for o in opts}))
    def test_missing_report_does_not_assert_missing_photos(self):
        opts=self.options({'operation':'report_open','weeks':['2025-02-17']},{'week_start':'2025-02-17','has_report_pdf':False,'can_generate_report':False})
        self.assertTrue({'submit_missing_ui','report_access','report_create_ui'}.isdisjoint({o['facet'] for o in opts}))
        self.assertIn('readiness',{o['facet'] for o in opts})
    def test_all_period_inventory_does_not_invent_a_single_readiness_week(self):
        opts=self.options({'operation':'report_open','report_scope':'all'},{'has_report_pdf':False})
        self.assertNotIn('readiness',{o['facet'] for o in opts})
    def test_final_pdf_does_not_recommend_creating_that_final_again(self):
        opts=self.options({'operation':'report_open','report_mode':'final','weeks':['2025-02-17']},{'has_report_pdf':True,'pdf_count':1})
        self.assertNotIn('readiness',{o['facet'] for o in opts})
    def test_permissions_do_not_mark_all_report_guidance_answered(self):
        from copilot_related import answered_facets
        self.assertEqual({'report_permissions'},answered_facets({'operation':'guide','guide_topic':'reports','guide_focus':'permissions'}))
    def test_global_permission_answer_stays_answered_when_week_changes(self):
        h=[{'role':'assistant','content':'HQ required.','query_plan':{'queries':[{'operation':'guide','guide_topic':'reports','guide_focus':'permissions','weeks':['2025-02-17']}]}}]
        opts=self.options({'operation':'report_open','weeks':['2025-02-24']},{'has_report_pdf':False},h)
        self.assertNotIn('report_permissions',{o['facet'] for o in opts})
    def test_capabilities_are_not_immediately_repeated(self):
        self.assertNotIn('capabilities',{o['facet'] for o in self.options({'operation':'capabilities'})})
    def test_schedule_answer_does_not_drift_to_generic_submission_steps(self):
        self.assertNotIn('guide_submission',{o['facet'] for o in self.options({'operation':'schedule','weeks':['2025-02-17']})})
    def test_current_hq_status_is_not_labelled_as_two_historical_week_states(self):
        opts=self.options({'operation':'compare_progress','task':'10','weeks':['2025-02-17','2025-02-24']},
            {'tasks':[{'task':'10','name':'Door hardware','week_start':d,'has_progress':True} for d in ['2025-02-17','2025-02-24']]})
        text=next(o['question'] for o in opts if o['facet']=='completion_status')
        self.assertNotIn('2025-02-',text)
    def test_a_manager_narrative_that_names_its_provider_does_not_repeat_provenance(self):
        opts=self.options({'operation':'progress','semantic_target':'manager_report_text','answer_detail':'note','task':'10','weeks':['2025-02-17']},
            {'tasks':[{'task':'10','name':'Door hardware','week_start':'2025-02-17','has_progress':True,'has_manager_report':True}]})
        self.assertNotIn('progress_provenance',{o['facet'] for o in opts})
    def test_all_period_inventory_stays_answered_after_a_guide_detour(self):
        h=[{'role':'assistant','content':'No PDFs in any period.','query_plan':{'queries':[{'operation':'report_open','report_scope':'all'}]}}]
        opts=self.options({'operation':'guide','guide_topic':'reports','guide_focus':'steps','weeks':['2025-02-24']},{'has_report_pdf':False},h)
        self.assertNotIn('report_inventory',{o['facet'] for o in opts})
