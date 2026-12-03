"""Actual workflow records survive the material/worker boundary and PDF layout."""
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import insert, select

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/reporting'))
from report_renderer import Renderer
from test_surface_report_material import material_fixture, build_material  # noqa: F401
from test_report_ai_primary import make_report as make_surface_report  # noqa: F401


def report_data():
    return {'site_code': 'brea', 'week': 7, 'schedule_version': 'v001',
            'period_start': '2025-02-17', 'period_end': '2025-02-23',
            'schedule_basis': 'latest_approved', 'tasks': [{
                'task_id': '36', 'task_name': 'Glazing delivery', 'source': 'manager',
                'planned_start': '2025-02-05', 'planned_finish': '2025-03-07',
                'photos': [{'file_id': 'photo', 'date': '2025-02-21',
                            'progress_percent': 75, 'description': 'Shipment inspection pending.'}],
                'submission_history': []}], 'extension_requests': []}


def event(kind, stamp, body='', **extra):
    return {'type': kind, 'recorded_at': stamp, 'body': body, **extra}


def render(tmp_path, data, *, include_form=False):
    image = tmp_path / 'photo.jpg'
    Image.new('RGB', (160, 90), 'gray').save(image)
    renderer = Renderer(data, tmp_path / 'history.pdf', lambda _: image)
    renderer.detail(renderer.tasks[0], 1)
    if include_form:renderer.extension_form(4)
    renderer.c.save()
    pages = PdfReader(renderer.out).pages
    return renderer, [' '.join(page.extract_text().split()) for page in pages]


def request(**extra):
    return {'request_id': 'r36', 'task_id': '36', 'request_type': 'extension',
            'requested_at': '2026-12-02T16:20:00+00:00', 'status': 'accepted',
            'decided_at': '2026-12-02T16:30:00+00:00',
            'applied_at': '2026-12-02T16:34:42+00:00', 'application_status': 'applied',
            'reason': 'Supplier needs three days.', 'decision_reason': 'Shipment release required.',
            **extra}


def test_extension_lifecycle_replaces_false_no_approval_claim_with_actual_times(tmp_path):
    data = report_data()
    data['extension_requests'] = [request()]
    before = deepcopy(data)
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    for label in ['EXTENSION REQUESTED', 'EXTENSION APPROVED', 'SCHEDULE APPLIED',
                  '02 DEC 2026 16:20:00 UTC', '02 DEC 2026 16:30:00 UTC',
                  '02 DEC 2026 16:34:42 UTC', 'After reporting period']:
        assert label in text
    start = text.index('EXTENSION REQUESTED')
    assert start < text.index('EXTENSION APPROVED', start) < text.index('SCHEDULE APPLIED', start)
    assert 'No correction or approval action' not in text
    assert 'ACCEPTED & COMPLETED' not in text
    assert data == before


def test_corrections_resubmissions_and_separate_decisions_follow_actual_instants(tmp_path):
    data = report_data()
    task = data['tasks'][0]
    task['audit_history'] = [
        event('completion_confirm', '2026-12-02T12:04:01Z', 'Completion confirmed.'),
        event('review_reject', '2026-12-02T12:01:00Z', 'Missing delivery label.'),
        event('submission', '2026-12-02T04:00:00-08:00', 'Original shipment photo.'),
        event('resubmission', '2026-12-02T12:02:00Z', 'First corrected label.'),
        event('review_reject', '2026-12-02T12:02:30Z', 'Label remains unreadable.'),
        event('resubmission', '2026-12-02T12:03:00Z', 'Second corrected label.'),
        event('review_accept', '2026-12-02T12:04:00Z', 'Readable label accepted.')]
    task['submission_history'] = [event('submission', '2025-02-21', 'Obsolete coalesced history.')]
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    expected = ['REPORTED', '1st CORRECTION REQUESTED', '1st RESUBMITTED',
                '2nd CORRECTION REQUESTED', '2nd RESUBMITTED', 'EVIDENCE ACCEPTED', 'COMPLETION CONFIRMED']
    # Panel status may repeat the final label; audit rows still retain strict order.
    history = text.index('Recorded action') if 'Recorded action' in text else text.index('EVIDENCE & REVIEW HISTORY')
    start = text.index('REPORTED', history)
    positions = [text.index(label, start) for label in expected]
    assert positions == sorted(positions)
    for body in ['Missing delivery label.', 'Label remains unreadable.',
                 'Readable label accepted.', 'Completion confirmed.']:
        assert body in text
    assert '02 DEC 2026 12:04:00 UTC' in text and '02 DEC 2026 12:04:01 UTC' in text
    assert 'Obsolete coalesced history' not in text
    assert 'LATEST RECORDED ACTION:' in text and 'CURRENT:' not in text


@pytest.mark.parametrize(('change', 'expected', 'absent'), [
    ({'status': 'pending', 'decided_at': None, 'applied_at': None, 'application_status': 'not_applied'},
     'EXTENSION REQUESTED', ['EXTENSION APPROVED', 'EXTENSION REJECTED', 'SCHEDULE APPLIED']),
    ({'status': 'rejected', 'applied_at': None, 'application_status': 'not_applied',
      'decision_reason': 'Supplier has not confirmed dispatch.'},
     'EXTENSION REJECTED', ['EXTENSION APPROVED', 'SCHEDULE APPLIED']),
    ({'request_type': 'work'}, 'WORK CHANGE APPROVED', ['EXTENSION APPROVED', 'SCHEDULE APPLIED']),
    ({'application_status': 'not_applied', 'applied_at': None}, 'EXTENSION APPROVED', ['SCHEDULE APPLIED']),
])
def test_request_status_and_work_type_never_fabricate_approval_or_application(tmp_path, change, expected, absent):
    data = report_data()
    data['extension_requests'] = [request(**change), request(task_id='unrelated', reason='UNRELATED TASK')]
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert expected in text
    assert all(label not in text for label in absent)
    assert 'UNRELATED TASK' not in text
    if change.get('status') == 'rejected':
        assert 'Supplier has not confirmed dispatch.' in text
    if change.get('request_type') == 'work':
        assert 'WORK APPLIED' in text


def test_old_frozen_events_remain_immutable_and_long_reasons_paginate_without_loss(tmp_path):
    data = report_data()
    reason = ' '.join(f'Reason{i:03}' for i in range(300))
    data['tasks'][0]['submission_history'] = [
        event('submission', '2025-02-18T16:00:00Z', 'Initial evidence.'),
        event('review_reject', '2025-02-18T17:00:00Z', reason),
        event('resubmission', '2025-02-19T16:00:00Z', 'Corrected evidence.')]
    before = deepcopy(data)
    renderer, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert any(page['kind'] == 'evidence_history' for page in renderer.pages)
    assert 1 < len(pages) < 10
    assert all(word in text.split() for word in reason.split())
    assert '1st CORRECTION REQUESTED' in text and '1st RESUBMITTED' in text
    assert data == before


def test_many_actions_keep_every_review_and_last_completion_readable(tmp_path):
    data = report_data()
    entries = [event('submission', '2026-12-02T12:00:00Z', 'Initial evidence.')]
    for number in range(1, 13):
        entries.extend([event('review_reject', f'2026-12-02T12:{number:02}:00Z', f'RejectMarker{number:02}'),
                        event('resubmission', f'2026-12-02T12:{number:02}:30Z', f'CorrectionMarker{number:02}')])
    entries.append(event('completion_confirm', '2026-12-02T13:00:00Z', 'CompletionMarker'))
    data['tasks'][0]['audit_history'] = entries
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert len(pages) > 2
    for number in range(1, 13):
        assert f'RejectMarker{number:02}' in text and f'CorrectionMarker{number:02}' in text
    assert '12th CORRECTION REQUESTED' in text and '12th RESUBMITTED' in text
    assert 'CompletionMarker' in pages[-1]


def test_history_uses_controlled_fixture_cleanup_but_preserves_business_conditions(tmp_path):
    data = report_data()
    boilerplate = ('User approved the existing DEMO delivery extension from 04 Mar to 07 Mar 2025. '
                   'Apply the revised finish; preserve the original baseline and actual decision time.')
    data['extension_requests'] = [request(
        historical_demo=True, original_finish='2025-03-04', proposed_finish='2025-03-07',
        reason='[Historical demo; later request used as an example] DEMO: Supplier requires inspection. Mitigation: Expedite inspection.',
        decision_reason=boilerplate)]
    before = deepcopy(data)
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert 'Historical demo' not in text and 'preserve the original baseline' not in text
    assert 'Supplier requires inspection.' in text and 'Revised completion date approved:' in text
    assert data == before
    data['extension_requests'][0]['decision_reason'] = 'Approved only if supplier confirms release.'
    _, pages = render(tmp_path, data)
    assert 'Approved only if supplier confirms release.' in ' '.join(pages)


@pytest.mark.parametrize('marker', ['known_decision', 'explicit_prefix'])
def test_crossweek_fixture_without_week_flag_is_cleaned_in_history_and_approval_form(tmp_path, marker):
    data = report_data()
    boilerplate = ('User approved the existing DEMO delivery extension from 04 Mar to 07 Mar 2025. '
                   'Apply the revised finish; preserve the original baseline and actual decision time.')
    reason = 'DEMO: Supplier requires inspection. Mitigation: Expedite inspection.'
    if marker == 'explicit_prefix':
        reason = '[Historical demo; later request used as an example] ' + reason
    data['extension_requests'] = [request(
        historical_demo=False, original_finish='2025-03-04', proposed_finish='2025-03-07',
        reason=reason, decision_reason=boilerplate, audit_history=[
            event('request_accept', '2026-12-02T16:30:00+00:00', boilerplate)])]
    before = deepcopy(data)
    _, pages = render(tmp_path, data, include_form=True)
    text = ' '.join(pages)
    assert 'Historical demo' not in text and 'DEMO:' not in text
    assert 'preserve the original baseline' not in text and 'User approved the existing' not in text
    assert 'Supplier requires inspection.' in text
    assert 'Expedite inspection.' in pages[-1] and 'Mitigation: Expedite' not in pages[-1]
    assert text.count('Revised completion date approved:') == 2
    assert '02 DEC 2026 16:30:00 UTC' in text
    assert data == before


def test_unflagged_ordinary_demo_product_notes_and_approval_conditions_remain_verbatim(tmp_path):
    data = report_data()
    reason = 'DEMO: Supplier demo samples require inspection. Mitigation: Inspect samples.'
    condition = 'Approved only if supplier confirms release.'
    data['extension_requests'] = [request(
        historical_demo=False, original_finish='2025-03-04', proposed_finish='2025-03-07',
        reason=reason, decision_reason=condition)]
    _, pages = render(tmp_path, data, include_form=True)
    text = ' '.join(pages)
    assert reason in text and condition in text


def test_same_instant_request_events_are_not_duplicated_with_different_offsets(tmp_path):
    data = report_data()
    data['extension_requests'] = [request(audit_history=[
        event('request_accept', '2026-12-02T08:30:00-08:00', 'Shipment release required.', sequence=1),
        event('schedule_apply', '2026-12-02T08:34:42-08:00', 'ApplicationMarker', sequence=2)])]
    renderer, pages = render(tmp_path, data)
    entries = renderer._submission_history_entries(data['tasks'][0])
    assert [entry['type'] for entry in entries] == ['submission', 'change_requested', 'request_accept', 'schedule_apply']
    assert 'ApplicationMarker' in ' '.join(pages)


def test_ai_surface_primary_path_retains_its_actual_correction_chain(make_surface_report):
    renderer, task, _ = make_surface_report()
    task['audit_history'] = [
        event('submission', '2026-12-02T12:00:00Z', 'SurfaceInitialMarker'),
        event('review_reject', '2026-12-02T12:01:00Z', 'SurfaceRejectMarker'),
        event('resubmission', '2026-12-02T12:02:00Z', 'SurfaceCorrectedMarker'),
        event('review_accept', '2026-12-02T12:03:00Z', 'SurfaceAcceptedMarker')]
    before = deepcopy(renderer.p)
    manifest = renderer.build()
    pages = PdfReader(renderer.out).pages
    history = [page for page in manifest['pages'] if page['kind'] == 'evidence_history'
               and page['task_id'] == task['task_id']]
    assert history
    text = ' '.join(pages[page['page']-1].extract_text() for page in history)
    for marker in ['SurfaceInitialMarker', 'SurfaceRejectMarker', 'SurfaceCorrectedMarker', 'SurfaceAcceptedMarker']:
        assert marker in text
    assert '1st CORRECTION REQUESTED' in text and '1st RESUBMITTED' in text
    detail = next(page for page in manifest['pages'] if page['task_id'] == task['task_id'] and page['kind'] == 'task_detail')
    assert '88.7%' in pages[detail['page']-1].extract_text()
    assert renderer.p == before


def test_latest_material_keeps_actual_late_chain_without_changing_period_evidence(material_fixture):
    engine, service, ctx = material_fixture
    service._now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    with engine.begin() as connection:
        task_id = connection.execute(select(service.table('schedule_tasks').c.id)).scalar_one()
        ids = [uuid4() for _ in range(5)]
        for index, (kind, target, body) in enumerate([
            ('submission', None, 'Initial evidence'),
            ('review_reject', ids[0], 'Photo label unreadable'),
            ('resubmission', ids[1], 'Corrected label'),
            ('review_accept', ids[2], 'Label accepted'),
            ('completion_confirm', ids[2], 'Completion confirmed')]):
            connection.execute(insert(service.table('task_events')).values(
                id=ids[index], site_id=ctx['site']['id'], schedule_id=ctx['schedule']['id'],
                task_id=task_id, event_type=kind, target_event_id=target, body=body,
                occurred_at=datetime(2026, 12, 2, 12, index, tzinfo=timezone.utc),
                details={'sequence': index, 'captured_at': '2025-02-21T17:00:00+00:00',
                         'reporting_week_start': '2025-02-17', 'photo_file_ids': [], 'progress_percent': 75}))
        # Same task, different reporting week; an actual but unrelated rejection.
        other_id = uuid4()
        for kind, target in [('submission', None), ('review_reject', other_id)]:
            connection.execute(insert(service.table('task_events')).values(
                id=other_id if kind == 'submission' else uuid4(), site_id=ctx['site']['id'],
                schedule_id=ctx['schedule']['id'], task_id=task_id, event_type=kind,
                target_event_id=target, body='Unrelated week',
                occurred_at=datetime(2026, 12, 2, 13, tzinfo=timezone.utc),
                details={'captured_at': '2025-02-28T17:00:00+00:00', 'reporting_week_start': '2025-02-24'}))
    with engine.connect() as connection:
        rows_before = [dict(row) for row in connection.execute(select(service.table('task_events'))).mappings()]
        default = build_material(service, connection, ctx, date(2025, 2, 17))
        latest = build_material(service, connection, ctx, date(2025, 2, 17), schedule_basis='latest_approved')
        rows_after = [dict(row) for row in connection.execute(select(service.table('task_events'))).mappings()]
    assert rows_after == rows_before
    assert 'audit_history' not in default['tasks'][0]
    audit = latest['tasks'][0]['audit_history']
    assert [row['type'] for row in audit] == ['submission', 'review_reject', 'resubmission', 'review_accept', 'completion_confirm']
    assert [row['event_id'] for row in audit] == [str(value) for value in ids]
    assert audit[1]['body'] == 'Photo label unreadable'
    assert audit[0]['recorded_at'] == '2026-12-02T04:00:00-08:00'
    assert audit[0]['captured_date'] == '2025-02-21'
    assert audit[1]['target_event_id'] == str(ids[0])
    assert latest['tasks'][0]['completion_confirmed'] is default['tasks'][0]['completion_confirmed'] is False
    for key in ('photos', 'analyses', 'submission_history', 'latest_submission', 'latest_review', 'review_complete'):
        assert latest['tasks'][0][key] == default['tasks'][0][key]
    assert latest['asset_manifest'] == default['asset_manifest']
