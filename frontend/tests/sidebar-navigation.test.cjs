const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../src/pages/aws-native.js'),'utf8');
const navigation='  '+require('./function-source.cjs')(source,'function navigation(){');
assert.ok(navigation.startsWith('  function navigation(){'),'native navigation function must be available');
const link='const link='+require('./function-source.cjs')(source,'(file,task,store=chosenSite)=>{')+';';
const stores=[{id:'brea',name:'브레아',connected:true,count:2,actionsKnown:true},{id:'las-vegas',name:'라스베이거스',connected:true,count:0,actionsKnown:true},{id:'new & store',name:'새 매장',connected:true,count:0,actionsKnown:false}];
for(const page of ['home','gantt','review','report']){
  const links=stores.map(s=>({dataset:{liveSite:s.id}}));
  const elements={'.brand':{},'.site-list':{innerHTML:'',querySelectorAll:()=>links},'#home-menu':{}};
  const context={session:{role:"hq"},window:{},queueMicrotask:fn=>fn(),page,week:6,chosenSite:'brea',tasks:[],all:[],requests:[],pending:()=>false,site:{timezone:'America/Los_Angeles'},
    pendingRows:()=>'',catalogue:()=>stores,esc:value=>String(value).replace(/&/g,'&amp;').replace(/"/g,'&quot;'),
    $:selector=>elements[selector]||null,document:{querySelectorAll:()=>[]},
    selectSite:()=>{throw Error('Sidebar store selection must follow its detail link')},encodeURIComponent};
  vm.runInNewContext(link+'\n'+navigation+'\nnavigation();',context);
  const hrefs=[...elements['.site-list'].innerHTML.matchAll(/href="([^"]+)"/g)].map(match=>new URL(match[1],'https://example.invalid/fe/'));
  assert.equal(hrefs.length,stores.length);
  for(let i=0;i<stores.length;i++){
    assert.equal(hrefs[i].pathname,'/fe/00-site-overview.html',page+': every store opens its schedule detail');
    assert.equal(hrefs[i].searchParams.get('site'),stores[i].id,'store code remains scoped and encoded');
    assert.equal(hrefs[i].searchParams.get('week'),'6','selected week remains scoped');
    assert.equal(links[i].onclick,undefined,'home must not intercept store navigation');
  }
  assert.equal(new URL(elements['#home-menu'].href,'https://example.invalid/fe/').pathname,'/fe/index.html','the separate Home link stays available');
  assert.match(elements['.site-list'].innerHTML,/aria-label="대기 작업 2개">2<\/span>/,'known pending work is accessible');
  assert.match(elements['.site-list'].innerHTML,/aria-label="대기 작업 0개">0<\/span>/,'a known zero is shown explicitly');
  assert.match(elements['.site-list'].innerHTML,/class="site-check"[^>]*>—<\/span>/,'unknown counts do not imply completion');
  assert.ok(!elements['.site-list'].innerHTML.includes('✓'),'status checkmarks cannot replace pending counts');
}
console.log('PASS: all sidebar stores navigate to scoped schedule detail from every HQ page; Home remains separate');
