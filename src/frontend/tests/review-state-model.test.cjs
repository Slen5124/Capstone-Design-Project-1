'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = process.env.CANDIDATE || path.resolve(__dirname, '../dist');
const V = require(path.join(root, 'aws-view-model.js'));
const summary = require(path.join(root, 'task-summary.js'));

const extension = {task_id: 'task-1', status: 'pending', request_type: 'extension'};

test('task evidence and pending change status labels remain visible together', () => {
  for (const [status, base] of [
    ['review_pending', '증빙 검토 대기'],
    ['completion_requested', '완료 확인 요청'],
    ['accepted', '검토 수락'],
    ['planned', '계획 작업'],
    ['confirmed', '완료 확인'],
  ]) {
    const task = {id: 'task-1', status};
    assert.deepEqual(V.statusLabels(task, [extension]), [base, '추가 기간 요청']);
    assert.equal(task.status, status, 'presentation must not rewrite task evidence');
  }
});

test('pending labels are unique, deterministic and scoped to the exact task', () => {
  const task = {id: 'task-1', status: 'review_pending'};
  const changes = [
    {...extension, request_type: 'work'},
    {...extension, request_type: 'schedule'},
    extension, {...extension},
    {...extension, task_id: 'other'},
    {...extension, status: 'applied', request_type: 'work'},
  ];
  const expected = ['증빙 검토 대기', '추가 기간 요청', '일정 변경 요청', '작업 변경 요청'];
  assert.deepEqual(V.statusLabels(task, changes), expected);
  assert.deepEqual(V.statusLabels(task, [...changes].reverse()), expected);
  assert.deepEqual(V.statusLabels({id: 'other', status: 'accepted'}, changes), ['검토 수락', '추가 기간 요청']);
  assert.deepEqual(V.statusLabels({id: 'absent', status: 'planned'}, changes), ['계획 작업']);
  assert.deepEqual(V.statusLabels(task, [{...extension, status: 'applied'}]), ['증빙 검토 대기']);
});

test('single-state display and existing status/group contracts remain intact', () => {
  assert.deepEqual(V.statusLabels({id: 'task-1', status: 'accepted'}), ['검토 수락']);
  assert.deepEqual(V.statusLabels({status: 'review_pending'}, [extension]), ['증빙 검토 대기']);
  assert.deepEqual(V.statusLabels({status: 'future_status'}), ['future_status']);
  assert.deepEqual(V.statusLabels({}), []);
  const task = {id: 'task-1', status: 'accepted'};
  assert.equal(V.status(task, [extension]), '추가 기간 요청');
  assert.equal(V.group(task, [extension]), 'review');
  assert.equal(V.group(task), 'done');
  assert.equal(V.reviewLane(task, [extension]), 'needs');
});

test('one task with two visible pending reasons still contributes one pending task', () => {
  for (const status of ['review_pending', 'completion_requested']) {
    const task = {id: 'task-1', status};
    const requests = [extension, {...extension}];
    assert.equal(V.statusLabels(task, requests).length, 2);
    assert.equal(summary.summarize([task], requests).pending, 1);
    assert.equal(summary.summarize([task, task], requests).pending, 1);
    assert.equal(summary.breakdown([task], requests).change_request, 1);
  }
});

test('task week ranges use inclusive seven-day periods from the supplied schedule origin', () => {
  const origin = '2025-08-25';
  assert.equal(V.taskWeekRange({planned_start: '2025-10-13', planned_finish: '2025-10-26'}, origin), 'W8–W9');
  assert.equal(V.taskWeekRange({planned_start: '2025-10-13', planned_finish: '2025-10-19'}, origin), 'W8');
  assert.equal(V.taskWeekRange({planned_start: origin, planned_finish: origin}, origin), 'W1');
  assert.equal(V.taskWeekRange({planned_start: origin, planned_finish: '2025-08-31'}, origin), 'W1');
  assert.equal(V.taskWeekRange({planned_start: origin, planned_finish: '2025-09-01'}, origin), 'W1–W2');
});

test('week ranges follow calendar days across year, leap-day and timezone boundaries', () => {
  assert.equal(V.taskWeekRange({planned_start: '2025-10-15', planned_finish: '2025-10-22'}, '2025-08-27'), 'W8–W9', 'origin need not be an ISO Monday');
  assert.equal(V.taskWeekRange({planned_start: '2026-01-01', planned_finish: '2026-01-07'}, '2025-12-25'), 'W2');
  assert.equal(V.taskWeekRange({planned_start: '2024-02-29', planned_finish: '2024-03-01'}, '2024-02-01'), 'W5');
  assert.equal(V.taskWeekRange({planned_start: '2025-03-09', planned_finish: '2025-03-16'}, '2025-03-02'), 'W2–W3', 'DST must not change UTC calendar-week offsets');
});

test('invalid, reversed or pre-origin dates never produce a week label', () => {
  const valid = {planned_start: '2025-10-13', planned_finish: '2025-10-26'};
  for (const invalid of ['', null, undefined, '2025-2-01', '2025-02-29', '2025-04-31', '2025-13-01', '2025-10-13T00:00:00Z', 20251013]) {
    assert.equal(V.taskWeekRange({...valid, planned_start: invalid}, '2025-08-25'), '');
    assert.equal(V.taskWeekRange({...valid, planned_finish: invalid}, '2025-08-25'), '');
    assert.equal(V.taskWeekRange(valid, invalid), '');
  }
  assert.equal(V.taskWeekRange({...valid, planned_finish: '2025-10-12'}, '2025-08-25'), '');
  assert.equal(V.taskWeekRange({...valid, planned_start: '2025-08-24'}, '2025-08-25'), '');
  assert.equal(V.taskWeekRange(null, '2025-08-25'), '');
});
