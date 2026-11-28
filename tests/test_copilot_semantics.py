import json,os,unittest
from datetime import date
from unittest.mock import patch
from copilot_context import resolve
from copilot_semantics import SemanticQuery,capability
from copilot_review import review_plan
from copilot_intent import QuestionPlan,QueryPlan

class SemanticContractTests(unittest.TestCase):
    catalog=[('10','Door hardware',None,())]
    history=[{'role':'assistant','content':'earlier response','dialogue_state':{'frames':[{'operation':'progress','semantic_target':'manager_progress','task_ids':['10'],'weeks':['2025-02-17']}]}}]
    def resolve(self,q,queries,relation='new',history=None):
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_SEMANTIC_PLAN':'1'}):
            return resolve(q,self.history if history is None else history,self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _: {'content':json.dumps({'relation':relation,'queries':queries})})[0]
    def test_hq_confirmation_has_a_single_unambiguous_handler(self):
        q=SemanticQuery(requested_answer='hq_completion_state',operation='progress')
        self.assertEqual('task_status',q.operation)
        self.assertEqual('manager',SemanticQuery(requested_answer='manager_progress').progress_source)
    def test_task_narrative_cannot_become_a_pdf_lookup(self):
        q=SemanticQuery(requested_answer='manager_report_text',operation='report_open')
        self.assertEqual(('progress','note'),(q.operation,q.answer_detail))
    def test_whole_population_is_not_a_carryover_subset(self):
        q=SemanticQuery(requested_answer='scheduled_task_count',scope='continuing')
        self.assertEqual(('schedule','count','all'),(q.operation,q.list_mode,q.scope))
        self.assertEqual('continuing',capability('scheduled_task_list','carried_from_before_period')['scope'])
    def test_missing_goal_preserves_the_named_task(self):
        p=self.resolve('Door hardware?', [{'requested_answer':'clarification','needs':'goal','task':'10','task_ref':'named','task_mention':'Door hardware'}])
        self.assertEqual(('clarify','10'),(p.queries[0].operation,p.queries[0].task))
    def test_unrequested_pending_filter_cannot_hide_applied_requests(self):
        p=self.resolve('All extension requests.',[{'requested_answer':'schedule_change_records','time_ref':'all','change_status':'pending','filter_ref':'unspecified'}])
        self.assertEqual('all',p.queries[0].change_status)
    def test_user_supplied_period_wins_over_model_missing_flag(self):
        p=self.resolve('Progress for week four?', [{'requested_answer':'manager_progress','task_ref':'context','time_ref':'missing'}])
        self.assertEqual(('progress',[4]),(p.queries[0].operation,p.queries[0].weeks))
    def test_schema_exposes_the_requested_answer_before_handler_selection(self):
        def ask(messages,schema):
            props=schema['$defs']['SemanticQuery']['properties']
            self.assertIn('requested_answer',props);self.assertNotIn('operation',props)
            return {'content':json.dumps({'relation':'followup','queries':[{'requested_answer':'hq_completion_state','task_ref':'context','time_ref':'context'}]})}
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_SEMANTIC_PLAN':'1'}):
            p,_=resolve('Has it been confirmed?',self.history,self.catalog,date(2025,2,17),date(2025,1,6),{},lambda _:None,ask)
        self.assertEqual(('task_status','10'),(p.queries[0].operation,p.queries[0].task))
    def test_review_correction_maps_semantic_result_to_handler(self):
        initial=QuestionPlan(queries=[QueryPlan(operation='progress',semantic_target='manager_progress',task='10',weeks=['2025-02-17'])])
        response={'expected_answer':'HQ confirmation status','answers_request':False,'correction':{'relation':'followup','queries':[{'requested_answer':'hq_completion_state','operation':'progress','task_ref':'context','time_ref':'context'}]}}
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_SEMANTIC_PLAN':'1'}):
            p,audit=review_plan('Has HQ confirmed it?',{'answer':'Manager reported 100%.','query_plan':initial.model_dump()},initial,self.history,self.catalog,date(2025,2,17),date(2025,1,6),{},lambda *_:{'content':json.dumps(response)})
        self.assertEqual('task_status',p.queries[0].operation);self.assertEqual('replanned',audit['decision'])
