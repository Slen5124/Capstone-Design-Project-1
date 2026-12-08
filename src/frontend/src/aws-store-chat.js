/* Resolve map stores against authorized AWS records, never against demo tasks. */
((root)=>{
  const monday=value=>{const d=new Date(value+'T00:00:00Z');if(!Number.isFinite(+d))throw Error('공정표 시작일을 확인하세요.');d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));return d.toISOString().slice(0,10)};
  function match(id,sites,defaultCode){
    // The existing Brea test mapping is explicit; all other IDs must match DB codes.
    const code=id==='brea'&&defaultCode==='brea-weekly-test-20261109'?defaultCode:id;
    return sites.find(s=>s.code===code)||null;
  }
  const mappable=s=>Number.isFinite(s?.lat)&&Number.isFinite(s?.lon)&&Math.abs(s.lat)<=90&&Math.abs(s.lon)<=180;
  function localizedNames(site){
    let details=site?.description;
    if(typeof details==='string'){try{details=JSON.parse(details)}catch{details=null}}
    if(!details||typeof details!=='object'||Array.isArray(details))details={};
    const ko=site?.name_ko||details.name_ko,en=site?.name_en||details.name_en;
    if(typeof ko!=='string'||typeof en!=='string'||typeof site?.name!=='string'||!ko.trim()||!en.trim()||ko.trim()!==site.name.trim())return {};
    return {name_ko:ko.trim(),name_en:en.trim()};
  }
  function displayName(site,locale){
    const local=String(locale||'').toLowerCase().startsWith('en')?site?.name_en||site?.english:site?.name_ko;
    return local||site?.name_default||site?.name||'';
  }
  function catalogue(displaySites,sites,defaultCode){
    const result=displaySites.map(s=>{const record=match(s.id,sites,defaultCode),names=localizedNames(record);return {...s,...(names.name_ko===s.name?names:{}),connected:!!record}});
    const represented=new Set(result.map(s=>match(s.id,sites,defaultCode)?.code).filter(Boolean));
    for(const s of sites){
      if(represented.has(s.code))continue;
      result.push({id:s.code,name:s.name,...localizedNames(s),city:s.address||'',timeZone:s.timezone,lat:s.latitude,lon:s.longitude,connected:true});
      represented.add(s.code);
    }
    return result;
  }
  async function resolve({id,name,sites,defaultCode,api,week,isCurrent=()=>true}){
    const site=match(id,sites,defaultCode);
    const check=()=>{if(!isCurrent())throw Object.assign(Error('선택 매장이 변경되었습니다.'),{name:'AbortError'})};
    if(!site)return {ready:true,connected:false,name,reason:'이 매장은 현재 AWS 조회 목록에 없습니다. 매장 등록과 계정의 조회 권한을 확인해야 합니다.'};
    const schedules=await api.schedules(site.code);check();
    const schedule=schedules[0]?.id;
    if(!schedule){
      let source;
      try{if(api.sourceMaterial)source=await api.sourceMaterial(site.code)}catch(e){if(e.status!==404&&!String(e.message).includes('색인이 없습니다'))throw e}
      check();
      if(source)return {api,ready:true,connected:true,registered:true,sourceOnly:true,source,site,name,role:site.role||'viewer',page:'home',start:null,schedule:null};
      return {ready:true,connected:false,registered:true,site,name,reason:'AWS에 매장은 등록되어 있지만 공정표가 아직 없습니다.'};
    }
    const all=(await api.tasks(site.code,schedule)).items;check();
    if(!all.length)return {ready:true,connected:false,registered:true,site,name,reason:'AWS 공정표에 등록된 작업이 아직 없습니다.'};
    const origin=monday(all.map(t=>t.original_start||t.planned_start).filter(Boolean).sort()[0]);
    const start=new Date(Date.parse(origin)+(week-1)*604800000).toISOString().slice(0,10);
    const end=new Date(Date.parse(start)+6*86400000).toISOString().slice(0,10);
    // Viewers can inspect tasks/progress, but are not participants in company requests.
    const canReadRequests=['field','hq'].includes(site.role);
    const dailyRequest=api.dailyRecords
      ? Promise.resolve().then(()=>api.dailyRecords(site.code,{schedule_id:schedule,date_from:start,date_to:end,limit:31})).then(x=>({items:x.items||[]})).catch(e=>({items:[],error:e.message||String(e)}))
      : Promise.resolve({items:[]});
    const [weekly,requests,daily]=await Promise.all([api.tasks(site.code,schedule,start),canReadRequests?api.changeRequests(site.code,schedule):Promise.resolve({items:[]}),dailyRequest]);check();
    const last=all.map(t=>t.planned_finish||t.original_finish||t.planned_start).filter(Boolean).sort().at(-1);
    const weekCount=Math.max(week,Math.floor((Date.parse(last)-Date.parse(origin))/604800000)+1);
    return {api,site,schedule,role:site.role||'viewer',page:'home',week,start,end,origin,weekCount,name,ready:true,connected:true,all,tasks:weekly.items,requests:requests.items,canReadRequests,dailyItems:daily.items,dailyError:daily.error||''};
  }
  const model={match,resolve,monday,catalogue,mappable,displayName};if(typeof module!=='undefined')module.exports=model;else root.AWSStoreChat=model;
})(typeof window==='undefined'?globalThis:window);
