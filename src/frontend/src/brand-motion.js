/* A one-use presentation hint only; authentication remains server-side. */
(function(){
  'use strict';
  const key='aloha-entry-motion-v1',duration=1650,ttl=60000;
  const reduced=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const storage={
    take(){try{const value=sessionStorage.getItem(key);sessionStorage.removeItem(key);return Number(value)}catch{return 0}},
    clear(){try{sessionStorage.removeItem(key)}catch{}},
    mark(){try{sessionStorage.setItem(key,String(Date.now()))}catch{}}
  };
  // Geometry is authored for this project; it contains no fetched assets.
  function scene(){return `<svg class="brand-scene" viewBox="0 0 640 430" fill="none" aria-hidden="true" focusable="false">
    <g class="scene-grid"><path d="M30 315 320 148 610 315 320 482ZM-20 255 320 59 660 255M-20 195 320-1 660 195M30 135 320-32 610 135M90 100v275M150 65v345M210 30v415M430 30v415M490 65v345M550 100v275"/></g>
    <g class="scene-plan scene-draft"><path d="M70 305 320 160 570 305 320 450ZM110 283 320 162 530 283 320 404ZM165 251l210 121M220 219l210 121M270 189l210 121M165 315l210-121M220 347l210-121M270 376l210-121"/></g>
    <g class="scene-structure"><path class="scene-floor" d="m110 276 210-121 210 121-210 121Z"/>
      <g class="scene-west"><path class="scene-wall" d="M110 276V135l210 121v141Z"/><path d="M110 135 320 14v141M320 256v141M145 156v140M200 188v140M260 222v140M110 205l210 121"/><path class="scene-glass" d="m145 174 55 32v91l-55-32Zm75 43 40 23v92l-40-23Z"/></g>
      <g class="scene-east"><path class="scene-wall" d="M320 256 530 135v141L320 397Z"/><path d="M530 135 320 14M320 326l210-121M375 225v140M435 190v140M495 156v140"/><path class="scene-glass" d="m340 259 35-20v104l-35 20Zm55-32 40-23v104l-40 23Zm60-35 40-23v104l-40 23Z"/></g>
      <path class="scene-roof" d="M110 135 320 14l210 121-210 121Z"/>
      <g class="scene-roof"><path d="M145 135 320 34l175 101-175 101ZM200 104l175 100M260 69l175 100M205 169 380 68"/><path stroke-width="3" d="M110 135 320 256 530 135"/></g>
    </g>
    <g class="scene-measure"><path d="M80 132V294m-5-159 10-6m-10 168 10-6M108 309l210 121m-210-128v14m210 107v14M342 418l210-121m-210 114v14m210-135v14"/></g>
    <text class="scene-label" x="30" y="260" transform="rotate(-90 30 260)">FROM PLAN TO PLACE</text>
    <circle class="scene-beacon" cx="320" cy="256" r="3"/><path class="scene-scan" d="M320 12v389"/>
  </svg>`}
  function start(){
    document.querySelectorAll('[data-brand-scene]').forEach(el=>{el.innerHTML=scene();if(!reduced()){
      const hero=el.closest('.hero');hero?.classList.add('brand-playing');setTimeout(()=>hero?.classList.remove('brand-playing'),duration);
    }});
    const form=document.querySelector('#sign-in');
    if(!location.pathname.startsWith('/fe/')){
      // A returned login or approval page cancels the prior attempt.
      storage.clear();
      form?.addEventListener('submit',event=>{if(!event.defaultPrevented&&!reduced())storage.mark()});
      return;
    }
    const stamp=storage.take(),age=Date.now()-stamp;
    if(!stamp||age<0||age>ttl||reduced())return;
    const fieldEntry=/\/(?:aws-)?02-field-submission\.html$/.test(location.pathname);
    const overlay=document.createElement('div');overlay.className='brand-entry brand-playing';overlay.setAttribute('aria-hidden','true');
    overlay.innerHTML='<div class="brand-entry-inner">'+scene()+'<span class="brand-entry-wordmark">ALOHA</span><span class="brand-entry-caption"'+(fieldEntry?' data-ko="현장을 준비하고 있어요" data-en="Preparing your site"':'')+'>'+(fieldEntry?'현장을 준비하고 있어요':'A SPACE TO BUILD TOGETHER')+'</span></div>';
    document.body.append(overlay);
    let timer,observer;
    function finish(){overlay.remove();clearTimeout(timer);observer?.disconnect();for(const event of ['keydown','pointerdown','focusin'])document.removeEventListener(event,finish,true);window.removeEventListener('pagehide',finish);motion?.removeEventListener?.('change',motionChange)}
    function motionChange(event){if(event.matches)finish()}
    const motion=window.matchMedia?.('(prefers-reduced-motion: reduce)');
    // Reveal controls before the user's first interaction reaches the app.
    for(const event of ['keydown','pointerdown','focusin'])document.addEventListener(event,finish,true);
    window.addEventListener('pagehide',finish);motion?.addEventListener?.('change',motionChange);
    // Start requests independently. A failed boot reveals its error immediately;
    // a slow boot still reveals the existing loading UI after this hard limit.
    function done(){return document.body.hasAttribute('data-load-error')||(fieldEntry&&document.body.dataset.ready==='true'&&document.body.dataset.entryReady==='true')}
    observer=new MutationObserver(()=>{if(done())finish()});
    observer.observe(document.body,{attributes:true,attributeFilter:['data-load-error','data-ready','data-entry-ready']});
    timer=setTimeout(finish,duration);
    if(done())finish();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
