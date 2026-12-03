"""Long tasks cannot widen the core week beyond its two context columns."""
from datetime import date
from pathlib import Path
import re
import sys

import pytest
from pypdf import PdfReader
from reportlab.lib import colors

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/reporting'))
from report_renderer import Renderer


def render_gantt(tmp_path, start, end, tasks, kind='schedule'):
    output = tmp_path / 'gantt.pdf'
    renderer = Renderer({'site_code': 'brea', 'week': 7,
                         'period_start': '2025-02-17', 'period_end': '2025-02-23',
                         'tasks': tasks}, output, lambda _: None)
    header_labels, bars, started = [], [], []
    original_page, original_paragraph, original_rect = renderer.page, renderer.paragraph, renderer.rect

    def page(*args, **kwargs):
        started.append(True)
        return original_page(*args, **kwargs)

    def paragraph(value, *args, **kwargs):
        if started:
            header_labels.append(str(value))
        return original_paragraph(value, *args, **kwargs)

    def rect(x, y, width, height, fill=None, *args, **kwargs):
        if fill == colors.HexColor('#7c8482') and height == 12:
            bars.append((x, y, width, height))
        return original_rect(x, y, width, height, fill, *args, **kwargs)

    renderer.page, renderer.paragraph, renderer.rect = page, paragraph, rect
    renderer.gantt('Weekly work', kind, tasks, date.fromisoformat(start), date.fromisoformat(end))
    renderer.c.save()
    text = '\n'.join(page.extract_text() or '' for page in PdfReader(output).pages)
    columns = [label.rsplit('\n', 1)[-1] for label in header_labels
               if re.fullmatch(r'\d{2}\.\d{2}', label.rsplit('\n', 1)[-1])]
    return columns, bars, text


def task(task_id, start, finish):
    return {'task_id': str(task_id), 'source_task_id': str(task_id),
            'task_name': 'Metal Panel/Glazing Lead Time' if task_id == 36 else 'Weekly work',
            'source': 'manager', 'planned_start': start, 'planned_finish': finish}


def test_brea_week_7_stays_in_week_despite_march_task_finish(tmp_path):
    columns, bars, text = render_gantt(tmp_path, '2025-02-17', '2025-02-23', [
        task(36, '2025-02-05', '2025-03-04'),
        task(38, '2025-02-19', '2025-02-20'),
    ])
    assert columns == ['02.16', '02.17', '02.18', '02.19', '02.20', '02.21', '02.22', '02.23', '02.24']
    assert '02.05' in text and '03.04' in text  # Preserve the real task dates.
    assert text.count('CONTINUING FROM PREVIOUS WEEKS') == 1
    row_bars = {}
    for x, y, width, _ in bars:
        assert 344 - 1e-8 <= x < 804 and x + width <= 804 + 1e-8
        row_bars.setdefault(y, []).append((x, width))
    assert sorted(map(len, row_bars.values())) == [2, 9]
    short_row = next(row for row in row_bars.values() if len(row) == 2)
    assert abs(short_row[0][0] - (344 + 3 * 460 / 9)) < 1e-8


def test_next_week_core_stops_friday_with_following_monday_context(tmp_path):
    columns, bars, text = render_gantt(tmp_path, '2025-02-24', '2025-02-28', [
        task(36, '2025-02-05', '2025-03-04'),
        task(52, '2025-02-26', '2025-03-03'),
        task(53, '2025-03-01', '2025-03-06'),
    ], kind='next_week')
    assert columns == ['02.23', '02.24', '02.25', '02.26', '02.27', '02.28', '03.03']
    assert '03.04' in text and '03.06' in text
    assert text.count('CONTINUING FROM PREVIOUS WEEKS') == 1
    row_bars = {}
    for x, y, width, _ in bars:
        assert width == pytest.approx(460 / 7)
        assert 344 - 1e-8 <= x < 804 and x + width <= 804 + 1e-8
        row_bars.setdefault(y, []).append(x)
    assert sorted(map(len, row_bars.values())) == [1, 4, 7]
    assert next(row for row in row_bars.values() if len(row) == 4) == pytest.approx([
        344 + index * 460 / 7 for index in (3, 4, 5, 6)])
