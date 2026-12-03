const assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const values = new Map();
const c = vm.createContext({window:{ALOHA:{read:()=>({sites:[]})}}, Date,
  localStorage:{getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v)},
  document:{dispatchEvent(){}},CustomEvent:class{},addEventListener(){}});
const load=f=>vm.runInContext(fs.readFileSync(path.join(__dirname,'..',f),'utf8'),c);
load('assets/site-catalog.js');load('src/site-time.js');load('src/preferences.js');
let P=c.window.AlohaPreferences;
assert.equal(P.baseSite().id,'seoul-dosan');
P.save({baseSiteId:'brea',zones:{brea:'America/New_York'}});
assert.equal(P.baseSite().timeZone,'America/New_York');
load('src/preferences.js');P=c.window.AlohaPreferences;
assert.equal(P.baseSite().id,'brea');
assert.throws(()=>P.save({baseSiteId:'missing',zones:{}}),/기준 매장/);
assert.throws(()=>P.save({baseSiteId:'brea',zones:{brea:'Wrong/Zone'}}),/시간대/);
assert.equal(P.baseSite().timeZone,'America/New_York');
const result=c.window.SiteTime.read('Europe/London',new Date('2026-11-05T18:00:00Z'),'America/New_York');
assert.equal(result.base,'11.05 13:00');
assert.equal(result.offset,'UTC+00:00');
assert.equal(result.baseOffset,'UTC-05:00');
const rollover=c.window.SiteTime.read('America/Los_Angeles',new Date('2026-12-31T18:00:00Z'),'Asia/Seoul');
assert.equal(rollover.local,'12.31 10:00');
assert.equal(rollover.base,'01.01 03:00');
assert.equal(c.window.SiteTime.read('America/Los_Angeles',new Date('2026-07-05T18:00:00Z'),'America/New_York').baseOffset,'UTC-04:00');
c.localStorage.setItem=()=>{throw Error('quota');};
assert.throws(()=>P.save({baseSiteId:'brea',zones:{}}),/저장/);
assert.equal(P.baseSite().timeZone,'America/New_York');
console.log('PASS: configurable reference site, validated time zones, persistence and failed writes');

load('assets/project-site-catalog.js');load('src/preferences.js');P=c.window.AlohaPreferences;
assert.equal(c.window.ALOHA_SITE_CATALOG.length,9);
assert.equal(new Set(c.window.ALOHA_SITE_CATALOG.map(s=>s.id)).size,9);
assert(c.window.ALOHA_SITE_CATALOG.every(s=>!s.schedule),'schedule IDs and task counts are read through the authorized API, not public assets');
assert.equal(P.site('boulder').timeZone,'America/Denver');
assert.equal(P.site('michigan-ave').timeZone,'America/Chicago');
assert.equal(P.site('seoul-dosan').timeZone,'Asia/Seoul','reference clock cities remain valid outside the project list');
assert(!c.window.ALOHA_SITE_CATALOG.some(s=>s.id.includes('test')||s.reference));
console.log('PASS: 9 actual project schedules remain separate from reference clock cities');
