"""Current schedule decisions retain their actual time in historical reports."""
from datetime import date
from pathlib import Path
import sys

import pytest
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer, ReportDataError


def payload(*, latest=True, long_reason=False):
    task = {'task_id': '36', 'source_task_id': '36',
            'task_name': 'Metal Panel/Glazing Lead Time', 'source': 'manager',
            'planned_start': '2025-02-05', 'planned_finish': '2025-03-07'}
    request = {'request_id': 'request36', 'task_id': '36', 'task_name': task['task_name'],
               'request_type': 'extension', 'original_start': '2025-02-05',
               'original_finish': '2025-03-04', 'current_start': '2025-02-05',
               'current_finish': '2025-03-07', 'proposed_start': '2025-02-05',
               'proposed_finish': '2025-03-07', 'requested_week': 7,
               'reason': 'Remaining shipment requires three more days.' * (12 if long_reason else 1),
               'status': 'accepted', 'application_status': 'applied',
               'decided_at': '2026-12-02T16:34:40+00:00',
               'applied_at': '2026-12-02T16:34:42+00:00', 'applies_from_week': 100,
               'decision_reason': 'User approved the revised delivery date.',
               'decision_timing': 'after_reporting_period'}
    data = {'site_code': 'brea', 'site_name': 'Brea', 'week': 7,
            'schedule_version': 'v001', 'period_start': '2025-02-17',
            'period_end': '2025-02-23', 'tasks': [task],
            'extension_requests': [request], 'next_week_tasks': [task]}
    if latest:
        data.update(schedule_basis='latest_approved', schedule_updated_at='2026-12-03T01:34:42+09:00')
    return data


def make_report(tmp_path, data=None):
    return Renderer(data or payload(), tmp_path / 'report.pdf', lambda _: None)


def text(report):
    report.c.save()
    return [' '.join(page.extract_text().split()) for page in PdfReader(report.out).pages]


def test_overview_identifies_latest_schedule_and_actual_update_time(tmp_path):
    report = make_report(tmp_path)
    report.overview()
    page = text(report)[0]
    assert 'Schedule basis' in page and 'Latest approved schedule' in page
    assert '02 DEC 2026 16:34:42 UTC' in page
    assert '17-23 FEB 2025' in page


def test_both_schedule_pages_show_current_basis_with_context_days(tmp_path):
    report = make_report(tmp_path)
    report.gantt("This week's schedule", 'schedule', report.tasks, report.start, report.end)
    report.gantt("Next week's plan", 'next_week', report.tasks, date(2025, 2, 24), date(2025, 2, 28))
    pages = text(report)
    assert len(pages) == 2
    for page in pages:
        assert 'LATEST APPROVED SCHEDULE' in page and '02 DEC 2026 16:34:42 UTC' in page
        assert '03.07' in page and 'PREV' in page and 'NEXT' in page
    assert '02.16' in pages[0] and '02.24' in pages[0]
    assert '02.23' in pages[1] and '03.03' in pages[1]


@pytest.mark.parametrize('long_reason', [False, True])
def test_late_approval_keeps_real_times_without_future_week_projection(tmp_path, long_reason):
    report = make_report(tmp_path, payload(long_reason=long_reason))
    report.extension_form(4)
    pages = ' '.join(text(report))
    assert '[x] Approved' in pages and '[x] Applied to schedule' in pages
    assert '02 DEC 2026 16:34:40 UTC' in pages
    assert '02 DEC 2026 16:34:42 UTC' in pages
    assert 'Decision recorded' in pages
    assert 'Applied after reporting period' in pages
    assert '2025-03-04' in pages and '2025-03-07' in pages
    assert 'Future reporting week' not in pages and 'Effective from week 100' not in pages
    assert 'Applicable week 100' not in pages


def test_default_report_keeps_previous_schedule_and_extension_display(tmp_path):
    report = make_report(tmp_path, payload(latest=False))
    report.overview()
    report.gantt('Schedule', 'schedule', report.tasks, report.start, report.end)
    report.extension_form(4)
    pages = ' '.join(text(report))
    assert 'Schedule basis' not in pages and 'LATEST APPROVED SCHEDULE' not in pages
    assert 'Future reporting week' in pages and 'Effective from week 100' in pages
    assert 'Approved after reporting period' not in pages


def test_latest_schedule_rejects_ambiguous_update_time(tmp_path):
    data = payload()
    data['schedule_updated_at'] = '2026-12-03T01:34:42'
    report = make_report(tmp_path, data)
    with pytest.raises(ReportDataError, match='schedule update timestamp'):
        report.overview()


def test_later_application_does_not_move_the_original_approval_time(tmp_path):
    data = payload()
    data['extension_requests'][0]['decided_at'] = '2025-02-21T20:10:00+00:00'
    report = make_report(tmp_path, data)
    report.extension_form(4)
    pages = ' '.join(text(report))
    assert '21 FEB 2025 20:10:00 UTC' in pages
    assert '02 DEC 2026 16:34:42 UTC' in pages
    assert 'Applied after reporting period' in pages
    assert 'Approved after reporting period' not in pages
