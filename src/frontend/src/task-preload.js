/* A small idle queue, scoped to this page and cancelled on context changes. */
((root)=>{
  function create(){
    let generation=0;
    return {cancel(){generation++},run(items,load){
      const current=++generation,queue=items.slice(0,8);
      const idle=root.requestIdleCallback||((fn)=>setTimeout(fn,80));
      idle(()=>{for(let i=0;i<2;i++)(async()=>{while(queue.length&&current===generation&&(!root.document||root.document.visibilityState!=='hidden')){const item=queue.shift();try{await load(item)}catch{ /* Foreground requests retain their own error handling. */ }}})()});
    }};
  }
  if(typeof module!=='undefined')module.exports={create};else root.AlohaTaskPreload={create};
})(typeof window==='undefined'?globalThis:window);
