"""PDF captions must describe the evidence and complete calendar period."""
from pathlib import Path
import sys

import pytest
from PIL import Image
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer


def renderer(tmp_path, start='2025-02-24', end='2025-03-02', tasks=()):
    image = tmp_path / 'photo.jpg'
    Image.new('RGB', (160, 90), 'gray').save(image)
    payload = {'site_code': 'brea', 'week': 8, 'period_start': start,
               'period_end': end, 'tasks': list(tasks)}
    return Renderer(payload, tmp_path / 'report.pdf', lambda _: image)


def pdf_text(report):
    report.c.save()
    return [' '.join(page.extract_text().split()) for page in PdfReader(report.out).pages]


def test_missing_task_pdf_does_not_claim_photo_and_progress_were_submitted(tmp_path):
    task = {'task_id': '36', 'task_name': 'Metal Panel Lead Time', 'source': 'missing',
            'planned_start': '2025-02-05', 'planned_finish': '2025-03-04', 'photos': [],
            'description': 'Previous reporting week: 2025-02-05 / manager 75%'}
    report = renderer(tmp_path, tasks=[task])
    report.detail(task, 1)
    text = pdf_text(report)[0]
    assert 'NOT SUBMITTED' in text
    assert 'No site manager report submitted.' in text
    assert 'Photo and progress were submitted' not in text
    assert 'Previous reporting week: 2025-02-05 / manager 75%' in text


@pytest.mark.parametrize('progress', [0, 75])
def test_photo_and_valid_progress_without_description_keep_truthful_pdf_caption(tmp_path, progress):
    task = {'task_id': '45', 'task_name': 'Hang Drywall', 'source': 'manager',
            'planned_start': '2025-02-18', 'planned_finish': '2025-02-28',
            'photos': [{'file_id': 'photo', 'date': '2025-02-28', 'progress_percent': progress}]}
    report = renderer(tmp_path, tasks=[task])
    report.detail(task, 1)
    text = pdf_text(report)[0]
    assert 'Photo and progress were submitted without a written update.' in text
    assert f'{progress}%' in text


@pytest.mark.parametrize('photo', [{}, {'file_id': 'photo'}, {'progress_percent': 0}])
def test_incomplete_evidence_pdf_never_claims_both_photo_and_progress(tmp_path, photo):
    report = renderer(tmp_path)
    report.page('Missing evidence', 'audit')
    report.manager_notes({'task_id': '36'}, photo, 560, 184, 244, 282)
    assert 'Photo and progress were submitted' not in pdf_text(report)[0]


@pytest.mark.parametrize('start,end,expected', [
    ('2025-02-17', '2025-02-23', '17-23 FEB 2025'),
    ('2025-02-24', '2025-03-02', '24 FEB - 02 MAR 2025'),
    ('2025-12-29', '2026-01-04', '29 DEC 2025 - 04 JAN 2026'),
])
def test_actual_pdf_header_overview_and_detail_keep_calendar_boundaries(tmp_path, start, end, expected):
    report = renderer(tmp_path, start, end)
    report.page('Period audit', 'audit')
    report.overview()
    report.detail_heading({'task_id': '45', 'planned_start': start, 'planned_finish': end}, 'Task period')
    pages = pdf_text(report)
    assert len(pages) == 3
    assert all(f'WEEK 08 / {expected}' in text for text in pages)
    assert f'Week 8 / {expected}' in pages[1]
    assert pages[2].count(expected) == 2  # page header and detail reporting period
