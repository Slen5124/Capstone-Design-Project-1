"""Optional semantic lookup preserves the current text-only path and source checks."""
import json
import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy.exc import OperationalError

from aloha_fixture import Fixture
from copilot_history import begin, finish
import copilot_search
import copilot_vector as vectors


class VectorTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'ALO_ENABLE_COPILOT': '1',
            'ALO_ENABLE_WEEKLY_REPORTS': '1', 'ALO_COPILOT_SEMANTIC_SEARCH': '0'})
        env.start(); self.addCleanup(env.stop)

    def test_disabled_never_calls_model_or_database(self):
        with patch('copilot_vector.embed', side_effect=AssertionError('No network')):
            self.assertEqual([], vectors.candidates(object(), 'scope', 'question', []))

    def test_gpu_transport_validates_results_and_falls_back_on_unavailable(self):
        from gpu_embedding import EmbeddingUnavailable
        settings = vectors.Config('http://127.0.0.1:11434/api/embed', 'test-space', provider='gpu')
        with patch('gpu_embedding.request_embedding', return_value=[1.0] * 1024):
            self.assertEqual(1024, len(vectors.embed('example', settings)))
        with patch('gpu_embedding.request_embedding', return_value=[1.0]):
            with self.assertRaises(vectors.Unavailable): vectors.embed('example', settings)
        with patch('gpu_embedding.request_embedding', side_effect=EmbeddingUnavailable('preparing')):
            with self.assertRaises(vectors.Unavailable): vectors.embed('example', settings)

    def test_private_endpoint_and_version_validation(self):
        for url in ('http://external.invalid/embed', 'https://user:secret@local.invalid/embed',
                    'https://local.invalid/embed?secret=value'):
            with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1',
                'ALO_COPILOT_EMBED_URL': url, 'ALO_COPILOT_EMBED_VERSION': 'synthetic-v1'}):
                with self.assertRaises(vectors.Unavailable): vectors.config()
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1', 'ALO_COPILOT_EMBED_VERSION': ''}):
            with self.assertRaises(vectors.Unavailable): vectors.config()

    def test_embedding_rejects_bad_dimensions_nonfinite_and_zero(self):
        invalid = ([1.0], [0.0] * 1024, [float('nan')] * 1024, [10**1000] * 1024,
                   [float('inf')] * 1024, [True] * 1024)
        for value in invalid:
            with self.assertRaises(vectors.Unavailable): vectors.validate_vector(value)
        self.assertEqual([1.0] * 1024, vectors.validate_vector([1.0] * 1024))

    def test_invalid_endpoint_falls_back_without_exposing_it(self):
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1',
                'ALO_COPILOT_EMBED_URL': 'http://secret-host.invalid',
                'ALO_COPILOT_EMBED_VERSION': 'synthetic-v1'}):
            with self.assertLogs('copilot_vector', level='WARNING') as logs:
                self.assertEqual([], vectors.candidates(object(), 'scope', 'question', []))
            self.assertNotIn('secret-host', str(logs.output))

    def test_missing_index_schema_does_not_call_model(self):
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1',
                'ALO_COPILOT_EMBED_VERSION': 'synthetic-v1'}), \
                patch('copilot_vector.scoped_connection', side_effect=OperationalError(None, None, Exception('missing'))), \
                patch('copilot_vector.embed') as embed:
            self.assertEqual([], vectors.candidates(object(), 'scope', 'question', []))
            embed.assert_not_called()

    def test_timeout_preserves_lexical_results_and_original_archive(self):
        fixture = Fixture(); self.addCleanup(fixture.close)
        service = fixture.app.state.project_service
        actor = {'user_id': str(fixture.hq), 'organization_id': str(fixture.hq_org)}
        payload = type('Payload', (), {'request_id': uuid4(), 'message': '조명 사진 검토 이유', 'page': 'site'})()
        ctx, doc, *_ = begin(service, fixture.code, actor, fixture.schedule, fixture.start, payload)
        saved, file_id = finish(service, actor, doc, result={'answer': '조명이 꺼져 있어 새 사진을 요청했습니다.'})
        copilot_search.record(service, ctx, saved, file_id)
        original = list(fixture.root.rglob('*.json'))
        expected = copilot_search.search(service, ctx, '조명 사진 검토', [])
        self.assertTrue(expected)
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1',
                'ALO_COPILOT_EMBED_VERSION': 'synthetic-v1'}), patch('copilot_vector.scoped_connection') as connection:
            with patch('copilot_vector.db_limits'), patch('copilot_vector.embed', side_effect=vectors.Unavailable('timeout')):
                # Use a fake probe that succeeds, then make the embed request fail.
                @contextmanager
                def probe():
                    yield type('Probe', (), {'execute': lambda *args: None})()
                connection.side_effect = lambda *_: probe()
                self.assertEqual(expected, copilot_search.search(service, ctx, '조명 사진 검토', []))
        self.assertEqual(original, list(fixture.root.rglob('*.json')))

    def test_merge_keeps_versions_and_disabled_order(self):
        a, b = (str(uuid4()), str(uuid4()), ''), (str(uuid4()), str(uuid4()), '')
        newer = (a[0], str(uuid4()), '')
        self.assertEqual([a, b], copilot_search.merge_candidates([a, b], []))
        self.assertEqual(3, len(copilot_search.merge_candidates([a, b], [newer])))

    def test_subject_lookup_does_not_trust_unrelated_recent_number(self):
        from datetime import timedelta
        fixture = Fixture(); self.addCleanup(fixture.close)
        service = fixture.app.state.project_service
        actor = {'user_id': str(fixture.hq), 'organization_id': str(fixture.hq_org)}
        for question, answer, week in (
                ('조명 사진 반려 이유', '조명이 꺼져 있어 사진을 다시 요청했습니다.', fixture.start),
                ('프로그램 사용법', '메뉴에서 보고서를 열 수 있습니다.', fixture.start + timedelta(days=7))):
            ctx, doc, *_ = begin(service, fixture.code, actor, fixture.schedule, week,
                type('Payload', (), {'request_id': uuid4(), 'message': question, 'page': 'site'})())
            saved, file_id = finish(service, actor, doc, result={'answer': answer})
            copilot_search.record(service, ctx, saved, file_id)
        plan = {'content': json.dumps({'language': 'ko', 'queries': [{'operation': 'history',
                'history_match': 1, 'history_topic': '조명 사진 반려'}]})}
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1'}), \
                patch('copilot_vector.candidates', return_value=[]), \
                patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
                patch('project_copilot.check_question_goal', return_value=None), \
                patch('project_copilot.call_qwen', return_value=plan):
            response = fixture.request('POST', fixture.base + '/copilot/ask', {'request_id': str(uuid4()),
                'message': '전에 조명 사진이 반려됐던 이유는?', 'week_start': str(week)})
        self.assertEqual(200, response.status_code, response.text)
        self.assertIn('조명이 꺼져 있어 사진을 다시 요청했습니다.', response.json()['answer'])
        self.assertNotIn('메뉴에서 보고서를 열 수 있습니다.', response.json()['answer'])
        # Explicit relative references may still repeat the immediately prior answer.
        plan['content'] = json.dumps({'language': 'ko', 'queries': [{'operation': 'history',
            'history_match': 1, 'history_reference_only': True}]})
        with patch.dict(os.environ, {'ALO_COPILOT_SEMANTIC_SEARCH': '1'}), \
                patch('copilot_search.search', side_effect=AssertionError('No topic search needed')), \
                patch('project_copilot.qwen_config', return_value={'provider': 'gpu'}), \
                patch('project_copilot.check_question_goal', return_value=None), \
                patch('project_copilot.call_qwen', return_value=plan):
            response = fixture.request('POST', fixture.base + '/copilot/ask', {'request_id': str(uuid4()),
                'message': '방금 답변을 다시 보여줘.', 'week_start': str(week)})
        self.assertEqual(200, response.status_code, response.text)
        self.assertIn('조명이 꺼져 있어 사진을 다시 요청했습니다.', response.json()['answer'])
