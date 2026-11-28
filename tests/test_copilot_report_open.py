"""Artifact retrieval remains scoped and independent of report approval."""
import os
import unittest
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from aloha_fixture import Fixture
from test_copilot import plan
from copilot_intent import parse_plan


class ReportOpenTests(unittest.TestCase):
    def setUp(self):
        feature = patch.dict(os.environ, {"ALO_ENABLE_COPILOT":"1","ALO_ENABLE_WEEKLY_REPORTS":"1"})
        feature.start(); self.addCleanup(feature.stop)
        self.f = Fixture()
        self.addCleanup(self.f.close)
        self.config = patch('project_copilot.qwen_config', return_value={'provider': 'gpu'})
        self.config.start(); self.addCleanup(self.config.stop)
        self.goal = patch('project_copilot.check_question_goal', return_value=None)
        self.goal.start(); self.addCleanup(self.goal.stop)

    def report(self, revision=1, week=None, mode='draft', site=None, schedule=None, content=None):
        week = week or self.f.start
        fid = self.f.file(content or b'%PDF-1.7\nsynthetic test artifact', 'report_pdf')
        self.f.add('agent_reports', id=uuid4(), site_id=site or self.f.site,
            schedule_id=schedule or self.f.schedule, period_start=week,
            period_finish=week + timedelta(days=4), revision=revision, status='validated',
            generated_at=self.f.now, report_file_id=fid,
            provenance={'kind':'project_weekly_report', 'mode':mode})
        return fid

    def ask(self, message='보고서를 열어볼 수 있게 줘', actor='hq', **kwargs):
        with patch('project_copilot.call_qwen', return_value=plan('report_open', **kwargs)) as qwen:
            result = self.f.request('POST', self.f.base + '/copilot/ask',
                {'message':message, 'request_id':str(uuid4()), 'week_start':str(self.f.start)}, actor)
            for call in qwen.call_args_list:
                self.assertTrue(all(len(m['content'])<=12_000 for m in call.args[1]))
            return result

    def test_latest_readable_draft_has_real_pdf_source_without_approval(self):
        self.report()
        fid = self.report(2)
        result = self.ask().json()
        self.assertIn('초안 2차', result['answer'])
        self.assertIn('보고서 열기', result['answer'])
        record, = result['source_records']
        self.assertEqual(str(fid), record['record_id'])
        self.assertEqual('report_pdf', record['type'])
        self.assertNotIn('http', result['answer'])
        opened = self.f.request('GET', f'/api/v1/sites/{self.f.code}/files/{fid}', actor='viewer')
        self.assertEqual(200, opened.status_code)
        self.assertTrue(opened.content.startswith(b'%PDF-'))

    def test_final_only_does_not_substitute_draft_or_invent_link(self):
        self.report()
        result = self.ask('최종본 보고서 링크 줘', report_mode='final').json()
        self.assertIn('최종본', result['answer'])
        self.assertEqual([], result['source_records'])

    def test_explicit_week_and_english(self):
        week = self.f.start + timedelta(days=7)
        self.report()
        fid = self.report(2, week=week)
        result = self.ask('Please send the week 2 report PDF.', weeks=[2]).json()
        record, = result['source_records']
        self.assertEqual(str(week), record['week_start'])
        self.assertEqual(str(fid), record['record_id'])
        self.assertIn('draft revision 2', result['answer'])

    def test_site_schedule_permissions_and_missing_pdf(self):
        self.report(site=self.f.other_site)
        self.report(2, schedule=uuid4())
        self.assertEqual([], self.ask().json()['source_records'])
        fid = self.report(3)
        other = self.ask(actor='other')
        self.assertIn(other.status_code, (403,404))
        with self.f.engine.begin() as c:
            c.execute(self.f.tables['files'].update().where(self.f.tables['files'].c.id==fid).values(sha256='0'*64))
        result = self.ask().json()
        self.assertIn('기록은 있지만', result['answer'])
        self.assertEqual([], result['source_records'])

    def test_falls_back_only_to_older_valid_pdf_in_the_same_requested_scope(self):
        fid = self.report()
        self.report(2, content=b'not a PDF')
        result = self.ask().json()
        self.assertEqual(str(fid), result['source_records'][0]['record_id'])
        self.assertIn('초안 1차', result['answer'])

    def test_report_tool_ignores_irrelevant_schedule_filter_but_rejects_scope_escape(self):
        import json
        def envelope(**extra):
            return {'content':json.dumps({'language':'en','queries':[{
                'operation':'report_open','weeks':[2],'report_mode':'final',**extra}]})}
        result=parse_plan(envelope(scope='week'))
        self.assertEqual('final',result.queries[0].report_mode)
        self.assertEqual([2],result.queries[0].weeks)
        self.assertIsNone(parse_plan(envelope(site_code='other-site')))
        self.assertIsNone(parse_plan(envelope(report_mode='unknown')))
        guide={'content':json.dumps({'language':'en','queries':[{'operation':'guide','guide_topic':'reports','scope':'week'}]})}
        self.assertEqual('guide',parse_plan(guide).queries[0].operation)

    def test_all_periods_ignores_selected_week_and_irrelevant_task(self):
        fid=self.report(1,week=self.f.start+timedelta(weeks=1))
        later=self.report(2,week=self.f.start+timedelta(weeks=5))
        result=self.ask('7주차에 한정하지 말고 모든 주차의 저장된 보고서가 있는지 확인해줘.',
                        report_scope='all',weeks=[1],task='previous').json()
        self.assertIn('전체 주차',result['answer'])
        self.assertIn('2개 주차',result['answer'])
        self.assertEqual({str(fid),str(later)},{r['record_id'] for r in result['source_records']})

    def test_all_periods_is_scoped_and_filters_mode(self):
        self.report(1,site=self.f.other_site,mode='final')
        self.report(2,schedule=uuid4(),mode='final')
        self.report(3,week=self.f.start+timedelta(weeks=1))
        self.assertEqual([],self.ask(report_scope='all',report_mode='final').json()['source_records'])
        fid=self.report(4,week=self.f.start+timedelta(weeks=2),mode='final')
        result=self.ask(report_scope='all',report_mode='final').json()
        self.assertEqual([str(fid)],[r['record_id'] for r in result['source_records']])

    def test_short_week_followup_narrows_a_previous_all_period_inventory(self):
        self.report()
        fid=self.report(2,week=self.f.start+timedelta(weeks=1))
        self.ask(report_scope='all')
        result=self.ask('2주차는?').json()
        self.assertNotIn('전체 주차',result['answer'])
        self.assertEqual([str(fid)],[r['record_id'] for r in result['source_records']])

    def test_all_periods_missing_differs_from_unreadable(self):
        result=self.ask(report_scope='all').json()
        self.assertIn('전체 주차',result['answer'])
        self.assertEqual([],result['source_records'])
        self.report(content=b'not a PDF')
        result=self.ask(report_scope='all').json()
        self.assertIn('생성 기록은 있지만',result['answer'])
        self.assertEqual([],result['source_records'])

    def test_all_periods_lists_latest_versions_and_bounds_buttons(self):
        for n in range(21):self.report(n+1,week=self.f.start+timedelta(weeks=n))
        result=self.ask('List saved reports for all weeks.',report_scope='all').json()
        self.assertIn('21 saved PDFs',result['answer'])
        self.assertIn('latest 20',result['answer'])
        self.assertEqual(20,len(result['source_records']))
        self.assertNotIn(str(self.f.start),[r['week_start'] for r in result['source_records']])

    def test_all_period_scope_survives_report_plan_normalization(self):
        import json
        result=parse_plan({'content':json.dumps({'queries':[{'operation':'report_open',
            'report_scope':'all','scope':'week','weeks':[7]}]})})
        self.assertEqual('all',result.queries[0].report_scope)
        for operation in ('report_open','report_status'):
            result=parse_plan({'content':json.dumps({'queries':[{'operation':operation,'weeks':['all']}]})})
            self.assertEqual('all',result.queries[0].report_scope)
            self.assertEqual([],result.queries[0].weeks)

    def test_goal_check_receives_the_full_lookup_contract(self):
        self.goal.stop()
        import json
        from project_copilot import check_question_goal
        from copilot_intent import QueryPlan
        context={'selected_week':7,'previous_verified_tasks':[], 'current_question_named_tasks':[],
                 'previous_operations':['report_open'],'recent_questions_latest_first':['Show the week 7 PDF']}
        with patch('project_copilot.call_qwen',return_value={'content':'{"decision":"proceed"}'}) as qwen:
            result=check_question_goal({},'Do any saved reports exist across all periods?',context,
                                       'report_status',QueryPlan(operation='report_status',report_scope='all'))
        self.assertEqual('proceed',result.decision)
        body=json.loads(qwen.call_args.args[1][1]['content'])
        self.assertEqual('all',body['proposed_lookup']['report_scope'])


if __name__ == '__main__':
    unittest.main()
