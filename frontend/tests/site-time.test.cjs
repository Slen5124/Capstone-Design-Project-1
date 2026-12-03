const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const context = { window: {}, Date };
const root = path.resolve(__dirname, '..');
for (const file of ['assets/site-catalog.js', 'src/site-time.js']) {
  vm.runInNewContext(fs.readFileSync(path.join(root, file), 'utf8'), context);
}
const { SiteTime, ALOHA_SITE_CATALOG: sites } = context.window;

const pacific = sites.find(site => site.id === 'brea').timeZone;
const winter = SiteTime.read(pacific, new Date('2026-11-05T18:00:00Z'));
assert.equal(winter.local, '11.05 10:00');
assert.equal(winter.korea, '11.06 03:00');
const summer = SiteTime.read(pacific, new Date('2026-07-05T18:00:00Z'));
assert.equal(summer.local, '07.05 11:00');
assert.equal(summer.korea, '07.06 03:00');
for (const site of sites) assert.ok(SiteTime.read(site.timeZone).local, site.id);
assert.equal(SiteTime.read(undefined).local, null);
assert.equal(SiteTime.read('Unknown/City').local, null);
console.log('PASS: map clocks handle date rollover, daylight saving and unconfigured time zones');
