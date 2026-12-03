(() => {
  const failed=new WeakMap();
  const photoSelector='img[data-file],img[data-evidence-thumb],.selected-photo,.photo-original,.field-evidence-original,.large-photo,.dialog-content img,.photo img,.panel-photo img,.evidence-strip img,.history-photos img,.field-photo img,.field-evidence-open img,.task img,.field-task img';
  function photoSlot(img){
    if(!img.matches(photoSelector))return null;
    let frame=img.closest('.photo-frame,.home-photo-frame,.photo-original-frame,.field-evidence-open,.field-photo,.media-photo-slot,picture');
    if(!frame&&!img.matches('.selected-photo')){frame=document.createElement('span');frame.className='media-photo-slot';img.before(frame);frame.append(img)}
    return frame;
  }
  function state(img,value){
    const frame=photoSlot(img),empty=frame?.querySelector('.selected-empty,#photo-empty');
    if(value==='loading'&&!img.getAttribute('src')&&img.hidden&&empty&&!empty.hidden)value='empty';
    img.dataset.mediaState=value;
    if(frame){frame.dataset.mediaState=value;frame.setAttribute('aria-busy',String(value==='loading'))}
  }
  function clear(img){failed.get(img)?.remove();failed.delete(img);img.classList.remove('media-failed')}
  function failure(img){
    state(img,'error');
    if(!img.getAttribute('src')||img.hidden||failed.has(img)||img.closest('.photo-frame,.photo-original-frame,.field-evidence-open,.field-photo,.task,.field-task'))return;
    const english=window.AlohaI18n?.locale().startsWith('en');
    const box=document.createElement('div');box.className='media-error';box.setAttribute('role','status');
    const label=document.createElement('span');label.textContent=english?'Unable to load photo':'사진을 불러오지 못했습니다.';
    const retry=document.createElement('button');retry.type='button';retry.textContent=english?'Retry':'다시 불러오기';
    retry.onclick=()=>{const src=img.getAttribute('src');clear(img);state(img,'loading');img.src=src};
    box.append(label,retry);img.after(box);failed.set(img,box);
  }
  function inspect(img){
    clear(img);
    if(img.complete&&img.naturalWidth>0)state(img,'ready');
    else if(img.complete&&img.getAttribute('src'))failure(img);
    else state(img,'loading');
  }
  function scan(node){
    if(node instanceof HTMLImageElement)inspect(node);
    else if(node.nodeType===1)node.querySelectorAll('img').forEach(inspect);
  }
  document.addEventListener('error',event=>{if(event.target instanceof HTMLImageElement)failure(event.target)},true);
  document.addEventListener('load',event=>{
    const img=event.target;if(!(img instanceof HTMLImageElement))return;
    clear(img);if(img.naturalWidth>0)state(img,'ready');else failure(img);
  },true);
  const observer=new MutationObserver(records=>{
    for(const record of records){if(record.type==='attributes')scan(record.target);else record.addedNodes.forEach(scan)}
  });
  observer.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['src','srcset']});
  document.querySelectorAll('img').forEach(inspect);
})();
