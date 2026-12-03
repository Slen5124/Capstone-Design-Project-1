from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src/reporting'))
from report_renderer import Renderer
from report_photo_fixtures import oxblue_card, oxblue_manifest


def test_status_uses_same_latest_manager_photo_as_detail(tmp_path):
    task = {
        'task_id': 'task-1', 'task_name': 'Ceiling electrical', 'source': 'manager',
        'planned_start': '2025-09-15', 'planned_finish': '2025-09-21',
        'photos': [
            {'date': '2025-09-20', 'progress_percent': 40, 'file_id': 'new'},
            {'date': '2025-09-16', 'progress_percent': 100, 'file_id': 'old'},
        ],
    }
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': [task]}
    renderer = Renderer(payload, tmp_path / 'out.pdf', lambda file_id: file_id)
    captured = []
    renderer.table_pages = lambda *args, **kwargs: captured.extend(args[3])
    renderer.status()
    assert captured[0][3] == '40%'
    assert captured[0][4] == 'Delayed'
    detail_photos = []
    renderer.manager_detail = lambda task, title, photos: detail_photos.extend(photos)
    renderer.detail(task, 1)
    assert detail_photos[-1]['progress_percent'] == 40


def test_daily_shows_only_weekdays_and_identifies_missing_selected_photos(tmp_path):
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': [], 'daily_site_photos': [
                   oxblue_card({'date': '2025-09-15', 'file_id': 'selected'}, 'demo'),
                   oxblue_card({'date': '2025-09-20', 'file_id': 'weekend'}, 'demo'),
               ]}
    payload['asset_manifest']=oxblue_manifest(payload['daily_site_photos'])
    renderer = Renderer(payload, tmp_path / 'out.pdf', lambda file_id: file_id)
    messages, images, pages = [], [], []
    renderer.page = lambda title, kind: pages.append(kind)
    renderer.text = lambda x, y, value, *args, **kwargs: messages.append(str(value))
    renderer.image = lambda file_id, *args, **kwargs: images.append(file_id)
    renderer.daily(5)
    assert pages == ['daily_photos']
    assert images == ['selected']
    assert sum('No daily photo available' in text for text in messages) == 4
    assert all('20 Sep' not in text and '21 Sep' not in text for text in messages)


def test_manager_detail_fits_report_and_refers_to_full_change_form(tmp_path):
    task = {'task_id': '24', 'task_name': 'Rough Ceiling Electrical', 'source': 'manager',
            'planned_start': '2025-09-19', 'planned_finish': '2025-09-30', 'photos': [
                {'date': '2025-09-19', 'progress_percent': 40, 'file_id': 'photo',
                 'description': '천장 전기 배관·주배선 1차 배치를 40% 진행했습니다. 잔여 접속부 배선·회로 표기·절연 점검은 다음 주 이어갑니다.'}]}
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': [task], 'extension_requests': [
                   {'task_id': '24', 'status': 'pending', 'reason': '[Historical demo; later request used as an example] Full request reason.'}]}
    renderer = Renderer(payload, tmp_path / 'layout.pdf', lambda file_id: file_id)
    rectangles, text = [], []
    original_rect, original_text = renderer.rect, renderer.text
    renderer.rect = lambda x, y, w, h, *args, **kwargs: (rectangles.append((x,y,w,h)), original_rect(x,y,w,h,*args,**kwargs))[-1]
    renderer.text = lambda x, y, value, *args, **kwargs: (text.append((y,str(value))), original_text(x,y,value,*args,**kwargs))[-1]
    renderer.image = lambda *args, **kwargs: None
    renderer.detail(task, 1)
    assert (551, 302, 247, 114) in rectangles
    assert any('CHANGE REQUEST / PENDING' in value and '04' in value for _, value in text)
    assert all(y < 416 for y, value in text if value.startswith('Reported '))


def test_manager_notes_rejects_body_that_cannot_fit(tmp_path):
    import pytest
    from report_renderer import ReportDataError
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': []}
    renderer = Renderer(payload, tmp_path / 'long.pdf', lambda file_id: file_id)
    with pytest.raises(ReportDataError, match='manager report'):
        renderer.manager_notes({'task_id': '24'}, {'date': '2025-09-19', 'description': 'long report ' * 500}, 551, 311, 247, 105)


def test_manager_notes_rejects_correction_when_no_room_for_empty_report(tmp_path):
    import pytest
    from report_renderer import ReportDataError
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': []}
    renderer = Renderer(payload, tmp_path / 'correction.pdf', lambda file_id: file_id)
    with pytest.raises(ReportDataError, match='manager report'):
        renderer.manager_notes({'task_id': '24', 'review_note': 'Correction required'}, {}, 551, 302, 247, 114)


def test_task_update_card_keeps_change_request_reference(tmp_path):
    payload = {'site_code': 'demo', 'week': 6, 'period_start': '2025-09-15',
               'period_end': '2025-09-21', 'tasks': [],
               'extension_requests': [{'task_id': '24', 'status': 'pending'}]}
    renderer = Renderer(payload, tmp_path / 'task.pdf', lambda file_id: file_id)
    labels = []
    renderer.text = lambda x, y, value, *args, **kwargs: labels.append(str(value))
    renderer.manager_notes({'task_id': '24'}, {}, 560, 184, 244, 282)
    assert 'CHANGE REQUEST / PENDING' in labels
