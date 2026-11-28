import json,os,unittest
from datetime import date
from unittest.mock import patch
from copilot_review import review_plan
from copilot_intent import QuestionPlan,QueryPlan

class ReviewTests(unittest.TestCase):
    def run_review(self,reply,question='Is HQ completion confirmed?'):
        initial=QuestionPlan(queries=[QueryPlan(operation='progress',task='10',weeks=['2025-02-17'])])
        result={'answer':'The manager reported 100%.','query_plan':initial.model_dump()}
        history=[{'role':'assistant','content':'earlier', 'dialogue_state':{'frames':[{'operation':'progress','task_ids':['10'],'weeks':['2025-02-17']}]}}]
        with patch.dict(os.environ,{'ALO_COPILOT_SINGLE_PLAN':'1'}):
            return review_plan(question,result,initial,history,[('10','Door hardware',None,())],date(2025,2,17),date(2025,1,6),{'role':'viewer'},lambda *_:reply)
    def test_accepted_reply_is_not_retrieved_again(self):
        plan,audit=self.run_review({'content':json.dumps({'answers_request':True})})
        self.assertIsNone(plan);self.assertEqual('accepted',audit['decision'])
    def test_semantic_correction_uses_original_compiler_and_context(self):
        response={'answers_request':False,'mismatch':'Reported progress is not confirmation.', 'correction':{'language':'en','relation':'followup','queries':[{'operation':'task_status','task_ref':'context','time_ref':'context'}]}}
        plan,audit=self.run_review({'content':json.dumps(response)})
        self.assertEqual(('task_status','10',['2025-02-17']),(plan.queries[0].operation,plan.queries[0].task,plan.queries[0].weeks))
        self.assertEqual('replanned',audit['decision'])
    def test_review_cannot_override_literal_user_period(self):
        response={'answers_request':False,'correction':{'relation':'followup','queries':[{'operation':'progress','task_ref':'context','time_ref':'explicit','weeks':[8],'period_mention':'week 8'}]}}
        plan,_=self.run_review({'content':json.dumps(response)},question='Progress for week 4?')
        self.assertEqual([4],plan.queries[0].weeks)
    def test_invalid_correction_preserves_existing_verified_reply(self):
        plan,audit=self.run_review({'content':'{"answers_request":false,"correction":{"arbitrary_sql":"DROP"}}'})
        self.assertIsNone(plan);self.assertEqual('invalid_review_preserved',audit['decision'])
    def test_function_result_is_validated(self):
        reply={'tool_calls':[{'function':{'name':'review_request','arguments':json.dumps({'answers_request':True})}}]}
        self.assertEqual('accepted',self.run_review(reply)[1]['decision'])
    def test_reviewer_failure_does_not_delete_original_facts(self):
        plan,audit=self.run_review(None)
        self.assertIsNone(plan);self.assertEqual('review_unavailable_preserved',audit['decision'])

class ResolvedOriginalSourceTests(unittest.TestCase):
    def test_explicit_submission_version_does_not_open_the_latest_replacement(self):
        from aloha_fixture import Fixture
        f=Fixture();self.addCleanup(f.close)
        original=f.submit(photos=[f.photo()])
        f.submit(progress=100,photos=[f.photo()])
        result={'relation':'new','queries':[{'requested_answer':'original_task_evidence','task':'4','task_ref':'named','task_mention':'ID 4','time_ref':'selected','submission_attempt':1,'attempt_mention':'attempt 1'}]}
        env={'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_SEMANTIC_PLAN':'1','ALO_COPILOT_REVIEW_PLAN':'0','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0'}
        with patch.dict(os.environ,env),patch('project_copilot.qwen_config',return_value={'provider':'gpu'}),patch('project_copilot.call_qwen',return_value={'content':json.dumps(result)}):
            answer=f.request('POST',f.base+'/copilot/ask',{'message':'Open submission attempt 1 for ID 4.','week_start':str(f.start)})
        self.assertEqual(200,answer.status_code,answer.text)
        refs=[r for r in answer.json()['source_records'] if r['type']=='manager_submission']
        self.assertEqual([original['id']],[r['record_id'] for r in refs])
        self.assertEqual(1,refs[0]['submission_attempt'])
    def test_bound_task_source_keeps_rejected_original_after_replacement(self):
        from aloha_fixture import Fixture
        from uuid import uuid4
        f=Fixture();self.addCleanup(f.close)
        task_path=f.base+'/tasks/'+str(f.tasks['manager'])
        original=f.submit(photos=[f.photo()])
        review_id=str(uuid4())
        rejected=f.request('POST',task_path+'/reviews',{'id':review_id,'target_event_id':original['id'],'outcome':'reject','body':'Closer photo required.'})
        self.assertEqual(201,rejected.status_code,rejected.text)
        f.submit(progress=100,photos=[f.photo()])
        replies=iter([
            {'language':'en','relation':'new','queries':[{'operation':'rejection_reason','task':'4','task_ref':'named','task_mention':'ID 4','time_ref':'selected'}]},
            {'language':'en','relation':'followup','queries':[{'operation':'open_record','task_ref':'context','time_ref':'context'}]}])
        env={'ALO_COPILOT_CONTEXT_PLANNER':'1','ALO_COPILOT_SINGLE_PLAN':'1','ALO_COPILOT_REVIEW_PLAN':'0','ALO_COPILOT_GROUNDED_FOLLOWUPS':'0'}
        with patch.dict(os.environ,env),patch('project_copilot.qwen_config',return_value={'provider':'gpu'}),patch('project_copilot.call_qwen',side_effect=lambda *_:{'content':json.dumps(next(replies))}):
            a=f.request('POST',f.base+'/copilot/ask',{'message':'Why was ID 4 rejected?','week_start':str(f.start)})
            self.assertEqual(200,a.status_code,a.text)
            b=f.request('POST',f.base+'/copilot/ask',{'message':'Open that original rejection record.','week_start':str(f.start)})
            self.assertEqual(200,b.status_code,b.text)
        records=b.json()['source_records']
        self.assertIn(review_id,[r.get('review_id') for r in records])
        self.assertEqual(review_id,records[0]['review_id'])
