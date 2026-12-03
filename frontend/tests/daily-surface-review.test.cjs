'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ProjectAPI = require('../src/project-api.js');

const page = fs.readFileSync(path.join(__dirname, '../src/pages/aws-native.js'), 'utf8');
const start = page.indexOf('  const dailyId=');
const end = page.indexOf('\n  function photoFor(', start);
assert.ok(start >= 0 && end > start, 'the production daily panel helpers must be present');
const makeRender = role => vm.runInNewContext('(function(){' + page.slice(start, end) + ';return visionDailyPanel})()', {
  esc: value => String(value ?? ''),
  stamp: value => value,
  figure: (id, title, date = '') => `<figure data-file="${id}">${title} ${date}</figure>`,
  site: {role}
});
const render = makeRender('hq');

const html = render([{
  daily_record_id: 'daily-1',
  candidate_id: 'candidate-1',
  selection_version: 4,
  raw_result_sha256: 'abc123',
  display_phase: 'official',
  review_state: 'auto_valid',
  observation_date: '2026-11-30',
  captured_at: '2026-11-30T10:00:00Z',
  recommendation_photo_download_url: '/api/v1/sites/test/files/photo-id',
  related_task_ids: ['task-wall'],
  related_task_context: [{id: 'task-wall', task_name: 'Finish Walls', mapping_role: 'surface_context'}],
  activity_observations: [{task_id: 'task-wall', task_name: 'Finish Walls', installed_fraction: 0.82}],
  surface_measurements: {
    wall: {installed_fraction: 0.82, effective_installed_fraction: 0.81, measurement_scope: 'semantic_detected_surface_union', status: 'valid'},
    ceiling: {installed_fraction: 0.44, effective_installed_fraction: null, measurement_scope: 'semantic_detected_surface_union', status: 'held', reasons: ['low_confidence']},
    floor: {installed_fraction: null, effective_installed_fraction: null, measurement_scope: 'semantic_detected_surface_union', status: 'held', reasons: ['not_detected']}
  }
}]);
assert.match(html, /자동 유효/);
assert.match(html, /원본 82\.00%/);
assert.match(html, /유효 81\.00%/);
assert.match(html, /wall.*semantic_detected_surface_union/s);
assert.match(html, /ceiling.*보류/s);
assert.match(html, /대표 사진/);
assert.match(html, /연결 작업 문맥/);
assert.match(html, /공식 작업 관측과 별도/);
assert.match(html, /활동 관측/);
assert.match(html, /data-daily-reject="daily-1"/);
assert.doesNotMatch(makeRender('viewer')([{
  daily_record_id: 'daily-viewer', candidate_id: 'candidate-viewer', display_phase: 'official', review_state: 'auto_valid',
  observation_date: '2026-11-30', surface_measurements: {wall: {installed_fraction: 0.8, effective_installed_fraction: 0.8}}
}]), /data-daily-reject=/, 'viewer must not receive a daily reject action');

const rejected = render([{
  daily_record_id: 'daily-2',
  display_phase: 'no_representative',
  review_state: 'rejected',
  observation_date: '2026-12-01',
  surface_measurements: {wall: {installed_fraction: 0.7, effective_installed_fraction: null, status: 'held'}}
}]);
assert.match(rejected, /반려 · 집계 제외/);
assert.match(rejected, /대표 없음/);
assert.match(rejected, /유효 —/);
assert.match(rejected, /대표 사진 없음/);

(async () => {
const dailyReviewStart = page.indexOf('  function dailyReview(');
const dailyReviewEnd = page.indexOf('\n  function setupReport', dailyReviewStart);
assert.ok(dailyReviewStart >= 0 && dailyReviewEnd > dailyReviewStart, 'the production daily review handler must be present');
let dialog, loads = 0, toasts = [], calls = [];
const form = {
  elements: {body: {value: '', focus() {} }},
  querySelector(selector) { return selector === '[role=alert]' ? this.alert : this.button; },
  alert: {textContent: ''}, button: {disabled: false}
};
dialog = {el: {querySelector: () => form}, close() { this.closed = true; }};
const dailyReview = vm.runInNewContext('(' + page.slice(dailyReviewStart, dailyReviewEnd).trim() + ')', {
  api: {dailyReview: async (...args) => { calls.push(args); return {review_state: 'rejected'}; }},
  U: {dialog: () => dialog, toast: message => toasts.push(message)},
  load: async () => { loads++; },
  site: {role: 'hq'},
  canReviewDaily: () => true,
  dailyId: item => item.daily_record_id,
  dailyCandidateId: item => item.candidate_id,
  crypto: {randomUUID: () => 'review-1'}
});
const reviewItem = {daily_record_id: 'daily-1', candidate_id: 'candidate-1', selection_version: 4, raw_result_sha256: 'abc123'};
dailyReview(reviewItem);
await form.onsubmit({preventDefault() {}, submitter: {disabled: false}});
assert.equal(calls.length, 0, 'empty daily reject reasons must not submit');
form.elements.body.value = '사진에 가려진 구간이 많습니다.';
await form.onsubmit({preventDefault() {}, submitter: {disabled: false}});
assert.equal(calls.length, 1);
assert.deepEqual(JSON.parse(JSON.stringify(calls[0][2])), {id: 'review-1', candidate_id: 'candidate-1', expected_selection_version: 4, raw_result_sha256: 'abc123', outcome: 'reject', body: '사진에 가려진 구간이 많습니다.'});
assert.equal(loads, 1, 'successful rejection re-fetches the daily projection');

calls = [];
loads = 0;
toasts = [];
dialog = {el: {querySelector: () => form}, close() { this.closed = true; }};
const staleReview = vm.runInNewContext('(' + page.slice(dailyReviewStart, dailyReviewEnd).trim() + ')', {
  api: {dailyReview: async () => { const error = Error('stale'); error.status = 409; throw error; }},
  U: {dialog: () => dialog, toast: message => toasts.push(message)},
  load: async () => { loads++; },
  site: {role: 'hq'}, canReviewDaily: () => true,
  dailyId: item => item.daily_record_id, dailyCandidateId: item => item.candidate_id,
  crypto: {randomUUID: () => 'review-2'}
});
staleReview(reviewItem);
form.elements.body.value = '최신 대표와 달라 다시 확인해 주세요.';
await form.onsubmit({preventDefault() {}, submitter: {disabled: false}});
assert.equal(loads, 1, 'stale daily review refreshes the projection');
assert.match(toasts[0], /변경되어 최신 자료/);

  calls = [];
  const api = new ProjectAPI({baseUrl: 'http://127.0.0.1:8001', token: 'test', fetcher: async (url, options) => {
    calls.push({url, options});
    return {ok: true, json: async () => ({review_state: 'rejected'})};
  }});
  await api.dailyReview('example', 'daily-1', {
    id: 'review-1', candidate_id: 'candidate-1', expected_selection_version: 4,
    raw_result_sha256: 'abc123', outcome: 'reject', body: '사진에 가려진 구간이 많습니다.'
  });
  assert.equal(calls[0].url, 'http://127.0.0.1:8001/api/v1/sites/example/daily-records/daily-1/reviews');
  assert.equal(calls[0].options.method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    id: 'review-1', candidate_id: 'candidate-1', expected_selection_version: 4,
    raw_result_sha256: 'abc123', outcome: 'reject', body: '사진에 가려진 구간이 많습니다.'
  });
  console.log('PASS: surface-only display preserves raw/effective scope, distinct context, reject state, and daily review request');
})().catch(error => { console.error(error); process.exitCode = 1; });
