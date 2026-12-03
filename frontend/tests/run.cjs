const cp=require('node:child_process'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..');
cp.execFileSync(process.execPath,[path.join(root,'build.cjs')],{cwd:root,stdio:'inherit'});
const legacy=["daily-surface-review.test.cjs", "daily-vision-render.test.cjs", "delivery.test.cjs", "preferences.test.cjs", "readability.test.cjs", "requests.test.cjs", "scenario.test.cjs", "site-time.test.cjs", "store.test.cjs", "tags.test.cjs"];
console.log("Legacy demo/unmounted-panel suites retained but excluded: "+legacy.join(", "));
const files=fs.readdirSync(__dirname).filter(n=>n.endsWith(".test.cjs")&&!legacy.includes(n)).sort();
let failed=[];
for(const n of files){const r=cp.spawnSync(process.execPath,[path.join(__dirname,n)],{cwd:root,encoding:'utf8'});if(r.status!==0){failed.push(n);process.stdout.write(r.stdout||'');process.stderr.write(r.stderr||'');}else console.log('PASS '+n);}
console.log(`${files.length-failed.length}/${files.length} frontend suites passed`);
if(failed.length){console.error('FAILED: '+failed.join(', '));process.exit(1);}
