"""Presentation-only copy for explicitly tagged fixtures; raw audit rows stay intact."""
from collections.abc import Mapping
import math
import re

FIXTURE_BATCHES = frozenset({'photoreal-20261202', 'midpoint-20261202'})
PREFIX = re.compile(r'^\s*\[시연[·ㆍ\s]*합성\s*자료\]\s*')
REPLACEMENTS = (
    ('시연용 합성 사진: 초기 제출 예시이며, 남은 배선 작업 50%가 있습니다.',
     '배선 작업 진행률은 50%입니다. 남은 배선 구간은 추가 시공 후 사진을 보완하겠습니다.'),
    ('시연용 첫 사진에서', '첫 사진에서'),
    ('시연용 합성 사진: 완료된 작업 전경 예시이며 본사 완료 확인을 요청합니다.',
     '완료된 작업 전경을 첨부하며 본사 완료 확인을 요청합니다.'),
    ('시연용 합성 자료를 수락합니다.', '제출한 사진과 진행 내용을 수락합니다.'),
    ('시연용 작업 완료를 확인했습니다. 합성 자료 기반의 데모 기록입니다.',
     '제출 사진과 작업 범위를 대조해 작업 완료를 확인했습니다.'),
    ('인계 전 최종 청소 당시의 협의 과정을 재구성합니다. ', ''),
    ('최종 청소 종료일 1일 연장을 요청했던 사례입니다.', '최종 청소 종료일 1일 연장을 요청합니다.'),
    (' 원래 작업명은 source 기록에 보존합니다.', ''),
    (' 기존 일정과 100% 완료 상태는 유지하고 원래 공정명은 source 기록에 보존합니다.',
     ' 기존 일정과 100% 완료 상태는 유지합니다.'),
    ('담당자에게 전달할 시연 기록을 마무리했습니다.', '담당자에게 전달할 인계 자료 정리를 마무리했습니다.'),
)


def is_fixture_event(event):
    details = event.get('details') or {}
    return (isinstance(details, Mapping) and isinstance(details.get('fixture_batch'), str)
            and details['fixture_batch'] in FIXTURE_BATCHES)


def _clean(text):
    while PREFIX.match(text):
        text = PREFIX.sub('', text, count=1)
    for old, new in REPLACEMENTS:
        text = text.replace(old, new)
    return text.strip()


def _name(task_name):
    return '내부 철거' if task_name == 'Interior Demo' else task_name or '해당 작업'


def _progress(event, events):
    source = event if event.get('event_type') in {'submission', 'resubmission'} else next(
        (row for row in events if str(row.get('id')) == str(event.get('target_event_id'))), None)
    value = (source.get('details') or {}).get('progress_percent') if source else None
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return f'{value:g}' if math.isfinite(value) and 0 <= value <= 100 else None


def event_body(event, task_name=None, events=()):
    original = event.get('body')
    if not is_fixture_event(event):
        return original
    text = _clean(original or '')
    if text and not text.upper().startswith('DEMO /'):
        return text
    name, kind = _name(task_name), event.get('event_type')
    progress = _progress(event, events)
    if kind in {'submission', 'resubmission'}:
        if progress == '100':
            return f'{name} 작업을 마쳤습니다. 진행률 100%의 작업 사진을 첨부하고 완료 확인을 요청합니다.'
        if progress is not None:
            return (f'{name} 작업 진행률은 {progress}%입니다. 잔여 구간은 작업 순서에 맞춰 진행하고 '
                    '다음 보고 때 사진을 보완하겠습니다.')
        return f'{name}의 작업 사진과 진행 내용을 제출합니다.'
    if kind == 'review_accept':
        value = f'진행률 {progress}%를' if progress is not None else '진행 내용을'
        return f'{name}의 제출 사진과 {value} 확인해 수락합니다. 완료 확인은 별도로 기록합니다.'
    if kind == 'completion_confirm':
        return f'{name}의 진행률 100% 최종 제출 사진과 완료 범위를 확인해 작업 완료를 기록합니다.'
    if kind == 'review_reject':
        return f'{name}의 제출 내용을 검토해 반려했습니다.'
    if kind == 'work_apply':
        work = (event.get('details') or {}).get('effective_work')
        return f'협의한 작업 범위를 반영했습니다: {work}.' if work else f'{name}의 협의된 작업 범위를 반영했습니다.'
    if kind == 'schedule_apply':
        return f'{name}의 승인된 변경 일정을 반영했습니다.'
    if kind in {'request_accept', 'request_reject'}:
        return f'{name}의 변경 요청을 검토해 {"수락" if kind == "request_accept" else "반려"}했습니다.'
    return f'{name}의 작업 범위와 공정 일정을 확인해 협의합니다.'


def request_reason(original, task_name=None, *, fixture=False):
    if not fixture:
        return original
    text = _clean(original or '')
    return text if text and not text.upper().startswith('DEMO /') else (
        f'{_name(task_name)}의 작업 범위와 공정 일정 조정을 요청합니다.')
