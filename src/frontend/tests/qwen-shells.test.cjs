const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../dist');
test('private page templates preserve the five chat shells',{skip:!fs.existsSync(path.join(root,'aws-index.html'))},()=>{
  for(const page of ['index','00-site-overview','01-hq-review','02-field-submission','03-weekly-report']){
    const html=fs.readFileSync(path.join(root,'aws-'+page+'.html'),'utf8');
    assert.ok(html.includes('id="chat-widget"'));assert.ok(html.includes('id="chat-launcher"'));
    assert.ok(html.includes('qwen-chat-model.js?v='));assert.ok(!html.includes('site-copilot.js'));
  }
  const home=fs.readFileSync(path.join(root,'aws-index.html'),'utf8');
  assert.ok(home.includes('aws-map.js?v='));assert.ok(home.includes('assets/project-site-catalog.js?v='));
});
