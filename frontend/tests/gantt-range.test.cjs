const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../src/pages/aws-native.js'),'utf8'),start=source.indexOf('  function ganttRange('),end=source.indexOf('  function renderGantt(',start);
assert.ok(start>=0,'planned and requested bars must share a bounded visible range');
const c={day:86400000};vm.createContext(c);vm.runInContext(source.slice(start,end)+';this.range=ganttRange',c);
const d=s=>Date.parse(s),from=d('2025-09-28'),to=d('2025-10-06');
for(const [a,b] of [['2025-09-01','2025-12-01'],['2025-09-20','2025-10-01'],['2025-10-05','2025-10-20']]){const r=c.range(from,to,d(a),d(b));assert.ok(r.left>=0&&r.width>=0&&r.left+r.width<=100.000001)}
assert.equal(c.range(from,to,d('2025-09-01'),d('2025-09-20')).width,0);
assert.equal(c.range(from,to,d('2025-10-20'),d('2025-10-22')).width,0);
assert.equal(c.range(from,to,NaN,to).width,0);
const full=c.range(from,to,d('2025-09-01'),d('2025-12-01'));assert.equal(full.left,0);assert.equal(full.width,100);
assert.ok(Math.abs(c.range(from,to,d('2025-10-05'),d('2025-10-20')).width-200/9)<.000001);
console.log('PASS: planned/extension ranges clip both endpoints and preserve inclusive dates');
