const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const DailyPhoto=require('../src/daily-photo.js');
const source=fs.readFileSync(path.join(__dirname,'../src/pages/aws-native.js'),'utf8');
const helper=source.split('\n').find(line=>line.includes('function warmHomePhotos'));
test('home prefetch uses the selected authorized site and explicit photo mapping, including the map-only home',()=>{
 const calls=[],c={chosenSite:'brea',site:{code:'brea'},tasks:[{id:'t1',latest_submission:{files:[{id:'brea-photo'}]}},{id:'t2'}],dailyItems:[],start:()=> '2025-02-10',finish:()=> '2025-02-16',DailyPhoto,
 storeScope:{site:{code:'las-vegas'},tasks:[{id:'v1'}],dailyItems:[{primary_task_id:'v1',observation_date:'2025-09-10',photo_file_id:'vegas-photo'}],start:'2025-09-08',end:'2025-09-14'},
 photos:{warm:(site,ids)=>calls.push({site,ids:Array.from(ids).filter(Boolean)})}};
 vm.createContext(c);vm.runInContext(helper+'\nwarmHomePhotos();',c);
 assert.deepEqual(calls.pop(),{site:'brea',ids:['brea-photo']});
 c.chosenSite='las-vegas';vm.runInContext('warmHomePhotos();',c);
 assert.deepEqual(calls.pop(),{site:'las-vegas',ids:['vegas-photo']});
 c.storeScope={};vm.runInContext('warmHomePhotos();',c);assert.equal(calls.length,0);
 assert.match(source,/if\(connected\)warmHomePhotos\(\);/);
});
