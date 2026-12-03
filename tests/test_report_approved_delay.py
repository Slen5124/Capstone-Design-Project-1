"""An applied extension reads as approved without changing work completion."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer


def payload():
    return {'site_code': 'brea', 'site_name': 'Brea', 'week': 7,
            'schedule_version': 'v001', 'period_start': '2025-02-17',
            'period_end': '2025-02-23', 'tasks': [{
                'task_id': '36', 'source_task_id': '36',
                'task_name': 'Metal Panel/Glazing Lead Time', 'source': 'manager',
                'planned_start': '2025-02-05', 'planned_finish': '2025-03-07',
                'photos': [{'date': '2025-02-05', 'file_id': 'photo36',
                            'progress_percent': 75, 'description': 'Remaining delivery work.'}]}],
            'extension_requests': [{
                'request_id': 'request36', 'task_id': '36',
                'task_name': 'Metal Panel/Glazing Lead Time', 'request_type': 'extension',
                'status': 'accepted', 'application_status': 'applied',
                'applied_at': '2026-12-02T16:34:42+00:00',
                'decided_at': '2026-12-02T16:34:40+00:00',
                'original_start': '2025-02-05', 'original_finish': '2025-03-04',
                'current_start': '2025-02-05', 'current_finish': '2025-03-07',
                'proposed_start': '2025-02-05', 'proposed_finish': '2025-03-07',
                'reason': 'Remaining shipment needs three additional days.'}]}


def report(tmp_path, data=None):
    return Renderer(data or payload(), tmp_path / 'report.pdf', lambda _: None)


def status_row(renderer):
    rows = []
    renderer.table_pages = lambda *args, **kwargs: rows.extend(args[3])
    renderer.status()
    return rows[0]


def page_text(renderer):
    renderer.c.save()
    return ' '.join(' '.join(page.extract_text().split()) for page in PdfReader(renderer.out).pages)


def test_applied_extension_is_explicit_in_status_without_changing_progress(tmp_path):
    data = payload()
    before = deepcopy(data)
    row = status_row(report(tmp_path, data))
    assert row[3] == '75%'
    assert row[4] == 'Extension approved'
    assert '03.07' in row[1]
    assert data == before


@pytest.mark.parametrize('change', [
    {'status': 'pending'}, {'status': 'rejected'}, {'status': 'applied'},
    {'application_status': 'not_applied'}, {'applied_at': None},
    {'request_type': 'work'}, {'request_type': 'schedule'}, {'task_id': 'other'},
])
def test_only_the_matching_applied_extension_changes_the_status(tmp_path, change):
    data = payload()
    data['extension_requests'][0].update(change)
    assert status_row(report(tmp_path, data))[4] == 'Incomplete'


def test_new_pending_request_does_not_inherit_an_older_approval(tmp_path):
    data = payload()
    data['extension_requests'].append({**data['extension_requests'][0],
        'request_id': 'later', 'status': 'pending',
        'application_status': 'not_applied', 'applied_at': None})
    assert status_row(report(tmp_path, data))[4] == 'Incomplete'


def test_completed_work_keeps_completion_status(tmp_path):
    data = payload()
    data['tasks'][0]['completion_confirmed'] = True
    assert status_row(report(tmp_path, data))[4] == 'Completed'


def test_manager_detail_and_followup_name_the_approved_extension(tmp_path):
    renderer = report(tmp_path)
    labels = []
    renderer.text = lambda x, y, value, *args, **kwargs: labels.append(str(value))
    renderer.image = lambda *args, **kwargs: None
    renderer.detail(renderer.tasks[0], 2)
    assert 'EXTENSION APPROVED - SEE SECTION 04' in labels
    assert not any('CHANGE REQUEST / ACCEPTED' in label for label in labels)
    labels.clear()
    renderer.manager_notes(renderer.tasks[0], {}, 560, 184, 244, 282)
    assert 'EXTENSION APPROVED - SEE SECTION 04' in labels


def test_fully_applied_extension_form_and_overview_say_approved(tmp_path):
    renderer = report(tmp_path)
    renderer.overview()
    renderer.extension_form(4)
    text = page_text(renderer)
    assert 'Extension approved' in text
    assert '04 Schedule extension approval' in text
    assert '2025-03-04' in text and '2025-03-07' in text
    assert '[x] Approved' in text and '[x] Applied to schedule' in text


def test_pending_or_mixed_requests_keep_the_request_heading(tmp_path):
    data = payload()
    data['extension_requests'].append({**data['extension_requests'][0],
        'request_id': 'pending', 'status': 'pending',
        'application_status': 'not_applied', 'applied_at': None})
    renderer = report(tmp_path, data)
    renderer.extension_form(4)
    text = page_text(renderer)
    assert '04 Schedule extension request' in text
    assert '04 Schedule extension approval' not in text
