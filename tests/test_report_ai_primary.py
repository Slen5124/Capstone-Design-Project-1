"""Approved surface context makes an AI task primary without inventing task progress."""
import copy
from pathlib import Path
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer
from report_photo_fixtures import oxblue_card, oxblue_manifest
from report_worker import validate_pdf


@pytest.fixture
def make_report(tmp_path):
    def make(count=1, change=None):
        task = {'task_id': 'task-45', 'source_task_id': '45', 'task_name': 'Hang Drywall',
                'source': 'manager', 'processing_route': 'ai', 'surface_type': 'wall',
                'planned_start': '2025-02-18', 'planned_finish': '2025-02-24',
                'photos': [{'file_id': 'manager-demo', 'date': '2025-02-18',
                            'progress_percent': 100, 'description': 'DEMO manager photo'}],
                'observation_ids': [], 'analyses': []}
        other = {'task_id': 'task-36', 'source_task_id': '36', 'task_name': 'Other manager task',
                 'source': 'manager', 'planned_start': '2025-02-05', 'planned_finish': '2025-03-04',
                 'photos': [{'file_id': 'other-photo', 'date': '2025-02-21',
                             'progress_percent': 75, 'description': 'Other manager update'}]}
        refs = []
        for index, day in enumerate(range(17, 22) if count == 5 else [19]):
            refs.append({'date': f'2025-02-{day}', 'captured_at': f'2025-02-{day}T18:52:07+00:00',
                'candidate_id': f'candidate-{day}', 'photo_file_id': f'original-{day}',
                'location_code': 'oxblue-brea', 'generated_utc': '2026-12-03T00:00:00+00:00',
                'selection_state': 'finalized', 'review_state': 'auto_valid',
                'measurement_scope': 'semantic_detected_surface_union',
                'mapping_role': 'surface_context', 'is_task_progress': False,
                'mapping_context': {'related_task_context': [{'task_id': 'task-45',
                    'surface_type': 'wall', 'mapping_role': 'surface_context', 'is_task_progress': False}]},
                'surfaces': {'wall': {'status': 'estimated', 'held': False,
                    'effective_installed_fraction': [.12, .37, .61, .73, .88743966783][index] if count == 5 else .88743966783,
                    'overlay_file_id': f'wall-{day}'},
                    'ceiling': {'status': 'estimated', 'held': True, 'effective_installed_fraction': None}},
                'artifact_files': [{'artifact_key': 'installation_overlay', 'file_id': 'all-overlay'}]})
        payload = {'site_code': 'brea', 'site_name': 'Brea', 'schedule_version': 'v001', 'week': 7,
            'period_start': '2025-02-17', 'period_end': '2025-02-23', 'tasks': [other, task],
            'daily_site_photos': [oxblue_card({'date': f'2025-02-{d}', 'file_id': f'original-{d}',
                                  'source': 'daily_record'}, 'brea') for d in range(17, 22)],
            'daily_surface_references': list(reversed(refs)), 'extension_requests': []}
        payload['asset_manifest']=oxblue_manifest(payload['daily_site_photos'])
        if change: change(payload, task, refs)
        names = ['manager-demo', 'other-photo', 'all-overlay'] + [f'{prefix}-{d}' for prefix in ('original', 'wall') for d in range(17, 22)]
        files = {}
        for index, name in enumerate(names):
            path = tmp_path / (name + '.png')
            Image.new('RGB', (160, 90), (index * 17 % 255, 70, 130)).save(path)
            files[name] = path
        report = Renderer(payload, tmp_path / 'report.pdf', lambda fid: files[fid])
        return report, task, refs
    return make


@pytest.mark.parametrize('count', [1, 5])
def test_actual_pdf_ai_primary_has_three_pages_original_overlay_and_truthful_history(make_report, count):
    report, task, refs = make_report(count)
    before = copy.deepcopy(report.p)
    images = []
    image = report.image
    def record(fid, *args, **kwargs):
        images.append((report.pages[-1]['kind'], report.pages[-1]['task_id'], fid))
        return image(fid, *args, **kwargs)
    report.image = record
    assert report.tasks[0]['task_id'] == task['task_id']
    manifest = report.build()
    pages = [p for p in manifest['pages'] if p['task_id'] == task['task_id']]
    assert [p['kind'] for p in pages] == ['task_detail', 'ai_surface_overlays', 'ai_surface_history']
    assert [p['title'].split('  ')[0] for p in pages] == ['06.1.1', '06.1.2', '06.1.3']
    reader = PdfReader(report.out)
    text = [' '.join(reader.pages[p['page'] - 1].extract_text().split()) for p in pages]
    latest = refs[-1]
    assert ('task_detail', task['task_id'], latest['photo_file_id']) in images
    assert '88.7%' in text[0] and 'Wall surface' in text[0]
    assert 'OBSERVED SURFACE INSTALLATION RATIO' in text[0]
    assert 'Installed / classified surface pixels' in text[0]
    assert all('not task completion' not in t and 'Eligible surface estimates only' not in t for t in text)
    assert '2026-12-03' in text[0]
    assert all('MANAGER-REPORTED PROGRESS' not in t and 'DEMO' not in t and 'W01' not in t and 'W02' not in t for t in text)
    assert 'manager-demo' not in manifest['asset_ids'] and 'all-overlay' not in manifest['asset_ids']
    overlay_ids = [fid for kind, tid, fid in images if kind == 'ai_surface_overlays' and tid == task['task_id']]
    assert overlay_ids == ([refs[0]['surfaces']['wall']['overlay_file_id']] if count == 1 else
                           [refs[0]['surfaces']['wall']['overlay_file_id'], refs[-1]['surfaces']['wall']['overlay_file_id']])
    assert all(ref['date'] in text[2] for ref in refs)
    assert [text[2].index(ref['date']) for ref in refs] == sorted(text[2].index(ref['date']) for ref in refs)
    assert 'Other manager update' in '\n'.join(p.extract_text() for p in reader.pages)
    overview = reader.pages[1].extract_text()
    assert overview.count('Section 06.1') == 1 and '06.1.AI' not in overview
    assert validate_pdf(report.out.read_bytes(), manifest, report.p) == manifest['page_count']
    assert report.p == before and task['source'] == 'manager' and task['observation_ids'] == []


@pytest.mark.parametrize('confirmed', [False, True])
def test_ai_primary_status_uses_only_surface_value_and_real_completion(make_report, confirmed):
    report, task, _ = make_report(change=lambda p, t, r: t.update(completion_confirmed=confirmed))
    rows = []
    report.table_pages = lambda *args, **kwargs: rows.extend(args[3])
    report.status()
    row = next(row for row in rows if 'ID 45' in row[0])
    assert row[2] == 'AI surface analysis'
    assert row[3] == 'AI wall surface: 88.7%'
    assert row[4] == ('Completed' if confirmed else 'AI observation available')
    assert '100%' not in str(row) and 'Manager progress' not in str(row)


def test_ai_primary_held_day_is_excluded_without_filling_missing_observations(make_report):
    report, _, refs = make_report(5, lambda p, t, r: r[2]['surfaces']['wall'].update(held=True))
    manifest = report.build()
    history = next(p for p in manifest['pages'] if p['kind'] == 'ai_surface_history')
    text = PdfReader(report.out).pages[history['page'] - 1].extract_text()
    assert refs[2]['date'] not in text and refs[0]['date'] in text and refs[-1]['date'] in text


@pytest.mark.parametrize('change', ['held', 'rejected', 'wrong_task', 'wrong_week', 'wrong_route'])
def test_no_approved_matching_surface_keeps_manager_fallback(make_report, change):
    def alter(payload, task, refs):
        if change == 'held': refs[0]['surfaces']['wall']['held'] = True
        elif change == 'rejected': refs[0]['review_state'] = 'rejected'
        elif change == 'wrong_task': refs[0]['mapping_context']['related_task_context'][0]['task_id'] = 'other'
        elif change == 'wrong_week': refs[0]['date'] = '2025-02-24'
        elif change == 'wrong_route': task['processing_route'] = 'manager'
    report, task, _ = make_report(change=alter)
    manifest = report.build()
    task_pages = [p for p in manifest['pages'] if p['task_id'] == task['task_id']]
    assert [p['kind'] for p in task_pages] == ['task_detail']
    text = PdfReader(report.out).pages[task_pages[0]['page'] - 1].extract_text()
    assert 'MANAGER-REPORTED PROGRESS' in text and '100%' in text
    assert 'manager-demo' in manifest['asset_ids']


def test_surface_primary_uses_capture_time_instead_of_candidate_uuid(make_report):
    def alter(payload, task, refs):
        later = copy.deepcopy(refs[0])
        refs[0].update(candidate_id='zzz', captured_at='2025-02-19T18:00:00+00:00')
        later.update(candidate_id='aaa', captured_at='2025-02-19T19:00:00+00:00', photo_file_id='original-21')
        payload['daily_surface_references'] = [later, refs[0]]
    report, task, _ = make_report(change=alter)
    assert report.task_surface_references(task)[-1]['photo_file_id'] == 'original-21'


def test_missing_wall_overlay_does_not_substitute_aggregate_overlay(make_report):
    report, _, _ = make_report(change=lambda p, t, r: r[0]['surfaces']['wall'].pop('overlay_file_id'))
    manifest = report.build()
    page = next(p for p in manifest['pages'] if p['kind'] == 'ai_surface_overlays')
    assert 'Wall overlay unavailable' in PdfReader(report.out).pages[page['page'] - 1].extract_text()
    assert 'all-overlay' not in manifest['asset_ids']


def test_gantt_prioritizes_approved_surface_ai_among_current_tasks(make_report):
    report, task, _ = make_report(change=lambda p, t, r: p['tasks'][0].update(planned_start='2025-02-17'))
    report.gantt('Schedule', 'schedule', list(reversed(report.tasks)), report.start, report.end)
    report.c.save()
    text = PdfReader(report.out).pages[0].extract_text()
    assert text.index(task['task_name']) < text.index('Other manager task')
