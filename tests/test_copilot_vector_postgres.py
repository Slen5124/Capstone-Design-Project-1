"""Opt-in real PostgreSQL + real BGE-M3 test in a disposable loopback database.

Requires ALO_TEST_DISPOSABLE_DB=1 and ALO_TEST_PGVECTOR_URL, db name ending _test.
No AWS connection is accepted. Qwen planning alone is mocked in the API check.
"""
import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

import aloha_fixture
from copilot_history import begin, finish
import copilot_search
import copilot_vector
from copilot_vector_worker import run_once


@unittest.skipUnless(os.getenv('ALO_TEST_DISPOSABLE_DB') == '1', 'Explicit disposable PostgreSQL required')
class PostgresVectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = make_url(os.environ['ALO_TEST_PGVECTOR_URL'])
        if cls.url.host not in {'127.0.0.1', 'localhost'} or not cls.url.database.endswith('_test'):
            raise ValueError('Tests accept only disposable loopback databases ending _test')
        cls.admin = create_engine(cls.url, connect_args={'connect_timeout': 3})
        migration = Path(__file__).resolve().parents[1] / 'src/backend/migrations/copilot_semantic_search.sql'
        with cls.admin.connect() as c:
            c.connection.driver_connection.execute(migration.read_text(encoding='utf-8'))
            c.commit()

    @classmethod
    def tearDownClass(cls): cls.admin.dispose()

    def setUp(self):
        self.namespace = 'semantic_test_' + uuid4().hex
        with self.admin.begin() as c: c.execute(text('CREATE SCHEMA ' + self.namespace))
        self.addCleanup(self.drop_namespace)
        env = patch.dict(os.environ, {'ALO_ENABLE_COPILOT': '1', 'ALO_ENABLE_WEEKLY_REPORTS': '1',
            'ALO_COPILOT_SEMANTIC_SEARCH': '1', 'ALO_COPILOT_EMBED_VERSION': 'bge-m3-local-test-v1',
            'ALO_COPILOT_EMBED_URL': 'http://127.0.0.1:11434/api/embed', 'ALO_COPILOT_EMBED_TIMEOUT': '10'})
        env.start(); self.addCleanup(env.stop)
        engine = create_engine(self.url, connect_args={'options': '-csearch_path=' + self.namespace + ',public'})
        with patch('aloha_fixture.create_engine', return_value=engine): self.f = aloha_fixture.Fixture()
        self.addCleanup(self.f.close)
        self.service = self.f.app.state.project_service
        self.actor = {'user_id': str(self.f.hq), 'organization_id': str(self.f.hq_org)}
        self.turns = []

    def drop_namespace(self):
        with self.admin.begin() as c:
            c.execute(text('DROP SCHEMA ' + self.namespace + ' CASCADE'))
            if hasattr(self, 'turns') and self.turns:
                from sqlalchemy import bindparam
                c.execute(text('DELETE FROM copilot_search.turn_embeddings WHERE turn_id IN :ids')
                    .bindparams(bindparam('ids', expanding=True)), {'ids': self.turns})

    def save(self, question, answer, actor=None, week=None):
        ctx, document, *_ = begin(self.service, self.f.code, actor or self.actor, self.f.schedule,
            week or self.f.start, SimpleNamespace(request_id=uuid4(), message=question, page='site'))
        saved, file_id = finish(self.service, actor or self.actor, document, result={'answer': answer})
        self.turns.append(saved['request_id'])
        copilot_search.record(self.service, ctx, saved, file_id)
        return ctx, saved

    def test_real_bge_retrieval_scope_reindex_and_source_revalidation(self):
        ctx, saved = self.save('디퓨저 설치가 늦어진 이유', '냉난방 디퓨저는 자재 납품 지연으로 착수가 밀렸습니다.')
        other_actor = {'user_id': str(self.f.field), 'organization_id': str(self.f.org)}
        self.save('디퓨저 지연 이유', '다른 사용자의 비공개 대화', actor=other_actor)
        self.assertEqual(2, run_once(self.service)['indexed'])
        self.assertEqual(0, run_once(self.service)['indexed'])
        for question in ('환기구 작업이 늦게 시작된 이유 기억해?', 'Why did the HVAC diffuser work start late?'):
            hits = copilot_search.search(self.service, ctx, question, [])
            self.assertEqual([saved['request_id']], [h['request_id'] for h in hits])
        self.assertEqual([], copilot_search.search(self.service, ctx, 'HVAC diffuser delay', [saved['request_id']]))
        for alternative in ({**ctx, 'organization_id': uuid4()},
                            {**ctx, 'site': {**ctx['site'], 'id': self.f.other_site}},
                            {**ctx, 'schedule': {'id': uuid4()}}):
            self.assertEqual([], copilot_search.search(self.service, alternative, 'HVAC diffuser delay', []))
        # Index hits do not bypass a file that is no longer available.
        from sqlalchemy import update
        with self.f.engine.begin() as c:
            archive = self.f.tables['question_archives']
            file_id = c.execute(select(archive.c.archive_file_id).where(
                archive.c.id == UUID(saved['request_id']))).scalar_one()
            c.execute(update(self.f.tables['files']).where(
                self.f.tables['files'].c.id == file_id).values(status='withdrawn'))
        self.assertEqual([], copilot_search.search(self.service, ctx, 'HVAC diffuser delay', []))
        # A stale index must not reveal a deleted archive.
        with self.f.engine.begin() as c:
            c.execute(self.f.tables['question_archives'].delete())
        self.assertEqual([], copilot_search.search(self.service, ctx, 'HVAC diffuser delay', []))

    def test_api_history_uses_vector_search_but_current_facts_use_original_queries(self):
        ctx, saved = self.save('디퓨저 설치가 늦어진 이유', '냉난방 디퓨저는 자재 납품 지연으로 착수가 밀렸습니다.')
        self.assertEqual(1, run_once(self.service)['indexed'])
        # Another week excludes this turn from the automatic recent-five context.
        from datetime import timedelta
        plan = {'content': json.dumps({'language': 'en', 'queries': [{'operation': 'history',
                          'history_topic': 'HVAC diffuser work late'}]})}
        with patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
                patch('project_copilot.check_question_goal', return_value=None), \
                patch('project_copilot.call_qwen', return_value=plan):
            response = self.f.request('POST', self.f.base + '/copilot/ask', {'request_id': str(uuid4()),
                'message': 'What did we say about the HVAC diffuser delay?',
                'week_start': str(self.f.start + timedelta(days=7))})
        self.assertEqual(200, response.status_code, response.text)
        self.assertIn(saved['answer'], response.json()['answer'])
        # Switching off semantics requires no schema or original-file change.
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '0'}):
            self.assertEqual([], copilot_search.search(self.service, ctx, 'HVAC diffuser work late',
                                                      [response.json()['request_id']]))
        # A current progress question still queries the canonical submission, not memory.
        from test_copilot import plan as query_plan
        self.f.submit(progress=100)
        with patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
                patch('project_copilot.check_question_goal', return_value=None), \
                patch('project_copilot.call_qwen', return_value=query_plan('progress', task='4')), \
                patch('copilot_vector.candidates') as recall:
            response = self.f.request('POST', self.f.base + '/copilot/ask', {'request_id': str(uuid4()),
                'message': 'In-Wall Inspection progress?', 'week_start': str(self.f.start)})
        self.assertEqual(200, response.status_code, response.text)
        self.assertIn('100%', response.json()['answer'])
        recall.assert_not_called()
