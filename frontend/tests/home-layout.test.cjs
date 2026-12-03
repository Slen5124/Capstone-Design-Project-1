const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
execFileSync(process.execPath,['build.cjs'],{cwd:root});
const read=file=>fs.readFileSync(path.join(root,file),'utf8');
const home=read('dist/index.html');
assert(!/프로토타입|브라우저 저장|시연 초기화/.test(home));
assert(home.indexOf('class="home-stats"')>home.indexOf('class="map-stage"'),'summary metrics belong below the map');
assert(home.indexOf('class="home-stats"')<home.indexOf('<aside class="map-selection"'),'metrics stay inside the map card');
assert.equal((home.match(/class="home-stats"/g)||[]).length,1);
assert(home.indexOf('id="home-time-settings"')>home.indexOf('class="head-actions"')&&home.indexOf('id="home-time-settings"')<home.indexOf('id="add-site"'),'time settings belong beside add site');
assert(!home.includes('class="home-time-settings"'),'no separate settings card');
assert(home.includes('<script src="time-settings.js"></script>'));
for(const file of ['00-site-overview.html','01-hq-review.html','02-field-submission.html','03-weekly-report.html']){
  const html=read('dist/'+file);
  assert(!html.includes('<script src="time-settings.js"></script>'),file+' must not load time settings UI');
  assert(!/프로토타입|브라우저 저장|시연 초기화|화면 시안/.test(html));
  assert(!html.includes('class="bread"'),'no breadcrumb strip');
  if(file!=='02-field-submission.html')assert(!/href="02-field-submission.html[^\"]*"/.test(html),'no field workspace shortcuts');
}
assert(!/demo-reset|demo-controls/.test(read('src/ui.js')));
assert(!/field-api-link/.test(read('src/pages/field-api.js')));
assert(!read('src/pages/review-adapter.js').includes("$('.footer a')"),'review must not depend on the removed footer link');
assert(!/브라우저에 저장/.test(read('src/time-settings.js')));
const gantt=read('dist/00-site-overview.html');
assert(!gantt.includes('class="report-list"'));
assert(!gantt.includes('class="bottom"'));
console.log('PASS: map summary placement, home-only time settings and removed developer shortcuts');
