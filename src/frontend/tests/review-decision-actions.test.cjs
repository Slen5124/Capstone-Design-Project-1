'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = process.env.CANDIDATE || path.resolve(__dirname, '../dist');
const source = fs.readFileSync(path.join(root, 'pages/aws-native.js'), 'utf8');
const begin = source.indexOf('  async function detail(');
const end = source.indexOf('  function dailyReview(', begin);
assert.ok(begin >= 0 && end > begin, 'actual task detail and review handlers must be present');

class Element {
  constructor() { this.listeners = {}; this.disabled = false; }
  addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); }
  dispatchEvent(event) {
    event.target = this;
    this['on' + event.type]?.(event);
    for (const listener of this.listeners[event.type] || []) listener(event);
  }
  click() { if (!this.disabled) this.dispatchEvent({type: 'click'}); }
  focus() {}
}

class Select extends Element {
  constructor(html) { super(); this.innerHTML = html; }
  set innerHTML(html) {
    this.html = html;
    this.options = [...html.matchAll(/<option\b([^>]*)>([\s\S]*?)<\/option>/g)].map(([, attrs, text]) => ({
      value: /\bvalue=["']([^"']*)["']/.exec(attrs)?.[1] || text,
      textContent: text,
      selected: /\bselected\b/.test(attrs),
      disabled: /\bdisabled\b/.test(attrs),
    }));
    this.current = (this.options.find(option => option.selected) || this.options[0])?.value || '';
  }
  get innerHTML() { return this.html; }
  set value(value) { this.current = this.options.some(option => option.value === String(value)) ? String(value) : ''; }
  get value() { return this.current; }
  change(value) { this.value = value; this.dispatchEvent({type: 'change'}); }
}

function formFrom(html) {
  const elements = {};
  for (const [, name, options] of html.matchAll(/<select\b[^>]*\bname=["']([^"']+)["'][^>]*>([\s\S]*?)<\/select>/g)) {
    elements[name] = new Select(options);
  }
  const bodyTag = /<textarea\b[^>]*\bname=["']body["'][^>]*>/.exec(html)?.[0] || '';
  elements.body = Object.assign(new Element(), {value: '', required: /\brequired\b/.test(bodyTag)});
  const alert = {textContent: ''}, button = new Element();
  return {
    elements, alert, button,
    querySelector(selector) {
      if (selector === '[role=alert]' || selector === '[role="alert"]') return alert;
      const name = /\bname=["']?([\w-]+)/.exec(selector)?.[1];
      return name ? elements[name] : button;
    },
  };
}

function taskAt(progress = 100, options = {}) {
  return {
    id: 'task-current', source_task_id: '28', task_name: 'Hang Ceiling',
    status: 'review_pending', processing_route: 'field',
    planned_start: '2025-10-01', planned_finish: '2025-10-09',
    latest_submission: progress === null ? null : {
      id: 'submission-current', details: {attempt: 2, progress_percent: progress, captured_at: '2025-10-03'},
      files: [], body: 'field report',
    },
    observations: [], ...options,
  };
}

const observation = () => ({
  id: 'observation-current', status: 'observed', target_key: 'ceiling', view_key: 'main', observation_date: '2025-10-03',
});
const pendingChange = () => ({
  id: 'change-current', task_id: 'task-current', status: 'pending', request_type: 'extension',
  task_name: 'Hang Ceiling', reason: '추가 기간 요청',
});

function targetsFor(task) {
  return [
    ...(task.latest_submission ? [{id: task.latest_submission.id, kind: 'target_event_id', label: 'Current field submission'}] : []),
    ...task.observations.map(item => ({id: item.id, kind: 'observation_id', label: 'Current AI observation'})),
    ...(task.ai_review?.source?[{id:task.ai_review.source.daily_record_id,kind:'daily_record_id',source:{...task.ai_review.source},label:'Current surface analysis'}]:[]),
  ];
}

function harness(task, role = 'hq', requests = []) {
  const state = {calls: [], dailyCalls: [], loads: 0, dialog: null};
  const container = {
    dataset: {}, nodes: {},
    set innerHTML(html) {
      this.html = html;
      this.nodes = Object.fromEntries([...html.matchAll(/<[^>]+\bid=["']([^"']+)["'][^>]*>/g)].map(([tag, id]) => [id, Object.assign(new Element(), {disabled: /\sdisabled(?:\s|=|>)/.test(tag)})]));
    },
    get innerHTML() { return this.html; },
    setAttribute() {},
    querySelector(selector) { return selector.startsWith('#') ? this.nodes[selector.slice(1)] || null : null; },
    querySelectorAll() { return []; },
  };
  const context = {
    detailPollTimer: null, detailGeneration: 0, generation: 0,
    all: [task], selected: task.id, scope: 'week', activeSchedule: 'schedule-current',
    site: {code: 'brea', role}, material: {tasks: []}, requests,
    start: () => '2025-09-29', finish: () => '2025-10-05', detailWeek: () => '',
    esc: value => String(value ?? ''), short: value => value, stamp: value => value,
    tag: () => '', sourceChip: () => '', timeline: () => '', visionDailyPanel: () => '',
    AWSView: require(path.join(root, 'aws-view-model.js')),
    reportText: (ko, en) => ko, actions: {statusLabel: status => status},
    figure: () => '', images() {}, setTimeout() { return 1; }, clearTimeout() {},
    crypto: {randomUUID: () => 'review-current'},
    api: {
      taskDetail: async () => task, history: async () => ({items: []}), dailyRecords: async () => ({items: []}),
      review: async (...args) => { state.calls.push(JSON.parse(JSON.stringify(args))); return {}; },
      dailyReview: async (...args) => { state.dailyCalls.push(JSON.parse(JSON.stringify(args))); return {}; },
    },
    U: {dialog(title, html) {
      const form = formFrom(html);
      const dialog = {title, html, form, closed: false, el: {querySelector: () => form}, close() { this.closed = true; }};
      state.dialog = dialog;
      return dialog;
    }},
    load: async () => { state.loads++; },
    error(error) { throw error; },
  };
  vm.createContext(context);
  vm.runInContext(source.slice(source.indexOf('  const dailyId='),source.indexOf('  function photoFor(')),context);
  vm.runInContext(source.slice(begin, end), context);
  return {
    state, container,
    async render() { await context.detail(task.id, container, false); assert.equal(container.dataset.loaded, 'true'); },
    open(outcome = 'accept') { context.review(task, targetsFor(task), outcome); return state.dialog.form; },
  };
}

function aiTask(percent=91.28,options={}){
 const source={daily_record_id:'daily-current',candidate_id:'candidate-current',selection_version:2,raw_result_sha256:'a'.repeat(64)};
 return taskAt(null,{processing_route:'ai',status:'observation_review_pending',ai_review:{installed_percent:percent,required:true,can_review:true,can_accept:percent<90,can_complete:percent>=90,source},...options});
}
test('AI 80 percent offers observation acceptance and rejection',async()=>{
 const view=harness(aiTask(80));await view.render();assert.deepEqual(actions(view.container),['reject','accept']);
});
test('AI 90 percent offers manual completion and rejection',async()=>{
 const view=harness(aiTask(90));await view.render();assert.deepEqual(actions(view.container),['reject','complete']);
});
test('AI completion sends the exact bound daily source without a field submission',async()=>{
 const view=harness(aiTask());const form=view.open('complete');await submit(form);assert.equal(view.state.calls.length,1);assert.deepEqual(view.state.calls[0].slice(0,3),['brea','schedule-current','task-current']);assert.deepEqual(view.state.calls[0][3],{id:'review-current',outcome:'complete',daily_record_id:'daily-current',candidate_id:'candidate-current',expected_selection_version:2,raw_result_sha256:'a'.repeat(64),body:''});
});
test('AI surface rejection uses daily review so field proof is requested',async()=>{
 const view=harness(aiTask(80));const form=view.open('reject');form.elements.body.value='다시 촬영해 주세요';await submit(form);assert.equal(view.state.calls.length,0);assert.equal(view.state.dailyCalls.length,1);assert.equal(view.state.dailyCalls[0][1],'daily-current');assert.equal(view.state.dailyCalls[0][2].task_id,'task-current');assert.equal(view.state.dailyCalls[0][2].outcome,'reject');
});
test('AI 90 percent with pending change cannot confirm completion',async()=>{
 const task=aiTask(91);task.ai_review.can_complete=false;const view=harness(task,'hq',[pendingChange()]);await view.render();assert.equal(view.container.querySelector('#complete')?.disabled,true);assert.deepEqual(choices(view.open('complete')),['reject']);
});
test('a stale daily candidate cannot be positively reviewed',async()=>{
 const task=aiTask();const view=harness(task);const form=view.open('complete');task.ai_review.source={...task.ai_review.source,candidate_id:'replacement'};await submit(form);assert.equal(view.state.calls.length,0);assert.match(form.alert.textContent,/검토 대상/);
});
test('the AI completion button selects the daily source when an older observation also exists',async()=>{
 const task=aiTask();task.observations=[observation()];const view=harness(task);const form=view.open('complete');await submit(form);assert.equal(view.state.calls[0]?.[3].outcome,'complete');assert.equal(view.state.calls[0]?.[3].daily_record_id,'daily-current');assert.equal(view.state.calls[0]?.[3].observation_id,undefined);
});

function choices(form) { return form.elements.outcome.options.map(option => option.value).sort(); }
function actions(container) { return ['reject', 'accept', 'complete'].filter(id => container.querySelector('#' + id)); }
async function submit(form) { await form.onsubmit({preventDefault() {}, submitter: form.button}); }

test('100% submission offers rejection and completion as its only positive action', async () => {
  const view = harness(taskAt(100)); await view.render();
  assert.deepEqual(actions(view.container), ['reject', 'complete']);
});

test('35% submission offers rejection and acceptance without completion', async () => {
  const view = harness(taskAt(35)); await view.render();
  assert.deepEqual(actions(view.container), ['reject', 'accept']);
});

test('AI observation without a submission offers rejection and acceptance', async () => {
  const view = harness(taskAt(null, {processing_route: 'ai', observations: [observation()]})); await view.render();
  assert.deepEqual(actions(view.container), ['reject', 'accept']);
});

test('confirmed tasks and viewers have no decision actions', async () => {
  for (const [task, role] of [[taskAt(100, {status: 'confirmed'}), 'hq'], [taskAt(100), 'viewer']]) {
    const view = harness(task, role); await view.render(); assert.deepEqual(actions(view.container), []);
  }
});

test('100% submission dialog allows only complete and reject', () => {
  assert.deepEqual(choices(harness(taskAt(100)).open('complete')), ['complete', 'reject']);
});

test('partial submission and observation dialogs allow only accept and reject', () => {
  for (const task of [taskAt(35), taskAt(null, {processing_route: 'ai', observations: [observation()]})]) {
    assert.deepEqual(choices(harness(task).open()), ['accept', 'reject']);
  }
});

test('mixed target changes recompute decisions in both directions', () => {
  const form = harness(taskAt(100, {observations: [observation()]})).open('complete');
  assert.deepEqual(choices(form), ['complete', 'reject']);
  form.elements.target.change('1');
  assert.deepEqual(choices(form), ['accept', 'reject']);
  assert.ok(['accept', 'reject'].includes(form.elements.outcome.value), 'observation cannot retain complete');
  form.elements.outcome.change('accept');
  form.elements.target.change('0');
  assert.deepEqual(choices(form), ['complete', 'reject']);
  assert.ok(['complete', 'reject'].includes(form.elements.outcome.value), '100% submission cannot retain accept');
});

test('rejection requires a reason and positive decisions do not', () => {
  for (const [task, positive] of [[taskAt(100), 'complete'], [taskAt(35), 'accept']]) {
    const form = harness(task).open('reject');
    assert.equal(form.elements.body.required, true);
    form.elements.outcome.change(positive); assert.equal(form.elements.body.required, false);
    form.elements.outcome.change('reject'); assert.equal(form.elements.body.required, true);
  }
});

test('completion submits the exact current submission, site, schedule and task without prior acceptance', async () => {
  const view = harness(taskAt(100)); await view.render();
  view.container.querySelector('#complete').click();
  const form = view.state.dialog.form;
  assert.equal(form.elements.outcome.value, 'complete');
  form.elements.body.value = '완료 증빙 확인';
  await submit(form);
  assert.deepEqual(view.state.calls, [['brea', 'schedule-current', 'task-current', {
    id: 'review-current', outcome: 'complete', target_event_id: 'submission-current', body: '완료 증빙 확인',
  }]]);
  assert.equal(view.state.dialog.closed, true); assert.equal(view.state.loads, 1);
});

test('stale target selection never submits completion for an observation', async () => {
  const view = harness(taskAt(100, {observations: [observation()]}));
  const form = view.open('complete');
  form.elements.target.value = '1';
  await submit(form);
  assert.ok(view.state.calls.every(call => call[3].observation_id === 'observation-current' && ['accept', 'reject'].includes(call[3].outcome)));
});

test('stale target selection never submits acceptance for a 100% submission', async () => {
  const view = harness(taskAt(100, {observations: [observation()]}));
  const form = view.open('complete');
  form.elements.target.change('1');
  form.elements.outcome.value = 'accept';
  form.elements.target.value = '0';
  await submit(form);
  assert.ok(view.state.calls.every(call => call[3].target_event_id === 'submission-current' && ['complete', 'reject'].includes(call[3].outcome)));
});

test('100% submission with a pending change keeps rejection enabled and completion disabled', async () => {
  const view = harness(taskAt(100), 'hq', [pendingChange()]); await view.render();
  assert.deepEqual(actions(view.container), ['reject', 'complete']);
  assert.equal(view.container.querySelector('#reject').disabled, false);
  assert.equal(view.container.querySelector('#complete').disabled, true);
  assert.match(view.container.innerHTML, /<p\b[^>]*class=["']completion-blocked["'][^>]*role=["']status["']/);
  view.container.querySelector('#complete').click();
  assert.equal(view.state.dialog, null, 'a disabled native button must not open the completion dialog');
});

test('80% submission with a pending change retains acceptance', async () => {
  const view = harness(taskAt(80), 'hq', [pendingChange()]); await view.render();
  assert.deepEqual(actions(view.container), ['reject', 'accept']);
  assert.equal(view.container.querySelector('#reject').disabled, false);
  assert.equal(view.container.querySelector('#accept').disabled, false);
  assert.doesNotMatch(view.container.innerHTML, /completion-blocked/);
});

test('submission decisions follow its report and precede the related change request', async () => {
  const view = harness(taskAt(100), 'hq', [pendingChange()]); await view.render();
  const html = view.container.innerHTML;
  const report = html.indexOf('class="report-text"'), decision = html.indexOf('class="actions"');
  const reportEnd = html.indexOf('</div>', report) + '</div>'.length;
  const change = html.indexOf('class="panel-extension"'), changeButton = html.indexOf('data-request="change-current"');
  assert.ok(report >= 0 && reportEnd > report && decision >= reportEnd, 'decision actions must follow the current submission report');
  assert.ok(change > decision && changeButton > decision, 'related change request must follow the submission decisions');
});

test('pending change removes completion only from the 100% submission dialog', () => {
  const full = harness(taskAt(100), 'hq', [pendingChange()]).open('complete');
  assert.deepEqual(choices(full), ['reject']);
  assert.equal(full.elements.outcome.value, 'reject');
  assert.equal(full.elements.body.required, true);
  const partial = harness(taskAt(80), 'hq', [pendingChange()]).open('accept');
  assert.deepEqual(choices(partial), ['accept', 'reject']);
  assert.equal(partial.elements.outcome.value, 'accept');
});

test('completion opened before a pending change cannot submit after that change appears', async () => {
  const requests = [], view = harness(taskAt(100), 'hq', requests);
  const form = view.open('complete');
  assert.equal(form.elements.outcome.value, 'complete');
  requests.push(pendingChange());
  await submit(form);
  assert.deepEqual(view.state.calls, [], 'submit must recheck pending changes before calling the API');
  assert.equal(view.state.dialog.closed, false);
});

test('resolved requests restore completion and other-task requests do not block it', async () => {
  const requests = [{...pendingChange(), status: 'applied'}, {...pendingChange(), task_id: 'other-task'}];
  const view = harness(taskAt(100), 'hq', requests); await view.render();
  assert.equal(view.container.querySelector('#complete').disabled, false);
  assert.equal(view.container.querySelector('#reject').disabled, false);
  assert.doesNotMatch(view.container.innerHTML, /completion-blocked/);
  assert.deepEqual(choices(view.open('complete')), ['complete', 'reject']);
});
