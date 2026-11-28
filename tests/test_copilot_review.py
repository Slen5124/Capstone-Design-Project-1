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
