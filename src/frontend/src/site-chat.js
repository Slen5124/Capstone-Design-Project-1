/* Human site conversation. Uses the existing authenticated API instance. */
((root) => {
  const siteCommunicationAvailable=site=>site?.site_communication_enabled===true;
  const chatAccessIssue=error=>error?.identityChanged?'identity':error?.status===401?'login':error?.status===403?'permission':'checking';
  const attachmentUUID=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
  function chatAttachmentPath(site,message,file) {
    if(!/^[A-Za-z0-9_-]+$/.test(site)||!attachmentUUID(message)||!attachmentUUID(file))throw Error('Invalid attachment reference.');
    return '/sites/'+encodeURIComponent(site)+'/chat/messages/'+message+'/attachments/'+file;
  }
  async function connectSiteChat({open,role,selectedSite}) {
    const {api,session}=await open(role),sites=await api.sites();
    const site=sites.find(item=>item.code===(selectedSite||session.site_code));
    if(!site)throw Error('배정된 매장을 선택하세요. Select an assigned site.');
    return {api,site,session,role:site.role||session.role,name:site.name,connected:true};
  }
  class SiteChatState {
    constructor({api,site,uuid=()=>crypto.randomUUID()}) {
      Object.assign(this,{api,site,uuid,messages:new Map(),after:0,hasOlder:false,text:'',searchText:'',attachments:[],audience:{kind:'all',codes:[]},visibility:'site',replyTo:null,filter:{},generation:0});
    }
    path(suffix) { return '/sites/'+encodeURIComponent(this.site)+'/chat/'+suffix; }
    get(path,api=this.api) { return api.request(path,{signal:new AbortController().signal}); }
    invalidate() { this.generation++; }
    suspend() { this.invalidate();this.members=null;this.messages.clear();this.changedMessages=[];this.after=0;this.hasOlder=false;this.moreNew=false;this.unread=0;this.notificationUnread=0;this.needsAuth=true; }
    checkIdentity(members) {
      if(!members.user_id||!['hq','field'].includes(members.role))throw Object.assign(Error('대화 권한을 확인하세요.'),{status:403});
      if((members.site_code&&members.site_code!==this.site)||(this.identity&&this.identity!==JSON.stringify([members.user_id,members.role,this.site]))){
        this.text='';this.searchText='';this.filter={};this.pending=null;this.clearFiles();this.cancelReply();
        throw Object.assign(Error('로그인 계정 또는 권한이 바뀌었습니다. 새로고침해 주세요.'),{identityChanged:true});
      }
    }
    async authorize(api=this.api) {
      const initialGeneration=this.generation;
      try {
        const members=await this.get(this.path('members'),api);
        if(initialGeneration!==this.generation)return false;
        this.checkIdentity(members);this.identity=JSON.stringify([members.user_id,members.role,this.site]);this.api=api;this.identityEndpoint=members.identity_endpoint===true;
        if(!await this.load({reset:true}))return false;
        this.members=members;this.needsAuth=false;this.accessIssue=null;this.accessMessage='';return true;
      } catch(error) {this.suspend();throw error;}
    }
    rows() { return [...this.messages.values()].sort((a,b)=>a.sequence-b.sequence); }
    addFiles(files) {
      if(this.sending)throw Object.assign(Error('Attachment operation is busy.'),{code:'fileBusy'});
      const incoming=[...files];
      if(this.attachments.length+incoming.length>3)throw Object.assign(Error('Choose up to three files.'),{code:'fileLimit'});
      for(const file of incoming){
        if(!/\.(jpe?g|png|webp|pdf|docx|xlsx|txt)$/i.test(file.name))throw Object.assign(Error('Unsupported attachment type.'),{code:'fileType'});
        if(!file.size||file.size>10*1024*1024)throw Object.assign(Error('Each attachment must be 1 byte to 10 MiB.'),{code:'fileSize'});
      }
      this.attachments.push(...incoming.map(file=>({id:this.uuid(),file,uploaded:false,status:'selected'})));
    }
    removeFile(id) { if(!this.sending){const index=this.attachments.findIndex(file=>file.id===id);if(index>=0)this.attachments.splice(index,1);} }
    clearFiles() { this.attachments.splice(0); }
    setAudience(kind,codes=[]) {
      if(this.replyTo)return;
      const previous=this.audience.kind;
      this.audience={kind,codes:kind==='disciplines'?[...new Set(codes)]:[],...(kind==='users'?{user_ids:[...new Set(codes)].sort()}:{})};
      if(kind==='all')this.visibility='site';else if(kind==='hq'||previous!==kind)this.visibility='recipients_and_hq';
    }
    reply(message) { this.replyTo=message.id;this.audience={kind:message.audience.kind,codes:[...message.audience.codes],...(message.audience.user_ids?{user_ids:[...message.audience.user_ids]}:{})};this.visibility=message.visibility; }
    cancelReply() { this.replyTo=null;this.setAudience('all'); }
    async load({reset=false,filter=this.filter,before}={}) {
      const generation=reset?++this.generation:this.generation;
      if(reset){this.filter={...filter};this.messages.clear();this.after=0;this.hasOlder=false;}
      const query=new URLSearchParams({limit:'50'});
      if(this.filter.mine)query.set('mine','true');
      if(this.filter.sent)query.set('sent','true');
      if(this.filter.discipline)query.set('discipline',this.filter.discipline);
      if(this.filter.q)query.set('q',this.filter.q);
      if(before)query.set('before',before);else if(this.after)query.set('after',this.after);
      const data=await this.get(this.path('messages')+'?'+query);
      if(generation!==this.generation)return false;
      if(this.identity){const checked=await this.get(this.path(this.identityEndpoint?'identity':'members'));if(generation!==this.generation)return false;this.checkIdentity(checked);}
      this.changedMessages=data.messages;
      for(const m of data.messages)this.messages.set(m.id,m);
      if(before||reset)this.hasOlder=!!data.has_more;
      if(!before)this.after=Math.max(this.after,data.next_after||0,...data.messages.map(m=>m.sequence));
      this.unread=data.unread_count||0;
      this.notificationUnread=data.notification_unread_count||0;
      this.moreNew=!reset&&!before&&!!data.has_more;
      return true;
    }
    older() { const first=this.rows()[0];return first?this.load({before:first.sequence}):Promise.resolve(false); }
    async read(ids) {
      const generation=this.generation;
      const unread=[...new Set(ids)].filter(id=>this.messages.has(id)&&!this.messages.get(id).is_read);
      if(!unread.length)return;
      await this.api.request(this.path('read'),{method:'POST',body:{message_ids:unread}});
      if(generation!==this.generation)return;
      const notified=unread.filter(id=>this.messages.get(id).is_recipient).length;
      for(const id of unread)this.messages.get(id).is_read=true;
      this.notificationUnread=Math.max(0,(this.notificationUnread||0)-notified);
      this.unread=Math.max(0,(this.unread||0)-unread.length);
    }
    async send(onProgress=()=>{}) {
      if(this.sending)throw Object.assign(Error('Attachment operation is busy.'),{code:'fileBusy'});
      const text=this.text.trim();
      if(!text||text.length>4000)throw Error('Message must contain 1–4,000 characters.');
      if(this.audience.kind==='disciplines'&&!this.audience.codes.length)throw Error('Choose at least one discipline.');
      if(this.audience.kind==='users'&&!this.audience.user_ids?.length)throw Error('Choose at least one recipient.');
      const files=[...this.attachments],generation=this.generation;
      const ensureCurrent=()=>{if(generation!==this.generation)throw Object.assign(Error('Obsolete send response.'),{stale:true});};
      const content={text,audience:this.audience,visibility:this.audience.kind==='all'?'site':this.audience.kind==='hq'?'recipients_and_hq':this.visibility,reply_to:this.replyTo,...(files.length?{file_ids:files.map(file=>file.id)}:{})};
      const signature=JSON.stringify(content);
      if(this.pending?.signature!==signature)this.pending={signature,body:{client_message_id:this.uuid(),...JSON.parse(signature)}};
      this.sending=true;
      try{
        for(const attachment of files){
          ensureCurrent();
          if(attachment.uploaded)continue;
          attachment.status='uploading';onProgress();ensureCurrent();
          try{
            const result=await this.api.upload(this.site,attachment.file,{id:attachment.id,purpose:'chat'});ensureCurrent();
            if(String(result.id)!==attachment.id)throw Error('Attachment upload reference does not match.');
            attachment.uploaded=true;attachment.status='uploaded';onProgress();
          }catch(error){if(generation!==this.generation){attachment.status='selected';ensureCurrent();}attachment.status='error';onProgress();throw error;}
        }
        ensureCurrent();const result=await this.api.request(this.path('messages'),{method:'POST',body:this.pending.body});ensureCurrent();
        const message=result.message||result;
        this.pending=null;this.text='';this.clearFiles();this.cancelReply();return message;
      }finally{this.sending=false;}
    }
  }
  if(typeof module!=='undefined'){module.exports={SiteChatState,connectSiteChat,siteCommunicationAvailable,chatAccessIssue,chatAttachmentPath};return;}
  root.SiteChatState=SiteChatState;
  const $=(s,p=document)=>p.querySelector(s),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const {t,lang}=root.SiteChatLanguage;
  const drafts=new Map(),maxAuthRetries=5;let reusableFrame=null,connectionIssue=false,searchOpen=false;let context,panel,nav,button,state,scope='',active=false,timer,authNoticeTimer,backoff=3000,busy=false,readBusy=false,observer,fallbackContext,connecting,windowBlurred=false,routeGeneration=0;
  const headingOriginals=new Map();let pageTitle=null,appliedPageTitle='',headingObserver;
  const downloadURLs=new Set();
  const renderedIDs=new Set();
  let activityVersion=0,pollDue=0,retryVisibleRead=false;
  const clearDownloads=()=>{for(const url of downloadURLs)URL.revokeObjectURL(url);downloadURLs.clear();};
  let fileChoiceIntent,pendingFileChoice,pendingFilter;
  const viewFilter=()=>pendingFilter?.current===state?pendingFilter.filter:state.filter;
  const desired=()=>new URLSearchParams(location.search).get('view')==='site-chat';
  const activeContext=()=>root.AWSChatContext?.()||root.SiteChatContext?.()||fallbackContext;
  const isField=()=>document.body.classList.contains('field-manager');
  const connected=()=>!!(context?.api&&context?.site?.code);
  const visible=()=>active&&connected()&&!document.hidden&&!windowBlurred&&panel&&!panel.hidden;
  const valid=()=>visible()&&state?.members;
  const attachmentsEnabled=()=>state?.members?.attachment_limits?.max_files===3&&state.members.attachment_limits.max_bytes_per_file>=10*1024*1024;
  const error=message=>{if(panel)$('[data-sc-error]',panel).textContent=message||'';};
  function refreshStatus() {
    const control=panel?.querySelector('[data-sc-refresh]'),status=panel?.querySelector('[data-sc-connection]');
    const blocked=state?.identityChanged||state?.accessIssue==='login',loading=busy||!!state?.sending;
    if(control){control.disabled=loading||!visible()||!!blocked;control.textContent=t(loading?'refreshing':state?.needsAuth?'reconnect':'refresh');control.setAttribute('aria-busy',String(loading));}
    if(status){const kind=blocked?'login':state?.accessIssue==='permission'?'permission':navigator.onLine===false?'offline':state?.needsAuth||!state?.members?'checking':connectionIssue?'retrying':'connected';status.dataset.state=kind;status.textContent=t('status_'+kind);}
    const toggle=panel?.querySelector('[data-sc-search-toggle]');if(toggle){toggle.disabled=!valid()||!!state?.sending;toggle.setAttribute('aria-label',t('search'));toggle.title=t('search');}
    const placeholder=panel?.querySelector('.sc-reconnect-placeholder');
    if(placeholder){const issue=state?.identityChanged?'identity':state?.accessIssue||'checking';placeholder.querySelector('strong').textContent=t(issue==='identity'||issue==='login'?'status_login':issue==='permission'?'status_permission':'status_checking');placeholder.querySelector('p').textContent=t(issue==='identity'?'identityReload':issue==='login'?'loginHelp':issue==='permission'?'permissionHelp':'protectedDraft');}
  }
  function setRecipients(ids) {
    if(!state?.members||state.replyTo||state.sending)return;
    const required=state.members.members.filter(m=>m.role==='hq'&&m.id!==state.members.user_id).map(m=>m.id);
    const visibility=state.visibility;
    state.setAudience('users',[...ids,...required]);state.visibility=visibility;composer();remember();
  }
  function setBusy(value) {busy=value;refreshStatus();}
  function activity() {
    const slowed=backoff>3000;activityVersion++;backoff=3000;
    // Keep an already-sooner poll: continuous typing must not postpone it.
    if(slowed&&valid()&&!busy)schedule(Math.min(3000,pollDue?Math.max(0,pollDue-Date.now()):3000));
  }
  function pageHeading(value=active) {
    headingObserver?.disconnect();
    if(!value){
      for(const [node,original] of headingOriginals){if(node.isConnected&&node.textContent===original.applied)node.textContent=original.text;if(original.noTranslate===null)node.removeAttribute('data-no-translate');else node.setAttribute('data-no-translate',original.noTranslate);}
      headingOriginals.clear();if(pageTitle!==null&&document.title===appliedPageTitle)document.title=pageTitle;pageTitle=null;appliedPageTitle='';return;
    }
    const nodes=document.querySelectorAll('.heading h1,.bread [aria-current="page"],.breadcrumb [aria-current="page"],.bread>span:last-child,.breadcrumb>span:last-child');
    if(pageTitle===null||document.title!==appliedPageTitle)pageTitle=document.title;
    appliedPageTitle='alo · '+t('title');if(document.title!==appliedPageTitle)document.title=appliedPageTitle;
    for(const node of nodes){
      if(node.childElementCount)continue;
      let original=headingOriginals.get(node);
      if(!original)original={text:node.textContent,noTranslate:node.getAttribute('data-no-translate')};else if(node.textContent!==original.applied)original.text=node.textContent;
      original.applied=t('title');headingOriginals.set(node,original);node.dataset.noTranslate='true';if(node.textContent!==original.applied)node.textContent=original.applied;
    }
    headingObserver||=new MutationObserver(()=>{if(active)pageHeading();});
    for(const node of nodes)headingObserver.observe(node,{childList:true,subtree:true,characterData:true});
    const title=document.querySelector('title');if(title)headingObserver.observe(title,{childList:true,subtree:true,characterData:true});
  }
  function audienceLabel(message) {
    const audience=message.audience;
    if(audience.kind==='all')return t('everyone');
    if(audience.kind==='hq')return t('hqThread');
    if(audience.kind==='users')return (audience.user_ids?.filter(id=>state?.members?.members.find(m=>m.id===id)?.role!=='hq').map(id=>audience.users?.find(m=>m.id===id)?.display_name||state?.members?.members.find(m=>m.id===id)?.display_name||t('people')).join(', ')||t('hqRecipients'))+' · '+t(message.visibility==='site'?'public':'private');
    return audience.codes.map(code=>audience.disciplines?.find(d=>d.code===code)?.name||disciplineName(code)).join(', ')+' · '+t(message.visibility==='site'?'public':'private');
  }
  function disciplineName(code) {const item=state?.members?.disciplines?.find(d=>d.code===code);return (lang()==='en'&&item?.name_en)||item?.name||code;}
  function remember(key=scope,current=state) {if(current?.identity)drafts.set(current.identity,{text:current.text,audience:current.audience,visibility:current.visibility,replyTo:current.replyTo,pending:current.pending,attachments:current.attachments});}
  function authNotice(changed=false) {
    const issue=changed?'identity':state?.accessIssue||'checking';
    if(issue==='checking'&&state?.silentChecking){error('');return;}
    const message=issue==='identity'?(lang()==='en'?'Your account or role changed. Reload before opening chat.':'로그인 계정 또는 권한이 바뀌었습니다. 새로고침 후 대화를 열어 주세요.'):
      issue==='login'?(lang()==='en'?'Your sign-in session expired. Sign in again to continue.':'로그인 세션이 만료됐습니다. 다시 로그인해 주세요.'):
      issue==='permission'?(state?.accessMessage||(lang()==='en'?'Confirm your site assignment and disciplines with head office.':'본사에서 매장 배정과 담당분야를 확인해 주세요.')):
      (lang()==='en'?'Checking your connection. Your draft is kept.':'연결을 확인하고 있습니다. 작성 중인 내용은 유지됩니다.');
    error(message+' ');const box=$('[data-sc-error]',panel);
    if(issue==='identity'||issue==='login'){const link=document.createElement('a');link.href=issue==='identity'?location.href:'/login';link.textContent=issue==='identity'?(lang()==='en'?'Reload':'새로고침'):(lang()==='en'?'Sign in':'로그인');box.append(link);}
    if(issue!=='identity'){const retry=document.createElement('button');retry.type='button';retry.textContent=issue==='permission'?(lang()==='en'?'Check access again':'권한 다시 확인'):t('retry');retry.dataset.scAuthRetry='';retry.onclick=()=>{state.authAttempts=0;state.accessIssue='checking';authNotice();recover();};box.append(' ',retry);}
  }
  let participantDialog=null;
  function closeParticipants(){participantDialog?.close();participantDialog=null;}
  function showParticipants(){
    if(!valid()||!state?.members||state.needsAuth)return;
    closeParticipants();const content=$('.sc-people',panel).cloneNode(true);content.className='sc-participant-list';content.querySelector('h3')?.remove();content.dataset.scParticipantDialog='';
    participantDialog=root.DemoUI.dialog(t('people'),content.outerHTML,{onClose:()=>{participantDialog=null;}});
  }
  function protect(current,error,silent=false) {
    if(current!==state)return;
    closeParticipants();
    const changed=error.identityChanged||current.identityChanged;
    const issue=chatAccessIssue(error);
    if(issue!=='checking'||!current.accessIssue)current.accessIssue=issue;
    clearTimeout(authNoticeTimer);authNoticeTimer=null;
    current.silentChecking=silent&&current.accessIssue==='checking';
    if(current.silentChecking)current.authAttempts=0;
    if(error.message)current.accessMessage=error.message;
    if(issue!=='checking')clearDownloads();
    if(issue==='permission'||changed){current.clearFiles();current.pending=null;fileChoiceIntent=null;pendingFileChoice=null;}
    if(['permission','login','identity'].includes(current.accessIssue))current.authAttempts=maxAuthRetries;
    current.suspend();observer?.disconnect();pendingFilter=null;retryVisibleRead=false;
    renderedIDs.clear();refreshStatus();
    if(changed){drafts.clear();current.authAttempts=maxAuthRetries;current.identityChanged=true;current.text='';current.searchText='';current.filter={};current.pending=null;}
    for(const selector of ['.sc-items','.sc-people','.sc-filters','.sc-recipient-list'])$(selector,panel)?.replaceChildren();
    $('.sc-items',panel).innerHTML='<div class="sc-reconnect-placeholder" role="status"><span aria-hidden="true">···</span><strong>'+t(changed||issue==='login'?'status_login':issue==='permission'?'status_permission':'status_checking')+'</strong><p>'+t(changed?'identityReload':issue==='login'?'loginHelp':issue==='permission'?'permissionHelp':'protectedDraft')+'</p></div>';
    $('.sc-recipient-list',panel).textContent=t('recipientsPending');
    $('.sc-scope',panel).textContent='';$('.sc-filter-label',panel).textContent='';button.textContent=t('title');
    $('.sc-older',panel).hidden=true;$('.sc-new',panel).hidden=true;
    panel.querySelectorAll('form select,.sc-search input,.sc-search button,.sc-send,[data-sc-cancel],[data-sc-select-all],[data-sc-select-none],[data-sc-visibility]').forEach(el=>el.disabled=true);
    const search=$('.sc-search input',panel);if(search)search.value='';
    $('textarea',panel).value='';$('textarea',panel).hidden=false;$('textarea',panel).disabled=true;$('textarea',panel).placeholder=t('protectedDraft');$('[data-sc-counter]',panel).textContent='';
    $('.sc-attachments',panel)?.replaceChildren();panel.querySelectorAll('[data-sc-file-input],[data-sc-attach]').forEach(el=>el.disabled=true);
    authNotice(changed);refreshStatus();
  }
  function failure(error,current=state) {
    if(current!==state)return;
    if(error.status===401||error.status===403||error.identityChanged){protect(current,error);schedule();}
    else {if(error.status>=500||(!error.status&&!error.code))connectionIssue=true;errorMessage(error);refreshStatus();}
  }
  function errorMessage(value) {error(value?.code&&t(value.code)!==value.code?t(value.code):value?.message||t('connection'));}
  async function recover() {
    if(!visible()||busy||!state?.needsAuth||state.identityChanged||((state.authAttempts||0)>=maxAuthRetries&&state.accessIssue!=='checking'))return;
    const current=state;setBusy(true);current.authAttempts=(current.authAttempts||0)+1;
    try{
      let authorized;
      try{authorized=await current.authorize();}
      catch(e){
        if(e.identityChanged||![401,403].includes(e.status)||!root.AWSConnection)throw e;
        const fresh=await connectSiteChat({open:role=>root.AWSConnection.open(role),role:null,selectedSite:current.site});if(current!==state||!visible())return;
        if(!siteCommunicationAvailable(fresh.site)||fresh.role==='viewer')throw Object.assign(Error('대화 권한을 확인하세요.'),{status:403});
        authorized=await current.authorize(fresh.api);
      }
      if(!authorized||current!==state||!visible())return;
      clearTimeout(authNoticeTimer);authNoticeTimer=null;current.silentChecking=false;
      current.authAttempts=0;connectionIssue=false;backoff=3000;renderFrame();members();renderMessages(true);remember();error('');applyPendingFileChoice();
    }catch(e){if(current===state){protect(current,e);}}
    finally{if(current===state){setBusy(false);schedule();}}
  }
  function navigation() {
    if(nav?.isConnected)return;
    const parent=isField()?$('.field-title')?.parentElement:$('.tabs')?.parentElement;
    if(!parent)return;
    nav=isField()?document.createElement('nav'):$('.tabs');
    if(isField()){
      nav.className='site-chat-field-menu';nav.setAttribute('aria-label',t('title'));
      const work=document.createElement('button');work.type='button';work.textContent=t('tasks');work.dataset.scTasks='';work.dataset.noTranslate='true';work.onclick=()=>activate(false);nav.append(work);
      ($('#field-notifications')||$('.field-title')).after(nav);
    }
    button=nav.querySelector('[data-site-chat-shell]')||document.createElement('button');button.type='button';if(!isField())button.className='tab';button.dataset.siteChatTab='';button.dataset.noTranslate='true';button.textContent=t('title');button.disabled=false;button.removeAttribute('aria-disabled');button.onclick=()=>activate(true);if(!button.isConnected)nav.append(button);
    panel=reusableFrame||document.createElement('section');reusableFrame=null;panel.id='site-chat';panel.dataset.noTranslate='true';panel.className='site-chat';panel.hidden=true;panel.setAttribute('aria-label',t('title'));nav.after(panel);
  }
  function activate(value,updateURL=true) {
    active=value;
    if(updateURL){const url=new URL(location.href);if(value)url.searchParams.set('view','site-chat');else url.searchParams.delete('view');history.replaceState(null,'',url);}
    if(!panel)return;
    pageHeading(value);
    panel.hidden=!value;button?.setAttribute('aria-pressed',String(value));button?.classList.toggle('active',value);
    nav.querySelector('[data-sc-tasks]')?.setAttribute('aria-pressed',String(!value));
    for(const el of nav.parentElement.children){
      if([nav,panel].includes(el))continue;
      const keep=isField()?el.matches('.field-title,.field-notifications'):el.matches('.heading,.bread,.breadcrumb');
      if(!keep)el.classList.toggle('site-chat-suspended',value);
    }
    nav.querySelectorAll('a[aria-current],a.active').forEach(el=>{if(value){el.dataset.scWasActive='';el.classList.remove('active');el.removeAttribute('aria-current');}});
    if(!value)nav.querySelectorAll('[data-sc-was-active]').forEach(el=>{el.classList.add('active');el.setAttribute('aria-current','page');delete el.dataset.scWasActive;});
    document.body.classList.toggle('site-chat-open',value);clearTimeout(timer);
    if(value&&updateURL){if(state?.members)poll();else sync();}
  }
  function chatMarkup(siteName='') {return '<header class="sc-header"><div class="sc-room-mark" aria-hidden="true"><svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 3V6a2 2 0 0 1 2-2Z"/><path d="M7 9h10M7 13h6"/></svg></div><div><p>'+esc(siteName)+'</p><span class="sc-connection-state" data-sc-connection role="status" aria-live="polite"></span></div><form id="site-chat-search-form" class="sc-search" role="search"'+(searchOpen?'':' hidden')+'><label class="sc-visually-hidden" for="site-chat-search">'+t('search')+'</label><input id="site-chat-search" name="q" type="search" maxlength="200" autocomplete="off" placeholder="'+t('searchPlaceholder')+'"><button type="submit" aria-label="'+t('searchSubmit')+'" title="'+t('searchSubmit')+'"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg></button><button type="button" data-sc-search-clear>'+t('searchClear')+'</button></form><button type="button" class="sc-refresh" data-sc-refresh>'+t('refresh')+'</button><button type="button" data-sc-people>'+t('members')+'</button><button type="button" class="sc-search-toggle" data-sc-search-toggle aria-controls="site-chat-search-form" aria-expanded="'+String(searchOpen)+'" aria-label="'+t('search')+'" title="'+t('search')+'"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg></button></header><div class="sc-layout"><aside class="sc-filters" aria-label="'+t('all')+'"></aside><div class="sc-thread"><div class="sc-filter-label"></div><div class="sc-messages" tabindex="0" aria-label="'+t('title')+'"><button type="button" class="sc-older" hidden>'+t('older')+'</button><div class="sc-items"></div></div><button type="button" class="sc-new" hidden>'+t('more')+'</button><form class="sc-composer"><div class="sc-reply" hidden><span>'+t('replying')+'</span><button type="button" data-sc-cancel aria-label="'+t('cancel')+'">×</button></div><div class="sc-settings"><span>'+t('visibility')+'</span><div class="sc-visibility-toggle" role="group" aria-label="'+t('visibility')+'"><button type="button" data-sc-visibility="site" aria-pressed="true">'+t('visibilityAll')+'</button><button type="button" data-sc-visibility="recipients_and_hq" aria-pressed="false">'+t('visibilitySelected')+'</button></div></div><fieldset class="sc-targets"><legend>'+t('recipient')+'</legend><p class="sc-hq-required" data-sc-hq-required>'+t('hqRequired')+'</p><div class="sc-recipient-actions"><button type="button" data-sc-select-all>'+t('selectAll')+'</button><button type="button" data-sc-select-none>'+t('selectNone')+'</button></div><div class="sc-recipient-list"></div></fieldset><div class="sc-scope"></div><textarea name="text" rows="3" maxlength="4000" required aria-label="'+t('placeholder')+'" placeholder="'+t('placeholder')+'"></textarea><div class="sc-attachments" aria-live="polite"></div><div class="sc-attach-tools"><button type="button" data-sc-attach>'+t('attach')+'</button><input type="file" data-sc-file-input multiple accept=".jpg,.jpeg,.png,.webp,.pdf,.docx,.xlsx,.txt" hidden><small>'+t('attachmentHint')+'</small></div><div class="sc-compose-bottom"><small data-sc-counter>0 / 4,000</small><button type="submit" class="sc-send">'+t('send')+'</button></div><p class="sc-error" data-sc-error role="alert"></p><p class="sc-note">'+t('note')+'</p></form></div><aside class="sc-people" aria-label="'+t('people')+'"></aside></div>';}
  function updateFrame(markup) {
    const template=document.createElement('template');template.innerHTML=markup;
    const sync=(target,source)=>{
      for(let i=0;i<source.childNodes.length;i++){
        const next=source.childNodes[i],old=target.childNodes[i];
        if(!old){target.append(next.cloneNode(true));continue;}
        if(old.nodeType!==next.nodeType||old.nodeName!==next.nodeName){old.replaceWith(next.cloneNode(true));continue;}
        // A delayed native chooser must never target a reused input in another scope.
        if(next.nodeName==='INPUT'&&next.getAttribute('type')==='file'){old.replaceWith(next.cloneNode(true));continue;}
        if(next.nodeType===3){if(old.nodeValue!==next.nodeValue)old.nodeValue=next.nodeValue;continue;}
        if(next.nodeType!==1)continue;
        for(const attr of [...old.attributes])if(!next.hasAttribute(attr.name))old.removeAttribute(attr.name);
        for(const attr of next.attributes)if(old.getAttribute(attr.name)!==attr.value)old.setAttribute(attr.name,attr.value);
        sync(old,next);
      }
      while(target.childNodes.length>source.childNodes.length)target.lastChild.remove();
    };
    sync(panel,template.content);
    // Reset live input properties as well as markup at every authorization boundary.
    panel.querySelectorAll('form').forEach(form=>form.reset());
    panel.querySelectorAll('input,textarea').forEach(input=>{if(input.type!=='checkbox')input.value='';});
  }
  function renderFrame() {
    renderedIDs.clear();
    updateFrame(chatMarkup(context.name||context.site.name||context.site.code));
    $('[data-sc-refresh]',panel).onclick=manualRefresh;refreshStatus();
    $('.sc-send',panel).disabled=!state.members||!!state.sending;
    panel.oninput=panel.onchange=panel.onpointerdown=panel.onkeydown=activity;
    const form=$('.sc-composer',panel);
    form.elements.text.value=state.text;
    form.elements.text.oninput=()=>{state.text=form.elements.text.value;$('[data-sc-counter]',panel).textContent=state.text.length+' / 4,000';remember();};
    $('[data-sc-select-all]',panel).onclick=()=>setRecipients(state.members?.members.filter(m=>m.role==='field'&&m.id!==state.members.user_id).map(m=>m.id)||[]);
    $('[data-sc-select-none]',panel).onclick=()=>setRecipients([]);
    panel.querySelectorAll('[data-sc-visibility]').forEach(button=>button.onclick=()=>{if(!state.members||state.replyTo||state.sending)return;if(state.audience.kind==='all'||state.audience.kind==='hq')state.setAudience('users',state.members.members.filter(m=>m.id!==state.members.user_id&&(state.audience.kind!=='hq'||m.role==='hq')).map(m=>m.id));state.visibility=button.dataset.scVisibility;composer();remember();});
    $('[data-sc-cancel]',panel).onclick=()=>{state.cancelReply();composer();remember();};
    $('[data-sc-people]',panel).onclick=showParticipants;
    $('.sc-older',panel).onclick=async()=>{if(busy||!valid())return;const current=state,box=$('.sc-messages',panel),height=box.scrollHeight;setBusy(true);try{await current.older();if(current!==state)return;renderMessages();box.scrollTop+=box.scrollHeight-height;}catch(e){failure(e,current);}finally{if(current===state){setBusy(false);schedule();}}};
    $('.sc-new',panel).onclick=()=>{const box=$('.sc-messages',panel);box.scrollTop=box.scrollHeight;$('.sc-new',panel).hidden=true;markVisible();};
    $('.sc-messages',panel).onscroll=markVisible;
    form.onsubmit=send;
    const picker=$('[data-sc-file-input]',panel),pickerState=state;
    $('[data-sc-attach]',panel).onclick=()=>{if(pickerState!==state||!valid()||!attachmentsEnabled()||state.sending)return;fileChoiceIntent={picker,state,identity:state.identity,site:state.site};picker.click();};
    picker.onchange=()=>{const files=[...picker.files],intent=fileChoiceIntent?.picker===picker?fileChoiceIntent:picker.isConnected&&pickerState===state&&valid()&&attachmentsEnabled()?{picker,state,identity:state.identity,site:state.site}:null;if(fileChoiceIntent?.picker===picker)fileChoiceIntent=null;picker.value='';if(!files.length||!intent||intent.state!==state||intent.identity!==state.identity||intent.site!==state.site||state.identityChanged)return;pendingFileChoice={...intent,files};applyPendingFileChoice();};
    renderAttachments();
    const search=$('.sc-search',panel);search.elements.q.value=state.searchText||state.filter.q||'';search.querySelectorAll('input,button').forEach(el=>el.disabled=!state.members);
    const searchToggle=$('[data-sc-search-toggle]',panel);searchToggle.onclick=()=>{if(!valid()||state.sending)return;searchOpen=!searchOpen;search.hidden=!searchOpen;searchToggle.setAttribute('aria-expanded',String(searchOpen));if(searchOpen)search.elements.q.focus();};
    const clear=$('[data-sc-search-clear]',search);clear.hidden=!search.elements.q.value&&!state.filter.q;
    search.elements.q.oninput=()=>{state.searchText=search.elements.q.value;clear.hidden=!state.searchText&&!state.filter.q;};
    const applySearch=()=>{const q=search.elements.q.value.trim();state.searchText=q;search.elements.q.value=q;clear.hidden=!q;applyFilter({...viewFilter(),q});};
    search.onsubmit=event=>{event.preventDefault();applySearch();};
    search.elements.q.onsearch=()=>{if(!search.elements.q.value)applySearch();};
    clear.onclick=()=>{search.elements.q.value='';applySearch();search.elements.q.focus();};
    observer?.disconnect();observer=new IntersectionObserver(markVisible,{root:$('.sc-messages',panel),threshold:.1});
  }
  function composer() {
    const form=$('.sc-composer',panel),a=state.audience,locked=!!state.replyTo||!!state.sending||!state.members;
    $('.sc-reply',panel).hidden=!state.replyTo;
    panel.querySelectorAll('[data-sc-visibility]').forEach(button=>{button.setAttribute('aria-pressed',String(button.dataset.scVisibility===state.visibility));button.title=button.dataset.scVisibility==='recipients_and_hq'?t('hqOversight'):t('public');button.disabled=locked||a.kind==='hq';});
    panel.querySelectorAll('[data-sc-select-all],[data-sc-select-none]').forEach(button=>button.disabled=locked);
    panel.querySelectorAll('[data-sc-target]').forEach(box=>{const member=state.members?.members.find(m=>m.id===box.value);box.checked=a.kind==='all'||(a.kind==='users'?a.user_ids.includes(box.value):a.kind==='hq'?member?.role==='hq':member?.role==='hq'||member?.disciplines.some(code=>a.codes.includes(code)));box.disabled=locked;});
    $('.sc-scope',panel).textContent=audienceLabel(state);
    $('[data-sc-counter]',panel).textContent=state.text.length+' / 4,000';renderAttachments();
    $('.sc-send',panel).disabled=locked||(a.kind==='users'&&!a.user_ids.length);
    if(state.sending){form.querySelectorAll('input,textarea,select,button').forEach(el=>el.disabled=true);$('.sc-search',panel).querySelectorAll('input,button').forEach(el=>el.disabled=true);}
  }
  function renderAttachments() {
    const list=$('.sc-attachments',panel);if(!list)return;
    const enabled=attachmentsEnabled();list.hidden=!enabled;$('.sc-attach-tools',panel).hidden=!enabled;panel.querySelectorAll('[data-sc-attach],[data-sc-file-input]').forEach(el=>el.disabled=!enabled||!!state.sending);
    list.innerHTML=state.attachments.map(file=>'<div class="sc-selected-file"><span>'+esc(file.file.name)+'</span><small>'+Math.max(1,Math.ceil(file.file.size/1024))+' KB'+(file.status==='uploading'?' · '+t('uploading'):file.status==='uploaded'?' · '+t('uploaded'):file.status==='error'?' · '+t('uploadError'):'')+'</small><button type="button" data-sc-remove-file="'+esc(file.id)+'" aria-label="'+esc(t('removeFile')+' '+file.file.name)+'"'+(state.sending?' disabled':'')+'>×</button></div>').join('');
    list.querySelectorAll('[data-sc-remove-file]').forEach(button=>button.onclick=()=>{state.removeFile(button.dataset.scRemoveFile);renderAttachments();remember();});
  }
  function applyPendingFileChoice() {
    if(!pendingFileChoice||!valid())return;
    const choice=pendingFileChoice;pendingFileChoice=null;
    if(choice.state!==state||choice.identity!==state.identity||choice.site!==state.site||!attachmentsEnabled())return;
    try{state.addFiles(choice.files);renderAttachments();remember();error('');}catch(e){errorMessage(e);}
  }
  async function downloadAttachment(message,file,button) {
    if(!valid())return;
    const current=state,generation=current.generation;button.disabled=true;
    try{
      const path=chatAttachmentPath(current.site,message.id,file.file_id),blob=await current.api.request(path,{blob:true});
      if(current!==state||generation!==current.generation)return;
      const url=URL.createObjectURL(blob);downloadURLs.add(url);
      const link=document.createElement('a');link.href=url;link.download=String(file.filename||'attachment').replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').slice(0,255);document.body.append(link);link.click();link.remove();
      setTimeout(()=>{if(downloadURLs.delete(url))URL.revokeObjectURL(url);},1000);
    }catch(e){failure(e,current);}finally{if(button.isConnected)button.disabled=false;}
  }
  function members() {
    const data=state.members,filters=$('.sc-filters',panel);
    $('.sc-send',panel).disabled=!!state.sending;
    if(!attachmentsEnabled()&&state.attachments.length){state.clearFiles();state.pending=null;}
    $('.sc-search',panel).querySelectorAll('input,button').forEach(el=>el.disabled=false);
    filters.innerHTML='<p>'+t('title')+'</p><button type="button" data-sc-filter="all">'+t('all')+'</button><button type="button" data-sc-filter="mine">'+t('mine')+'</button><button type="button" data-sc-filter="sent">'+t('sent')+'</button><p>'+t('disciplines')+'</p>'+data.disciplines.filter(d=>d.active).map(d=>'<button type="button" data-sc-filter="'+esc(d.code)+'">'+esc(disciplineName(d.code))+'</button>').join('')+'<small>'+t('scope')+'</small>';
    filters.querySelectorAll('button').forEach(b=>b.onclick=()=>{const filter=b.dataset.scFilter,q=viewFilter().q;applyFilter({...(q?{q}:{}),...(filter==='all'?{}:filter==='mine'?{mine:true}:filter==='sent'?{sent:true}:{discipline:filter})});});
    $('.sc-people',panel).innerHTML='<h3>'+t('people')+' <small>'+data.members.length+'</small></h3>'+['hq','field'].map(role=>'<h4>'+t(role)+'</h4>'+data.members.filter(m=>m.role===role).map(m=>'<div class="sc-person"><span class="sc-avatar">'+esc(m.display_name?.slice(0,1)||'?')+'</span><div><strong>'+esc(m.display_name)+'</strong><small>'+esc(role==='hq'?t('hq'):m.disciplines.map(disciplineName).join(', ')||t('noDiscipline'))+'</small></div></div>').join('')).join('');
    $('.sc-recipient-list',panel).innerHTML=data.members.filter(m=>m.role==='field'&&m.id!==data.user_id).map(m=>'<label><input type="checkbox" data-sc-target value="'+esc(m.id)+'"><span><strong>'+esc(m.display_name)+'</strong><small>'+esc(m.role==='hq'?t('hq'):m.disciplines.map(disciplineName).join(', ')||t('field'))+'</small></span></label>').join('');
    panel.querySelectorAll('[data-sc-target]').forEach(box=>box.onchange=()=>{if(state.replyTo||state.sending)return;setRecipients([...panel.querySelectorAll('[data-sc-target]:checked')].map(b=>b.value));});
    if(!panel.querySelector('[data-sc-target]'))$('.sc-recipient-list',panel).textContent=t('noExtraRecipients');
    composer();filterLabel();
  }
  async function applyFilter(filter) {
    if(!valid()||state.sending)return;
    if(busy){pendingFilter={current:state,filter};return;}
    const current=state;clearTimeout(timer);setBusy(true);error('');
    try{await current.load({reset:true,filter});if(current!==state)return;$('.sc-items',panel).replaceChildren();renderedIDs.clear();renderMessages(true);filterLabel();}
    catch(e){failure(e,current);}finally{if(current===state){setBusy(false);schedule();}}
  }
  async function manualRefresh() {
    if(!visible()||busy||state?.sending)return;
    if(state?.needsAuth){state.authAttempts=0;state.accessIssue='checking';state.silentChecking=false;return recover();}
    if(!valid())return;
    const current=state;activity();clearTimeout(timer);current.refreshing=true;$('.sc-send',panel).disabled=true;setBusy(true);error('');
    try{
      if(!await current.authorize()||current!==state||!visible())return;
      $('.sc-items',panel).replaceChildren();renderedIDs.clear();connectionIssue=false;members();renderMessages(true);remember();
    }catch(e){if(current===state)protect(current,e);}
    finally{current.refreshing=false;if(current===state){setBusy(false);$('.sc-send',panel).disabled=!!current.needsAuth||(current.audience.kind==='users'&&!current.audience.user_ids.length);schedule();}}
  }
  function filterLabel() {
    const filter=state.filter,key=filter.mine?'mine':filter.sent?'sent':filter.discipline||'all';
    button.textContent=t('title')+(state.notificationUnread?' ('+state.notificationUnread+')':'');
    $('.sc-filter-label',panel).textContent=(filter.discipline?disciplineName(filter.discipline):t(key))+' · '+t('title')+(filter.q?' · '+t('searchResults')+' “'+filter.q+'”':'')+(state.unread?' · '+t('new')+' '+state.unread:'');
    panel.querySelectorAll('[data-sc-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scFilter===key)));
  }
  function renderMessages(forceBottom=false) {
    const rows=forceBottom?state.rows():state.changedMessages||[];
    $('.sc-older',panel).hidden=!state.hasOlder;
    if(!rows.length&&!forceBottom){filterLabel();if(retryVisibleRead)markVisible();return;}
    const box=$('.sc-messages',panel),items=$('.sc-items',panel),bottom=box.scrollHeight-box.scrollTop-box.clientHeight<80;
    if(!state.messages.size){items.innerHTML='<p class="sc-empty">'+t(state.filter.q?'noResults':'empty')+'</p>';filterLabel();return;}
    $('.sc-empty',items)?.remove();let added=false;
    for(const m of [...rows].sort((a,b)=>a.sequence-b.sequence)){
      if(renderedIDs.has(m.id))continue;
      added=true;const article=document.createElement('article');article.className='sc-message'+(m.sender.id===state.members.user_id?' sc-mine':'');article.dataset.messageId=m.id;
      const stamp=new Date(m.created_at).toLocaleString(lang()==='en'?'en-US':'ko-KR',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',timeZone:context.site.timezone||undefined});
      article.innerHTML='<span class="sc-avatar">'+esc(m.sender.display_name?.slice(0,1)||'?')+'</span><div class="sc-message-content"><div class="sc-meta"><strong>'+esc(m.sender.display_name)+'</strong><small>'+esc((m.sender.disciplines||[]).map(disciplineName).join(', '))+'</small><time datetime="'+esc(m.created_at)+'">'+esc(stamp)+'</time></div><div class="sc-bubble"><div class="sc-audience '+(m.visibility==='recipients_and_hq'?'sc-private':'')+'">'+esc(audienceLabel(m))+'</div>'+(m.reply_to?'<small class="sc-reply-reference">↳ '+t('reply')+'</small>':'')+'<p>'+esc(m.text)+'</p>'+((m.attachments||[]).map((file,index)=>'<button type="button" class="sc-download" data-sc-download="'+index+'">📎 <span>'+esc(file.filename)+'</span><small>'+esc(file.size_bytes?Math.max(1,Math.ceil(file.size_bytes/1024))+' KB':'')+' · '+t('download')+'</small></button>').join(''))+'</div><div class="sc-message-actions"><button type="button">'+t('reply')+'</button></div></div>';
      $('.sc-message-actions button',article).onclick=()=>{state.reply(m);composer();remember();$('textarea',panel).focus();};
      article.querySelectorAll('[data-sc-download]').forEach(button=>button.onclick=()=>downloadAttachment(m,m.attachments[Number(button.dataset.scDownload)],button));
      const following=Number(items.lastElementChild?.dataset.sequence)>m.sequence?[...items.children].find(el=>Number(el.dataset.sequence)>m.sequence):null;article.dataset.sequence=m.sequence;items.insertBefore(article,following||null);renderedIDs.add(m.id);observer?.observe(article);
    }
    $('.sc-older',panel).hidden=!state.hasOlder;
    if(forceBottom||bottom)box.scrollTop=box.scrollHeight;else if(added)$('.sc-new',panel).hidden=false;
    filterLabel();markVisible();
  }
  async function markVisible() {
    if(!valid()||!state?.members||!document.hasFocus())return;
    if(readBusy){retryVisibleRead=true;return;}
    const box=$('.sc-messages',panel).getBoundingClientRect(),ids=[...panel.querySelectorAll('[data-message-id]')].filter(el=>{const r=el.getBoundingClientRect();return r.bottom>Math.max(box.top,0)&&r.top<Math.min(box.bottom,innerHeight)&&r.width>0;}).map(el=>el.dataset.messageId);
    const current=state,generation=current.generation;let succeeded=false;retryVisibleRead=false;readBusy=true;
    try{await current.read(ids);succeeded=true;if(current===state&&generation===current.generation)filterLabel();}
    catch(e){if(current===state&&generation===current.generation){retryVisibleRead=true;failure(e,current);}}
    finally{if(current===state){readBusy=false;if(retryVisibleRead&&(succeeded||generation!==current.generation)&&valid())markVisible();}}
  }
  function schedule(wait=backoff) {
    clearTimeout(timer);if(!visible()||navigator.onLine===false)return;
    if(!busy&&!state?.sending&&pendingFilter?.current===state&&valid()){const next=pendingFilter;pendingFilter=null;applyFilter(next.filter);return;}
    if(state?.needsAuth){
      if(state.silentChecking&&!authNoticeTimer){const current=state;authNoticeTimer=setTimeout(()=>{authNoticeTimer=null;if(current===state&&visible()&&current.needsAuth&&current.silentChecking){current.silentChecking=false;authNotice();}},1200);}
      if(!busy&&((state.authAttempts||0)<maxAuthRetries||state.accessIssue==='checking')&&!state.identityChanged)timer=setTimeout(recover,state.authAttempts?Math.min(3000*2**state.authAttempts,30000):0);
    }
    else if(valid()){pollDue=Date.now()+wait;timer=setTimeout(poll,wait);}
  }
  async function poll() {
    if(!valid()||busy)return schedule();
    const current=state,activityAtStart=activityVersion;clearTimeout(timer);setBusy(true);
    try{if(!await current.load()||current!==state)return;renderMessages();connectionIssue=false;backoff=current.changedMessages.length||activityAtStart!==activityVersion?3000:backoff===3000?6000:10000;error('');}
    catch(e){if(current===state){backoff=Math.min(backoff*2,60000);failure(e,current);}}
    finally{if(current===state){setBusy(false);if(current.moreNew&&!pendingFilter)timer=setTimeout(poll,0);else schedule();}}
  }
  async function send(event) {
    event.preventDefault();const current=state,key=scope,form=event.currentTarget,submit=$('[type=submit]',form);
    if(submit.disabled||!valid()||current.refreshing)return;
    activity();
    error('');
    if(!current.text.trim())return error(lang()==='en'?'Write a message first.':'메시지 내용을 입력하세요.');
    if(current.audience.kind==='disciplines'){
      if(!current.audience.codes.length)return error(t('choose'));
      if(!current.members.members.some(m=>m.role==='field'&&m.disciplines.some(code=>current.audience.codes.includes(code))))return error(t('none'));
    }
    if(current.audience.kind==='hq'&&!current.replyTo&&!current.members.members.some(m=>m.role==='hq'&&m.id!==current.members.user_id))return error(t('noHQ'));
    submit.disabled=true;submit.textContent=t('sending');
    form.querySelectorAll('input,textarea,select,button').forEach(el=>el.disabled=true);$('.sc-search',panel).querySelectorAll('input,button').forEach(el=>el.disabled=true);
    try{const sending=current.send(()=>{if(current===state)renderAttachments();});refreshStatus();await sending;remember(key,current);if(current!==state)return;form.elements.text.value='';composer();await poll();backoff=3000;schedule();}
    catch(e){if(!e.stale)failure(e,current);}
    finally{refreshStatus();if(current===state){const currentForm=$('.sc-composer',panel);if(currentForm){if(!current.needsAuth){currentForm.querySelectorAll('input,textarea,select,button').forEach(el=>el.disabled=false);$('.sc-search',panel).querySelectorAll('input,button').forEach(el=>el.disabled=false);composer();}$('.sc-send',currentForm).disabled=!!current.needsAuth||(current.audience.kind==='users'&&!current.audience.user_ids.length);$('.sc-send',currentForm).textContent=t('send');}}}
  }
  async function sync() {
    const route=routeGeneration;
    let next=activeContext();
    const selectedSite=$('#api-site')?.value||new URLSearchParams(location.search).get('site');
    if((!next||next===fallbackContext&&selectedSite&&selectedSite!==next.site.code)&&root.AWSConnection){
      try{connecting||=connectSiteChat({open:role=>root.AWSConnection.open(role),role:document.body.classList.contains('field-manager')?'field':'hq',selectedSite}).finally(()=>{connecting=null;});next=await connecting;if(route!==routeGeneration)return;fallbackContext=next;}
      catch{return;}
    }
    if(!next)return;
    if(context?.site?.code!==next.site?.code)closeParticipants();context=next;if(active)pageHeading();
    if(next.role==='viewer'||!siteCommunicationAvailable(next.site)){
      remember();if(active)activate(false);clearTimeout(timer);observer?.disconnect();
      const shell=document.querySelector('[data-site-chat-shell]');
      if(shell){shell.disabled=true;shell.setAttribute('aria-disabled','true');shell.classList.remove('active');shell.removeAttribute('aria-pressed');shell.onclick=null;shell.textContent=t('title');}
      if(button!==shell)button?.remove();panel?.remove();searchOpen=false;if(nav?.classList.contains('site-chat-field-menu'))nav.remove();
      if(next.role==='viewer'||next.ready!==false)reusableFrame=null;nav=null;panel=null;button=null;scope='';state?.invalidate();state=null;return;
    }
    navigation();if(!panel)return;
    if(!connected()){if(active)panel.innerHTML='<p class="sc-empty">'+t('unavailable')+'</p>';return;}
    const key=(next.role||'hq')+':'+next.site.code;
    if(key===scope&&state){if(state.members||busy)return;if(state.needsAuth){schedule();return;}}
    else {
      remember();state?.invalidate();clearTimeout(timer);scope=key;busy=readBusy=false;
      fileChoiceIntent=null;pendingFileChoice=null;pendingFilter=null;state=new SiteChatState({api:next.api,site:next.site.code});
      renderFrame();
    }
    const current=state;active=desired();activate(active,false);
    if(!active)return;
    $('.sc-items',panel).innerHTML='<p class="sc-empty">'+t('loading')+'</p>';
    setBusy(true);
    try{
      if(!await current.authorize(next.api)||current!==state)return;
      if(!current.text)Object.assign(current,drafts.get(current.identity)||{});
      $('textarea',panel).value=current.text;connectionIssue=false;members();renderMessages(true);backoff=3000;applyPendingFileChoice();
    }catch(e){if(current===state){protect(current,e);}}
    finally{if(current===state){setBusy(false);schedule();}}
  }
  addEventListener('aloha:route-before',event=>{
    if(event.defaultPrevented)return;
    const changed=event.detail?.identityChanged===true;
    if(state?.sending&&!changed){event.preventDefault();return;}
    if(changed){drafts.clear();state?.clearFiles();if(state){state.text='';state.pending=null;state.cancelReply();}}
    else remember();
    closeParticipants();routeGeneration++;state?.invalidate();
    if(panel&&nav?.parentElement)activate(false,false);else{active=false;pageHeading(false);document.body.classList.remove('site-chat-open');}
    clearTimeout(timer);clearTimeout(authNoticeTimer);timer=authNoticeTimer=null;
    observer?.disconnect();headingObserver?.disconnect();clearDownloads();
    fileChoiceIntent=null;pendingFileChoice=null;pendingFilter=null;renderedIDs.clear();retryVisibleRead=false;
    if(panel){
      updateFrame(chatMarkup());
      for(const node of [panel,...panel.querySelectorAll('*')])for(const key of ['onclick','onchange','oninput','onsubmit','onsearch','onscroll','onpointerdown','onkeydown'])node[key]=null;
      reusableFrame=changed?null:panel;
    }else if(changed)reusableFrame=null;
    button?.remove();panel?.remove();if(nav?.classList.contains('site-chat-field-menu'))nav.remove();
    context=nav=panel=button=state=fallbackContext=null;scope='';busy=readBusy=false;connectionIssue=false;backoff=3000;pollDue=0;
  });
  addEventListener('aloha:context-changed',sync);
  document.addEventListener('change',event=>{if(event.target.id==='api-site')sync();});
  addEventListener('offline',()=>{connectionIssue=true;clearTimeout(timer);refreshStatus();if(visible())error(t('status_offline'));});
  addEventListener('online',()=>{if(!visible())return;refreshStatus();if(state?.needsAuth){if(['login','permission','identity'].includes(state.accessIssue))return;state.authAttempts=0;schedule(0);}else poll();});
  addEventListener('blur',()=>{windowBlurred=true;clearTimeout(timer);if(state&&panel?.querySelector('textarea'))protect(state,{},true);});
  addEventListener('focus',()=>{windowBlurred=false;activity();if(visible()){if(state?.needsAuth)schedule();else poll();}});
  document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(document.hidden){if(state&&panel?.querySelector('textarea'))protect(state,{},true);}else if(visible()){activity();if(state?.needsAuth)schedule();else poll();}});
  addEventListener('pagehide',()=>{closeParticipants();clearTimeout(timer);clearTimeout(authNoticeTimer);state?.invalidate();observer?.disconnect();headingObserver?.disconnect();fileChoiceIntent=null;pendingFileChoice=null;clearDownloads();});
  addEventListener('popstate',()=>activate(desired(),false));
  function syncLanguage(){
    document.querySelectorAll('[data-site-chat-tab]').forEach(tab=>{tab.textContent=t('title');tab.setAttribute('aria-label',t('title'));});
    const tasks=nav?.querySelector('[data-sc-tasks]');if(tasks)tasks.textContent=t('tasks');
    if(isField())nav?.setAttribute('aria-label',t('title'));
    panel?.setAttribute('aria-label',t('title'));if(active)pageHeading();
    if(!panel||!state)return;if(state.needsAuth){authNotice(state.identityChanged);refreshStatus();return;}if(!state.members)return;
    remember();renderFrame();members();renderMessages(true);
  }
  const stopLanguage=root.SiteChatLanguage.observe(syncLanguage);
  addEventListener('pagehide',event=>{if(!event.persisted)stopLanguage();});
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',sync);else sync();
})(typeof window==='undefined'?globalThis:window);
