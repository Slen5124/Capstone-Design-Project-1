(() => {
  const key='aloha-display-settings-v1';
  const defaults=()=>({baseSiteId:'seoul-dosan',zones:{}});
  const sites=()=>[...new Map([...window.ALOHA_SITE_CATALOG,...(window.ALOHA_REFERENCE_CITIES||[]),...window.ALOHA.read().sites].map(s=>[s.id,s])).values()];
  function read(){
    try{
      const value=JSON.parse(localStorage.getItem(key));
      if(value&&sites().some(s=>s.id===value.baseSiteId)&&value.zones&&typeof value.zones==='object')return value;
    }catch{}
    return defaults();
  }
  const validZone=zone=>typeof zone==='string'&&!!window.SiteTime.read(zone).local;
  function site(id){
    const value=sites().find(s=>s.id===id);if(!value)return null;
    const zone=read().zones[id];
    return {...value,timeZone:validZone(zone)?zone:value.timeZone};
  }
  function save(value){
    if(!sites().some(s=>s.id===value.baseSiteId))throw Error('기준 매장을 선택해 주세요.');
    const zones={};
    for(const s of sites()){
      const zone=value.zones?.[s.id];
      if(zone!==undefined){if(!validZone(zone))throw Error(s.name+' 시간대를 확인해 주세요.');zones[s.id]=zone;}
    }
    if(!validZone(zones[value.baseSiteId]||site(value.baseSiteId)?.timeZone))throw Error('기준 매장의 시간대를 먼저 설정해 주세요.');
    try{localStorage.setItem(key,JSON.stringify({baseSiteId:value.baseSiteId,zones}));}
    catch{throw Error('시간 설정을 저장하지 못했습니다. 브라우저 저장 공간과 저장 허용 설정을 확인해 주세요.');}
    document.dispatchEvent(new CustomEvent('aloha:settings-changed'));
  }
  window.AlohaPreferences={read,save,sites,site,baseSite:()=>site(read().baseSiteId)};
  addEventListener('storage',e=>{if(e.key===key||e.key===null)document.dispatchEvent(new CustomEvent('aloha:settings-changed'));});
})();
