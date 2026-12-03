const assert = require('node:assert/strict');
const ProjectAPI = require('../src/project-api.js');

(async () => {
  let received;
  const api = new ProjectAPI({
    baseUrl:'http://localhost:8002', token:'fixture',
    fetcher:async(url, options) => {
      received = {url, options};
      return new Promise((_,reject) => options.signal.addEventListener('abort', () => reject(new DOMException('cancelled','AbortError')), {once:true}));
    }
  });
  const controller = new AbortController();
  const pending = api.file('brea','photo',{preview:true,signal:controller.signal,priority:'low'});
  assert.match(received.url,/\/brea\/files\/photo\?preview=true$/);
  assert.equal(received.options.priority,'low');
  controller.abort();
  await assert.rejects(pending,{name:'AbortError'});
  assert.equal(received.options.signal.aborted,true);
  const downloads=[];
  const other = new ProjectAPI({baseUrl:'http://localhost:8002',token:'fixture',fetcher:async(url)=>{
    downloads.push(url);return {ok:true,blob:async()=>new Blob(['image'])};
  }});
  await other.file('vegas','photo');
  assert.equal(new URL(downloads[0]).search,'','explicit downloads preserve the original route');
  console.log('PASS: preview priority, scoped cancellation and original download route');
})().catch(error=>{console.error(error);process.exitCode=1;});
