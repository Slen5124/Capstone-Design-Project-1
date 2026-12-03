"""The worker keeps one approval form and deterministic business output."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import re

import pytest

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src/reporting'))
from report_renderer import Renderer


def payload():
    task_id = '17f40ae2-8bc4-4500-8e73-5ba36c87696e'
    return {'site_code': 'brea', 'site_name': 'Brea', 'week': 7,
            'schedule_version': 'v001', 'period_start': '2025-02-17',
            'period_end': '2025-02-23', 'schedule_basis': 'latest_approved',
            'schedule_updated_at': '2026-12-02T16:34:42+00:00',
            'tasks': [{'task_id': task_id, 'source_task_id': '36',
                       'task_name': 'Metal Panel/Glazing Lead Time', 'source': 'manager',
                       'planned_start': '2025-02-05', 'planned_finish': '2025-03-07'}],
            'extension_requests': [{
                'request_id': 'aef36c74-7364-5a65-b3bd-19d0673884ce',
                'task_id': task_id, 'task_name': 'Metal Panel/Glazing Lead Time',
                'request_type': 'extension', 'status': 'accepted',
                'application_status': 'applied', 'historical_demo': True,
                'original_start': '2025-02-05', 'original_finish': '2025-03-04',
                'current_start': '2025-02-05', 'current_finish': '2025-03-07',
                'proposed_start': '2025-02-05', 'proposed_finish': '2025-03-07',
                'requested_week': 7, 'applies_from_week': 100,
                'decided_at': '2026-12-02T16:34:42.073480+00:00',
                'applied_at': '2026-12-02T16:34:42.084179+00:00',
                'decision_timing': 'after_reporting_period',
                'reason': '[Historical demo; later request used as an example] DEMO: '
                          'Delivery readiness is 75%; the remaining 25% fabrication and '
                          'shipping is forecast to miss 04 Mar. Request completion by 07 Mar 2025. '
                          'Mitigation: confirm supplier release and prioritize the remaining shipment.',
                'decision_reason': 'User approved the existing DEMO delivery extension from 04 Mar '
                                   'to 07 Mar 2025. Apply the revised finish; preserve the original '
                                   'baseline and actual decision time.'}]}


def render(tmp_path, data, name='form.pdf'):
    output = tmp_path / name
    renderer = Renderer(data, output, lambda _: None)
    renderer.extension_form(4)
    renderer.c.save()
    texts = [' '.join(page.extract_text().split()) for page in PdfReader(output).pages]
    return output, texts


def test_real_fixture_keeps_the_original_application_form_and_business_copy(tmp_path):
    data = payload()
    before = deepcopy(data)
    _, pages = render(tmp_path, data)
    assert len(pages) == 1
    text = pages[0]
    for label in ['Affected task / ID', 'Schedule version', 'Request status',
                  'Schedule change', 'Reason for request', 'Mitigation / action plan',
                  'REVIEW & APPROVAL', 'Head office approval', 'Schedule application',
                  'Approved task dates']:
        assert label in text
    assert 'TASK / REQUEST' not in text and 'DATES / WORK' not in text
    assert 'Historical demo' not in text and 'DEMO' not in text
    assert 'User approved' not in text and 'preserve the original baseline' not in text
    assert data['extension_requests'][0]['request_id'] not in text
    assert data['tasks'][0]['task_id'] not in text
    assert 'ID 36' in text and 'v001' in text
    assert '75%' in text and '2025-03-04' in text and '2025-03-07' in text
    assert 'confirm supplier release and prioritize the remaining shipment.' in text
    assert '02 DEC 2026 16:34:42 UTC' in text
    assert '[x] Approved' in text and '[x] Applied to schedule' in text
    assert data == before


def test_ordinary_business_notes_are_not_rewritten(tmp_path):
    data = payload()
    item = data['extension_requests'][0]
    item['historical_demo'] = False
    item['reason'] = 'DEMO samples from the supplier require inspection before acceptance.'
    item['decision_reason'] = 'Approved only if the supplier confirms shipment by Friday.'
    item['mitigation_plan'] = 'Arrange an alternate shipment if inspection fails.'
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert item['reason'] in text
    assert item['decision_reason'] in text
    assert item['mitigation_plan'] in text
    assert 'Affected task / ID' in text


def test_historical_marker_is_hidden_without_requiring_a_demo_prefix(tmp_path):
    data = payload()
    reason = 'Supplier inspection is incomplete; shipment confirmation is required.'
    data['extension_requests'][0]['reason'] = '[Historical demo; later request used as an example] ' + reason
    _, pages = render(tmp_path, data)
    text = ' '.join(pages)
    assert reason in text
    assert 'Historical demo' not in text


def test_historical_business_approval_conditions_are_preserved(tmp_path):
    data = payload()
    comment = ('User approved the existing DEMO delivery extension from 04 Mar to 07 Mar 2025, '
               'only if the supplier confirms release. Apply the revised finish; preserve the '
               'original baseline and actual decision time.')
    data['extension_requests'][0]['decision_reason'] = comment
    _, pages = render(tmp_path, data)
    assert comment in ' '.join(pages)


@pytest.mark.parametrize(('count', 'maximum_pages'), [(150, 6), (350, 12)])
def test_long_business_text_continues_in_the_same_form_without_loss(tmp_path, count, maximum_pages):
    data = payload()
    item = data['extension_requests'][0]
    item['historical_demo'] = False
    sections = {}
    for field, prefix in [('reason', 'Reason'), ('mitigation_plan', 'Action'),
                          ('decision_reason', 'Condition')]:
        sections[field] = ' '.join(f'{prefix}{i:03d}' for i in range(count))
        item[field] = sections[field]
    before = deepcopy(data)
    _, pages = render(tmp_path, data)
    assert 1 < len(pages) <= maximum_pages
    text = ' '.join(pages)
    assert 'TASK / REQUEST' not in text and 'DATES / WORK' not in text
    assert all('Affected task / ID' in page and 'Schedule version' in page for page in pages)
    assert all(re.search(r'\b(?:Reason|Action|Condition)\d{3}\b', page)
               or 'Approved task dates' in page for page in pages)
    for value in sections.values():
        assert all(text.split().count(word) == 1 for word in value.split())
    assert data == before


def test_same_input_two_renderer_instances_produce_identical_pdf_bytes(tmp_path):
    data = payload()
    before = deepcopy(data)
    first, _ = render(tmp_path, deepcopy(data), 'first.pdf')
    second, _ = render(tmp_path, deepcopy(data), 'different-output.pdf')
    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()
    assert data == before


def test_long_work_details_use_the_same_form_and_keep_every_business_token(tmp_path):
    data = payload()
    item = data['extension_requests'][0]
    item.update(request_type='work', historical_demo=False)
    sections = {}
    for field, prefix in [('current_work', 'Current'), ('proposed_work', 'Proposed'),
                          ('reason', 'Reason'), ('mitigation_plan', 'Action'),
                          ('decision_reason', 'Condition')]:
        sections[field] = ' '.join(f'{prefix}{i:03d}' for i in range(150))
        item[field] = sections[field]
    before = deepcopy(data)
    _, pages = render(tmp_path, data)
    assert 1 < len(pages) <= 10
    assert all('Affected task / ID' in page for page in pages)
    assert all(re.search(r'\b(?:Current|Proposed|Reason|Action|Condition)\d{3}\b', page)
               or 'Approved work' in page for page in pages)
    words = ' '.join(pages).split()
    for value in sections.values():
        assert all(words.count(word) == 1 for word in value.split())
    assert data == before
