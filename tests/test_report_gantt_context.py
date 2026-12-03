"""Adjacent-week columns show real work without changing the core week."""
from datetime import date
from pathlib import Path
import re
import sys

import pytest
from pypdf import PdfReader
from reportlab.lib import colors

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer


def task(identifier, start, finish, name='Weekly work'):
    return {'task_id': str(identifier), 'source_task_id': str(identifier),
            'task_name': name, 'source': 'manager',
            'planned_start': start, 'planned_finish': finish}


def draw(tmp_path, start, end, tasks, kind='schedule'):
    path = tmp_path / 'context.pdf'
    report = Renderer({'site_code': 'brea', 'week': 7,
                       'period_start': start, 'period_end': end,
                       'tasks': tasks}, path, lambda _: None)
    headings, fills, bars, pages = [], [], [], []
    original_page, original_paragraph, original_rect = report.page, report.paragraph, report.rect

    def page(*args, **kwargs):
        pages.append(len(pages) + 1)
        return original_page(*args, **kwargs)

    def paragraph(value, *args, **kwargs):
        if pages and re.search(r'\d{2}\.\d{2}$', str(value)):
            headings.append((pages[-1], str(value)))
        return original_paragraph(value, *args, **kwargs)

    def rect(x, y, width, height, fill=None, *args, **kwargs):
        if pages and x >= 344 - 1e-8:
            if fill in (colors.HexColor('#fff2cc'), colors.HexColor('#f0efef')):
                fills.append((pages[-1], x, y, width, height, fill))
            if fill == colors.HexColor('#7c8482') and height == 12:
                bars.append((pages[-1], x, y, width))
        return original_rect(x, y, width, height, fill, *args, **kwargs)

    report.page, report.paragraph, report.rect = page, paragraph, rect
    report.gantt('Weekly work', kind, tasks, date.fromisoformat(start), date.fromisoformat(end))
    report.c.save()
    text = '\n'.join(p.extract_text() or '' for p in PdfReader(path).pages)
    return headings, fills, bars, text, len(pages)


@pytest.mark.parametrize(('kind', 'start', 'end', 'expected'), [
    ('schedule', '2025-02-17', '2025-02-23',
     ['02.16', '02.17', '02.18', '02.19', '02.20', '02.21', '02.22', '02.23', '02.24']),
    ('next_week', '2025-02-24', '2025-02-28',
     ['02.23', '02.24', '02.25', '02.26', '02.27', '02.28', '03.03']),
    ('schedule', '2025-12-29', '2026-01-04',
     ['12.28', '12.29', '12.30', '12.31', '01.01', '01.02', '01.03', '01.04', '01.05']),
    ('next_week', '2025-12-29', '2026-01-02',
     ['12.28', '12.29', '12.30', '12.31', '01.01', '01.02', '01.05']),
])
def test_calendar_has_previous_sunday_and_following_monday(tmp_path, kind, start, end, expected):
    headings, fills, _, text, pages = draw(tmp_path, start, end, [
        task(36, '2025-01-01', '2026-03-04')], kind)
    assert pages == 1
    assert [label.rsplit('\n', 1)[-1] for _, label in headings] == expected
    assert headings[0][1] == 'PREV\n' + expected[0]
    assert headings[-1][1] == 'NEXT\n' + expected[-1]
    assert 'CONTINUING FROM PREVIOUS WEEKS' in text
    headers = [fill for fill in fills if fill[2] == 90 and fill[4] == 36]
    assert len(headers) == len(expected)
    assert [fill[-1] for fill in headers] == [colors.HexColor('#f0efef')] + [
        colors.HexColor('#fff2cc')] * (len(expected) - 2) + [colors.HexColor('#f0efef')]
    body = [fill for fill in fills if fill[2] > 90]
    assert [fill[-1] for fill in body] == [fill[-1] for fill in headers]


def test_work_bars_reach_context_dates_without_reclassifying_core_tasks(tmp_path):
    headings, _, bars, text, _ = draw(tmp_path, '2025-02-17', '2025-02-23', [
        task(36, '2025-02-05', '2025-03-04'),
        task(38, '2025-02-19', '2025-02-20'),
        task(45, '2025-02-17', '2025-02-24'),
    ])
    assert len(headings) == 9
    by_row = {}
    for _, x, y, width in bars:
        assert 344 - 1e-8 <= x < 804 and x + width <= 804 + 1e-8
        by_row.setdefault(y, []).append(x)
    assert sorted(map(len, by_row.values())) == [2, 8, 9]
    short = next(row for row in by_row.values() if len(row) == 2)
    assert short == pytest.approx([344 + index * 460 / 9 for index in (3, 4)])
    assert text.count('CONTINUING FROM PREVIOUS WEEKS') == 1


def test_context_dates_repeat_on_every_continuation_page(tmp_path):
    tasks = [task(i, '2025-02-05', '2025-03-04', 'Continuing scheduled construction work')
             for i in range(25)]
    headings, fills, bars, text, pages = draw(tmp_path, '2025-02-17', '2025-02-23', tasks)
    assert pages >= 2
    for number in range(1, pages + 1):
        current = [label for page, label in headings if page == number]
        assert len(current) == 9 and current[0] == 'PREV\n02.16' and current[-1] == 'NEXT\n02.24'
        headers = [fill for fill in fills if fill[0] == number and fill[2] == 90 and fill[4] == 36]
        assert headers[0][-1] == headers[-1][-1] == colors.HexColor('#f0efef')
        assert any(page == number and abs(x - 344) < 1e-8 for page, x, _, _ in bars)
    assert text.count('CONTINUING FROM PREVIOUS WEEKS') == pages
