const test=require('node:test'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const root=path.resolve(__dirname,'../dist');
test('field feature modules have independent entry points and each bundle includes them exactly once',()=>{
 const notifications=require(path.join(root,'field-notifications.js')),submission=require(path.join(root,'field-submission.js')),language=require(path.join(root,'site-chat-language.js'));
 for(const fn of ['create','notificationRecords','rejectionNotifications'])assert.equal(typeof notifications[fn],'function');
 for(const fn of ['bind','markup','submissionCheck'])assert.equal(typeof submission[fn],'function');
 for(const fn of ['t','lang','observe'])assert.equal(typeof language[fn],'function');
 for(const [bundle,modules] of [['pages/field-api.js',['daily-photo.js','field-ai.js','field-notifications.js','field-submission.js']],['site-chat.js',['site-chat-language.js']]]){
  const body=fs.readFileSync(path.join(root,bundle),'utf8');for(const module of modules){const part=fs.readFileSync(path.join(root,module),'utf8');assert.equal(body.split(part).length-1,1,module+' must be bundled once');}
 }
});
