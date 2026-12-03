const assert = require('node:assert/strict');
const fs = require('node:fs');
const FieldAPI = require('../src/pages/field-api.js');
const source = fs.readFileSync(require.resolve('../src/pages/field-api.js'), 'utf8');

assert.equal(FieldAPI.monday('2025-02-12'), '2025-02-10');
assert.equal(FieldAPI.scheduleOrigin({items: [
  {start: '2025-02-12'},
  {original_start: '2025-02-18'},
  {start: '2025-02-10'},
]}), '2025-02-10');
assert.equal(FieldAPI.weekStart('2025-01-06', 6), '2025-02-10');
assert.equal(FieldAPI.weekStart('2025-08-11', 6), '2025-09-15');
assert.equal(FieldAPI.weekNumber('2025-02-10', '2025-01-06'), 6);
assert.equal(FieldAPI.queryWeek(new URLSearchParams('week=6'), 1), 6);
assert.equal(FieldAPI.queryWeek(new URLSearchParams('week=0'), 1), 1);

const sites = [{code: 'brea', name: 'Brea'}, {code: 'las-vegas', name: 'Las Vegas'}];
assert.equal(FieldAPI.pickSite(sites, 'las-vegas').code, 'las-vegas');
assert.throws(() => FieldAPI.pickSite(sites, 'unknown-site'), /권한/);
assert.equal(FieldAPI.link('03-weekly-report.html', {mode: 'api', site: 'las-vegas', week: 6}),
  '03-weekly-report.html?mode=api&site=las-vegas&week=6');
assert.match(source, /127\.0\.0\.1:8002/);
assert.doesNotMatch(source, /127\.0\.0\.1:8001/);
assert.doesNotMatch(source, /Date\.UTC\(2025,\s*0,\s*6\)/);
assert.doesNotMatch(source, /Date\.parse\(home\.period_start\)\+4\*86400000/);
assert.match(source, /api-captured.*value = local\.toISOString/);

console.log('PASS: field site scope, schedule-origin weeks and scoped navigation links');
