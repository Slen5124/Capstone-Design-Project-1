/* Evidence-backed counts; schedule dates alone never imply progress. */
((root)=>{
  const pending=(t,requests=[])=>['completion_requested','review_pending','observation_review_pending'].includes(t.status)||
    (t.id!=null&&Array.isArray(requests)&&requests.some(r=>r.task_id===t.id&&r.status==='pending'));
  function summarize(tasks=[],requests=[]){
    return {total:tasks.length,progressed:tasks.filter(t=>t.latest_submission||(t.observations||[]).some(o=>o.status==='observed')||['confirmed','accepted','ai_observation_accepted', 'completion_requested','review_pending','observation_review_pending'].includes(t.status)).length,
      confirmed:tasks.filter(t=>t.status==='confirmed').length,pending:new Set(tasks.filter(t=>pending(t,requests)).map(t=>t.id??t)).size};
  }
  const reasons=[['change_request','변경 요청'],['completion_requested','완료 확인 요청'],['review_pending','증빙 검토 대기'],['observation_review_pending','AI 관측 검토 대기']];
  function breakdown(tasks=[],requests=[]){
    const counts=Object.fromEntries(reasons.map(([key])=>[key,0])),seen=new Set();
    for(const task of tasks){
      const id=task.id??task;if(seen.has(id)||!pending(task,requests))continue;seen.add(id);
      const key=requests.some(r=>r.task_id===task.id&&r.status==='pending')?'change_request':task.status;
      if(key in counts)counts[key]++;
    }
    return counts;
  }
  const rows=counts=>reasons.filter(([key])=>Number(counts?.[key])>0).map(([key,label])=>({key,label,count:Number(counts[key])}));
  function currentProgress(tasks=[],origin,timeZone,today){
    const validDay=value=>{
      if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
      const parsed=new Date(value+'T00:00:00Z');
      return Number.isFinite(+parsed)&&parsed.toISOString().slice(0,10)===value?value:null;
    };
    const localDay=value=>{
      if(validDay(value))return value;
      if(typeof value!=='string'||!validDay(value.slice(0,10))||!/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(value))return null;
      const parsed=new Date(value);if(!Number.isFinite(+parsed))return null;
      try{
        const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:timeZone||'UTC',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(parsed).map(part=>[part.type,part.value]));
        return parts.year+'-'+parts.month+'-'+parts.day;
      }catch{return null;}
    };
    const submissions=tasks.map(task=>task.latest_submission?.details||{});
    const demo=submissions.some(details=>details.is_demo===true||typeof details.fixture_batch==='string'&&details.fixture_batch.trim());
    const date=demo?submissions.flatMap(details=>[details.reporting_week_start,details.scenario_as_of,details.captured_at]).map(localDay).filter(Boolean).sort().at(-1)||null:validDay(today);
    const finish=tasks.map(task=>validDay(task.planned_finish)).filter(Boolean).sort().at(-1),start=validDay(origin);
    const inProgress=tasks.length>0&&!tasks.every(task=>task.status==='confirmed');
    return {date,week:inProgress&&date&&start&&finish&&date>=start&&date<=finish?Math.floor((Date.parse(date)-Date.parse(start))/604800000)+1:null,basis:demo?'demo':'today'};
  }
  if(typeof module!=='undefined')module.exports={summarize,pending,breakdown,rows,currentProgress};else root.AlohaTaskSummary={summarize,pending,breakdown,rows,currentProgress};
})(typeof window==='undefined'?globalThis:window);
