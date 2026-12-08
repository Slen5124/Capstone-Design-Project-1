/* Same-origin test connection; AWS credentials remain on the server. */
window.AWSConnection = {
  async open(role='hq') {
    let session;
    const bootstrap=globalThis.document?.getElementById('aloha-session-bootstrap');
    if(bootstrap){
      bootstrap.remove();
      try{
        const snapshot=JSON.parse(bootstrap.textContent),value=snapshot.session,age=Date.now()-snapshot.issued_at;
        if(Number.isFinite(snapshot.issued_at)&&age>=-1000&&age<=15000&&['hq','field'].includes(value?.role)&&(role==null||value.role===role)&&value.status==='approved'&&!value.needs_relogin&&typeof value.csrf==='string'&&value.csrf.length>=16&&typeof value.site_code==='string'&&typeof value.schedule_id==='string')session=value;
      }catch{ /* Older or malformed HTML retains the authenticated endpoint fallback. */ }
    }
    if(!session){
      const response=await fetch('/session',{cache:'no-store',credentials:'same-origin'});
      if(!response.ok)throw Object.assign(Error(response.status===401?'로그인 세션이 만료됐습니다.':'AWS 연결 상태를 확인해 주세요.'),{status:response.status});
      session=await response.json();
    }
    role=role??session.role;
    if(!['hq','field'].includes(role))throw Error('로그인한 계정의 역할을 확인하세요.');
    window.AWSConnection.role=session.role;
    const api=new ProjectAPI({baseUrl:location.origin,token:'',fetcher:(url,options={})=>{
      const target=new URL(url);if(target.origin!==location.origin)throw Error('다른 서버로 요청할 수 없습니다.');
      const headers={...options.headers,'X-CSRF-Token':session.csrf};delete headers.Authorization;
      return fetch('/gateway/'+role+target.pathname+target.search,{...options,headers,credentials:'same-origin'});
    },scope:role,cacheTtlMs:15000});
    if (session.csrf && globalThis.crypto?.subtle) {
      try {
        const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(session.csrf));
        api.previewCacheNamespace=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
      } catch { /* Memory previews still work if browser storage/crypto is unavailable. */ }
    }
    return {api,session};
  },
  weekStart(week){return new Date(Date.UTC(2025,0,6)+(week-1)*604800000).toISOString().slice(0,10);},
  week(){const n=Number(new URLSearchParams(location.search).get('week'))||7;return n>=1&&n<=15&&Number.isInteger(n)?n:7;}
};
