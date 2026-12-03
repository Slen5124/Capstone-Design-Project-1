const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path'),root=path.resolve(__dirname,'..');let saved='';
const c={window:{},Date,JSON,structuredClone,crypto:require('node:crypto').webcrypto,localStorage:{getItem:()=>saved||null,setItem:(k,v)=>saved=v,removeItem:()=>saved=''}};vm.createContext(c);
for(const file of ['assets/demo-data.js','src/store.js'])vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),c);
const a=c.window.ALOHA,before=JSON.stringify(a.read());
assert.ok(a.weekTasks(6).some(t=>t.id==='38'),'actual February 14 start must appear in W6');
assert.ok(a.weekTasks(7).some(t=>t.id==='38'),'inspection remains in W7');
assert.ok(!a.weekSubmissions(6).some(s=>s.taskId==='36'),'W6 excludes W7 evidence');
assert.ok(a.weekSubmissions(7).some(s=>s.taskId==='36'),'W7 includes its submission');
assert.equal(a.taskInfo('38').task.start,'2025-02-17','original planned start stays unchanged');
assert.ok(a.read().extensions['44'].reason.includes('압력 시험'));
for(const task of [...a.completed(),...a.weekTasks(7)]){const info=a.taskInfo(task.id);assert.ok(info.photo,`missing photo ${task.id}`);assert.ok(fs.existsSync(path.join(root,info.photo)),`missing file ${info.photo}`);}
for(const id of ['38','42','43','44']){assert.equal(a.taskInfo(id).examplePhoto,true);assert.equal(a.latest(id),null);}
assert.equal(JSON.stringify(a.read()),before,'reference images must not create submissions or change reviews');
const gantt=fs.readFileSync(path.join(root,'src/templates/00-site-overview.html'),'utf8');assert.ok(!gantt.includes('id="view-report"'));assert.ok(!gantt.includes('id="make-report"'));
const report=fs.readFileSync(path.join(root,'src/templates/03-weekly-report.html'),'utf8');assert.ok(report.includes('assets/report-source.pdf'));assert.ok(report.includes('보고서 원본 보기'));
const projectHeaders=['00-site-overview','01-hq-review','03-weekly-report'].map(page=>fs.readFileSync(path.join(root,'dist',page+'.html'),'utf8'));
const titles=projectHeaders.map(html=>html.match(/<div class="heading"><div>(<h1>.*?<\/p>)/)?.[1]);
assert.ok(titles[0]?.startsWith('<h1>브레아 매장</h1>'));
assert.deepEqual(titles,[titles[0],titles[0],titles[0]],'all project pages use the same title and introduction');
assert.ok(projectHeaders.every(html=>html.includes('<nav class="tabs" aria-label="브레아 매장 메뉴">')&&html.includes('aria-current="page"')));
assert.ok(fs.existsSync(path.join(root,'assets/site-qr.png')));assert.ok(fs.statSync(path.join(root,'assets/report-source.pdf')).size>1000);
console.log('PASS: all weekly/completed photos resolve, examples preserve records, redundant actions removed, original report and QR bundled');
