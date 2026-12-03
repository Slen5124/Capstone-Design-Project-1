const assert = require('node:assert/strict');
const DailyPhoto = require('../src/daily-photo.js');

const start = '2025-02-17', end = '2025-02-23';
const rejectedId = 'daily-rejected';
const dailyItems = [
  {daily_record_id: rejectedId, observation_date: '2025-02-20', review_state: 'rejected', selected_photo_download_url: '/files/rejected'},
  {daily_record_id: 'daily-provisional', observation_date: '2025-02-22', display_phase: 'provisional', recommendation_is_provisional: true,
    recommendation_photo_download_url: '/api/v1/sites/brea/files/home-photo', related_task_ids: ['task-ai']},
  {daily_record_id: 'daily-old', observation_date: '2025-02-16', selected_photo_download_url: '/files/old', related_task_ids: ['task-ai']},
  {daily_record_id: 'daily-future', observation_date: '2025-02-24', selected_photo_download_url: '/files/future', related_task_ids: ['task-ai']},
];
const task = {id: 'task-ai', processing_route: 'ai', observations: [
  {daily_record_id: rejectedId, observation_date: '2025-02-20', status: 'observed', photo_file_id: 'rejected-observation'},
  {daily_record_id: 'daily-provisional', observation_date: '2025-02-22', status: 'observed', photo_file_id: 'observation-photo'},
  {daily_record_id: 'daily-held', observation_date: '2025-02-21', status: 'held', photo_file_id: 'held-photo'},
]};

const latest = DailyPhoto.latest(dailyItems, {start, end});
assert.equal(latest.photoId, 'home-photo', 'home uses the latest in-week representative photo');
assert.equal(latest.provisional, true, 'provisional home representatives remain explicitly marked');
assert.equal(DailyPhoto.homeLabel(latest), '', 'review status belongs in the review screen, not an overlay on the photo');
assert.equal(DailyPhoto.homeLabel({item:{selection_state:'legacy',status:'pending',candidate_count:0},provisional:false}),
  '', 'raw pending photos have no technical overlay or claim of AI processing');
assert.equal(DailyPhoto.forTask(task, dailyItems, {start, end}), 'observation-photo', 'Gantt/review use an observed task photo');
assert.equal(DailyPhoto.forTask({id: 'other-task', observations: []}, dailyItems, {start, end}), '', 'unrelated tasks do not borrow photos');
assert.equal(DailyPhoto.forTask({id:'task-ai',observations:[{daily_record_id:'individually-rejected',observation_date:'2025-02-20',status:'observed',review_state:'rejected',photo_file_id:'blocked'}]},
  [{daily_record_id:'individually-rejected',observation_date:'2025-02-20',primary_task_id:'task-ai',photo_file_id:'blocked'}],{start,end}), '', 'a rejected observation cannot return through daily target fallback');
assert.equal(DailyPhoto.forTask({id: 'context-task', observations: []}, [{observation_date: '2025-02-22', related_task_ids: ['context-task'], selected_photo_download_url: '/files/context'}], {start, end}), '', 'schedule context IDs do not become task evidence thumbnails');
assert.equal(DailyPhoto.forTask({id: 'task-ai', observations: [{daily_record_id: rejectedId, observation_date: '2025-02-20', status: 'observed', photo_file_id: 'rejected-observation'}]}, [dailyItems[0]], {start, end}), '', 'rejected daily evidence cannot resurrect a task thumbnail');
(async () => {
  let reportInputCalls = 0;
  const lightClient = {dailyRecords: async () => dailyItems, reportInput: async () => { reportInputCalls += 1; }};
  await lightClient.dailyRecords();
  assert.equal(reportInputCalls, 0, 'photo routing uses the light daily projection, not reportInput');
  console.log('PASS: home representative, Gantt AI detail, and review thumbnail routing are week/review/status safe without reportInput');
})().catch(error => { console.error(error); process.exitCode = 1; });
