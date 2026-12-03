'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const page = fs.readFileSync(path.join(__dirname, '../dist/pages/aws-native.js'), 'utf8');
const start = page.indexOf('  const dailyId=');
const end = page.indexOf('\n  function photoFor(', start);
assert.ok(start >= 0 && end > start, 'the production daily panel helpers must be present');
const render = vm.runInNewContext('(function(){' + page.slice(start, end) + ';return visionDailyPanel})()', {
  esc: value => String(value ?? ''),
  stamp: value => value,
  figure: (id, title, date = '') => `<figure data-file="${id}">${title} ${date}</figure>`,
  site: {role: 'hq'}
});

const html = render([{
  display_phase: 'provisional',
  recommendation_is_provisional: true,
  observation_date: '2026-11-30',
  captured_at: '2026-11-30T10:00:00Z',
  candidate_count: 3,
  candidate_status_counts: { processing: 2, failed: 1 },
  recommendation_photo_download_url: '/api/v1/sites/test/files/photo-id',
  targets: [],
  target_results: [],
  quality_summary: {},
  hold_reason: null
}]);
assert.match(html, /임시 추천 · 처리 중/);
assert.match(html, /후보 3개 · 처리 중 2 · 실패 1/);
assert.match(html, /data-file="photo-id"/);
const renderReview = page.slice(page.indexOf('  function renderReview(){'), page.indexOf('  function timeline('));
assert.doesNotMatch(renderReview,/visionDailyPanel\(/,'daily analysis section is removed from the review screen');
assert.doesNotMatch(renderReview,/\bdailyPanel\b/,'removed panel must not leave a dangling hydration reference');
assert.doesNotMatch(page,/body\+=visionDailyPanel\(/,'daily analysis section is removed from task detail');
assert.match(page,/DailyPhoto\?\.forTask\(/,'task evidence photo routing remains available');
const mapHome=page.slice(page.indexOf('  function renderHome(){'),page.indexOf('  function syncHomeWeek(){'));
assert.match(mapHome,/image\(latest.photoId,photo,homeSite.code\)/,'restored home card hydrates the selected site preview');
console.log('PASS: daily evidence formatting remains valid; removed analysis panel is not mounted');
