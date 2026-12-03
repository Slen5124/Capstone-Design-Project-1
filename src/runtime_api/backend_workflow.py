"""Additive authenticated weekly workflow for the existing Alo FastAPI app.

Mount with app.include_router(create_router(engine, lambda: app.state.tables)).
Apply the current 20-table schema before mounting. Execution state uses task_events directly.
"""
from __future__ import annotations
import hashlib, json, math, os, secrets, shutil, tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Annotated
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, insert
from starlette.concurrency import run_in_threadpool
import schedule_extensions as extensions

from execution_state import state_query, insert_state, update_state

projects = state_query('workflow_projects')
cycles = state_query('workflow_cycles')
batches = state_query('workflow_vision_batches')
evidence = state_query('workflow_manager_evidence')
snapshots = state_query('workflow_report_snapshots')
deliveries = state_query('workflow_vision_deliveries')

def now():return datetime.now(timezone.utc).isoformat()
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def fail(message,code=422):raise HTTPException(code,message)

class Input(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True,allow_inf_nan=False)

class Task(Input):
    source_task_id:str=Field(min_length=1,max_length=128)
    task_name:str=Field(min_length=1,max_length=300)
    start:date
    finish:date
    surface_type:Literal['wall','ceiling','floor']|None=None
    @model_validator(mode='after')
    def valid_dates(self):
        if self.finish<self.start:raise ValueError('Task finish precedes start')
        return self

class Schedule(Input):
    version:str=Field(pattern=r'^v[0-9]{3,}$')
    project_start:date
    pdf_file_id:UUID|None=None
    document_date:date|None=None
    tasks:list[Task]=Field(default_factory=list,max_length=10000)
    @model_validator(mode='after')
    def unique(self):
        if self.project_start.weekday()!=0:raise ValueError('project_start must be the Monday of week 1')
        if len({x.source_task_id for x in self.tasks})!=len(self.tasks):raise ValueError('Duplicate source task ID')
        if self.tasks and self.pdf_file_id is None:raise ValueError('Original PDF file ID required')
        return self

class Observation(Input):
    date:date
    values:dict[str,Annotated[float,Field(strict=True,ge=0,le=100)]]
    labels:dict[str,str]=Field(default_factory=dict)
    boxes:dict[str,tuple[float,float,float,float]]=Field(default_factory=dict)
    photo_file_id:UUID
    overlay_file_id:UUID|None=None
    @model_validator(mode='after')
    def valid(self):
        if not self.values or any(v<0 or v>100 for v in self.values.values()):raise ValueError('Percentages must be 0..100')
        if any(not (0<=a<c<=1 and 0<=b<d<=1) for a,b,c,d in self.boxes.values()):raise ValueError('ROI boxes must be normalized x0,y0,x1,y1')
        if any(k not in self.values for k in self.boxes):raise ValueError('ROI target missing from values')
        return self

class Analysis(Input):
    task_id:UUID
    region:Literal['wall','ceiling','floor']
    observations:list[Observation]=Field(min_length=1,max_length=100)
    @model_validator(mode='after')
    def unique(self):
        if len({x.date for x in self.observations})!=len(self.observations):raise ValueError('Duplicate observation date')
        self.observations.sort(key=lambda x:x.date)
        return self

class Batch(Input):
    batch_id:UUID
    status:Literal['processing','completed','failed']
    results:list[Analysis]=Field(default_factory=list,max_length=10000)
    @model_validator(mode='after')
    def valid(self):
        if self.status!='completed' and self.results:raise ValueError('Only a completed batch can supply results')
        keys=[(x.task_id,x.region) for x in self.results]
        if len(set(keys))!=len(keys):raise ValueError('Duplicate task/region in batch')
        return self

class ManagerEvidence(Input):
    evidence_id:UUID
    task_id:UUID
    photo_file_ids:list[UUID]=Field(min_length=1,max_length=20)
    photo_progress:dict[str,Annotated[float,Field(strict=True,ge=0,le=100)]]
    captured_at:datetime
    description:str=Field(default='',max_length=4000)
    @model_validator(mode='after')
    def valid(self):
        if self.captured_at.utcoffset() is None:raise ValueError('captured_at needs timezone')
        if len(set(self.photo_file_ids))!=len(self.photo_file_ids):raise ValueError('Duplicate photo file')
        if set(self.photo_progress)!={str(fid) for fid in self.photo_file_ids}:
            raise ValueError('photo_progress must contain exactly one percentage for every photo_file_id using its canonical UUID string')
        return self

class SnapshotRequest(Input):
    expected_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    final:bool=True

class SnapshotComplete(Input):
    report_file_id:UUID

class VisionImport(Input):
    result_file_id:UUID

class ExtensionRequest(Input):
    request_id:UUID
    task_id:UUID
    proposed_finish:date
    reason:str=Field(min_length=1,max_length=4000)
    expected_start:date
    expected_finish:date
    recipient_org_id:UUID

class ExtensionDecision(Input):
    outcome:Literal['accepted','rejected']
    reason:str=Field(default='',max_length=4000)

class EmptyInput(Input):
    pass

def decode_vision_json(raw):
    def reject_constant(value):raise ValueError('Non-finite JSON number: '+value)
    def finite_float(value):
        parsed=float(value)
        if not math.isfinite(parsed):raise ValueError('Non-finite JSON number: '+value)
        return parsed
    def unique_pairs(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate JSON key: '+key)
            result[key]=value
        return result
    if len(raw)>32*1024*1024:fail('Vision JSON exceeds 32 MiB',413)
    try:
        result=json.loads(raw,parse_constant=reject_constant,parse_float=finite_float,object_pairs_hook=unique_pairs)
        if not isinstance(result,dict):raise ValueError('Vision JSON must be an object')
        return result
    except (ValueError,UnicodeError,RecursionError) as exc:fail('Invalid vision JSON: '+str(exc))

def create_router(engine,tables_provider,*,file_verifier=None,tokens=None,result_store=None,actor_bindings=None):
    router=APIRouter(prefix='/workflow',tags=['weekly workflow'])
    extension_schema={}
    extension_schema_loaded=False
    def authorize(request,role='manager'):
        secrets_map=tokens if tokens is not None else {
            'manager':os.getenv('ALO_WORKFLOW_MANAGER_TOKEN',''),
            'vision':os.getenv('ALO_WORKFLOW_VISION_TOKEN',''),
            'hq':os.getenv('ALO_WORKFLOW_HQ_TOKEN','')}
        configured=[value for value in secrets_map.values() if value]
        if len(set(configured))!=len(configured):fail('Workflow roles require distinct credentials',503)
        if role=='reader':
            supplied=request.headers.get('authorization','')
            for candidate in ('manager','hq'):
                expected=secrets_map.get(candidate,'')
                if expected and secrets.compare_digest(supplied,'Bearer '+expected):return candidate
            fail('Unauthorized',401)
        expected=secrets_map.get(role,'')
        if not expected:fail('Workflow authentication is not configured',503)
        supplied=request.headers.get('authorization','')
        if not secrets.compare_digest(supplied,'Bearer '+expected):fail('Unauthorized',401)
        return role
    def actor(role,required=True):
        bindings=actor_bindings if actor_bindings is not None else {
            'manager':os.getenv('ALO_WORKFLOW_MANAGER_USER_ID',''),
            'hq':os.getenv('ALO_WORKFLOW_HQ_USER_ID','')}
        value=bindings.get(role)
        if not value:
            if required:fail('A verified individual account must be connected before submitting or approving schedule changes',503)
            return None
        try:return UUID(str(value))
        except ValueError:fail('Invalid server-side account binding',503)
    def ts(c=None):
        nonlocal extension_schema_loaded
        supplied=dict(tables_provider())
        if c is not None and not extension_schema_loaded:
            resolved=extensions.extension_tables(c,supplied)
            if resolved:
                # Cache table definitions only; never cache requests or decisions.
                extension_schema.update({k:v for k,v in resolved.items() if not k.startswith('_')})
            extension_schema_loaded=True
        return {**extension_schema,**supplied}
    def lookup(c,table,where,label):
        row=c.execute(select(table).where(where)).mappings().first()
        if row is None:fail(label+' not found',404)
        return dict(row)
    def site(c,code):
        t=ts()['sites'];return lookup(c,t,t.c.code==code,'Site')
    def lock_site(c,code):
        t=ts()['sites'];row=c.execute(select(t).where(t.c.code==code).with_for_update()).mappings().first()
        if row is None:fail('Site not found',404)
        return dict(row)
    def project(c,code):return lookup(c,projects,projects.c.site_code==code,'Workflow project')
    def scope(c,code,week,known_through_week=None):
        if week<1 or week>1000:fail('Invalid week')
        s=site(c,code);p=project(c,code)
        start=date.fromisoformat(p['project_start'])+timedelta(days=7*(week-1));end=start+timedelta(days=4)
        tables=ts(c);t=tables['schedule_tasks']
        all_tasks=[dict(row) for row in c.execute(select(t).where(t.c.schedule_id==UUID(p['schedule_id'])).order_by(t.c.display_order,t.c.id)).mappings()]
        resolved=extensions.effective_tasks(c,tables,s,p,week,all_tasks,known_through_week=known_through_week)
        tasks=[row for row in resolved if row['start']<=end and row['finish']>=start]
        return s,p,start,end,tasks,f'{code}:{p["schedule_id"]}:{week}'
    def verify_file(c,code,file_id,kind):
        t=ts()['files'];row=lookup(c,t,t.c.id==UUID(str(file_id)),'File')
        if row['status']!='ready' or row['kind']!=kind:fail(f'A ready {kind} file is required')
        if not row['relative_path'].startswith(f'sites/{code}/'):fail('File belongs to another site')
        try:
            if file_verifier:file_verifier(row)
            else:
                from storage import file_path,inspect_file
                size,sha=inspect_file(file_path(row['relative_path']),kind)
                if size!=row['size_bytes'] or sha!=row['sha256']:fail('File contents differ from registration')
        except (ValueError,OSError):fail('Registered file cannot be verified')
        return row
    def task_allowed(tasks,task_id):
        found=next((x for x in tasks if str(x['id'])==str(task_id)),None)
        if found is None:fail('Task is outside this site, schedule, or reporting week')
        return found
    def date_allowed(day,start,end):
        if not start<=day<=end:fail('Evidence date is outside reporting period')
    def ensure_cycle(c,key,code,p,week):
        row=c.execute(select(cycles).where(cycles.c.key==key)).mappings().first()
        if row:return dict(row)
        row=dict(key=key,site_code=code,schedule_id=p['schedule_id'],week=week,batch_id=None,status='awaiting_vision',updated_at=now())
        insert_state(c, 'workflow_cycles', row);return row

    @router.get('/projects')
    def list_projects(request:Request):
        authorize(request,'reader')
        with engine.connect() as c:return [dict(r) for r in c.execute(select(projects)).mappings()]

    @router.post('/sites/{site_code}/schedule',status_code=201)
    def register_schedule(site_code:str,payload:Schedule,request:Request):
        authorize(request)
        with engine.begin() as c:
            s=lock_site(c,site_code);t=ts();schedule=t['schedules']
            existing=c.execute(select(schedule).where(schedule.c.site_id==s['id'],schedule.c.version==payload.version)).mappings().first()
            if existing:
                if payload.tasks:fail('Schedule version already exists; use a new version',409)
                schedule_id=existing['id']
            else:
                if not payload.tasks:fail('A new schedule needs tasks')
                source=verify_file(c,site_code,payload.pdf_file_id,'schedule_pdf')
                schedule_id=uuid4();source_id=uuid4()
                c.execute(insert(schedule).values(id=schedule_id,site_id=s['id'],version=payload.version,document_date=payload.document_date,description='PDF task extraction registered through weekly workflow'))
                c.execute(insert(t['schedule_sources']).values(id=source_id,schedule_id=schedule_id,file_id=source['id'],display_order=1,description='Original PDF'))
                rows=[dict(id=uuid4(),schedule_id=schedule_id,schedule_source_id=source_id,source_task_id=x.source_task_id,display_order=i,week=str(max(1,(x.start-payload.project_start).days//7+1)),task_name=x.task_name,start=x.start,finish=x.finish,predecessor_id=None,successor_id=None,surface_type=x.surface_type) for i,x in enumerate(payload.tasks,1)]
                c.execute(insert(t['schedule_tasks']),rows)
            config=dict(site_code=site_code,schedule_id=str(schedule_id),schedule_version=payload.version,project_start=payload.project_start.isoformat(),timezone=s['timezone'])
            present=c.execute(select(projects).where(projects.c.site_code==site_code)).mappings().first()
            if present and present['schedule_id']==str(schedule_id) and present['project_start']!=config['project_start']:fail('Registered week origin is immutable for this schedule',409)
            if present:update_state(c, 'workflow_projects', site_code, config)
            else:insert_state(c, 'workflow_projects', config)
            return config

    def vision_contract(c,code,week):
        s,p,start,end,tasks,key=scope(c,code,week)
        table=ts()['schedule_tasks']
        def row(task):
            return {'task_id':str(task['id']),'source_task_id':task['source_task_id'],
                    'task_name':task['task_name'],'planned_start':task['start'].isoformat(),
                    'planned_finish':task['finish'].isoformat()}
        original=[dict(r) for r in c.execute(select(table).where(table.c.schedule_id==UUID(p['schedule_id'])).order_by(table.c.display_order,table.c.id)).mappings()]
        all_tasks=extensions.effective_tasks(c,ts(),s,p,week,original)
        return {'site_code':code,'schedule_version':p['schedule_version'],'week':week,
                'period_start':start.isoformat(),'period_end':end.isoformat(),
                'tasks':[row(t) for t in tasks],'schedule_tasks':[row(t) for t in all_tasks]}

    @router.get('/sites/{site_code}/weeks/{week}/vision-contract')
    def get_vision_contract(site_code:str,week:int,request:Request):
        authorize(request,'vision')
        with engine.connect() as c:return vision_contract(c,site_code,week)

    def read_result(c,code,file_id):
        row=verify_file(c,code,file_id,'result_json')
        try:
            if result_store:raw=result_store.read(row)
            else:
                from storage import file_path
                raw=file_path(row['relative_path']).read_bytes()
        except OSError:fail('Registered result JSON is unavailable; retry after restoring the file')
        if len(raw)!=row['size_bytes'] or hashlib.sha256(raw).hexdigest()!=row['sha256']:
            fail('Stored result JSON differs from registration')
        return row,decode_vision_json(raw)

    def save_result(c,code,p,week,delivery,raw):
        sha=hashlib.sha256(raw).hexdigest()
        relative=(f'sites/{code}/workflow/vision-inbox/{p["schedule_version"]}/week-{week:03d}/'
                  f'revision-{delivery["revision"]:06d}-{delivery["batch_id"]}-{sha}.json')
        if result_store:return result_store.save(c,ts()['files'],relative,raw)
        from storage import ROOT,file_path,register_file
        if shutil.disk_usage(ROOT).free-len(raw)<5*1024**3:
            fail('Insufficient storage for the vision JSON',413)
        target=file_path(relative);target.parent.mkdir(parents=True,exist_ok=True)
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as stream:
                temporary=Path(stream.name);stream.write(raw)
            try:os.link(temporary,target)
            except FileExistsError:
                if target.read_bytes()!=raw:fail('Immutable result path contains different bytes',409)
            return register_file(c,ts()['files'],relative,'result_json',len(raw),sha)
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)

    def accept_delivery(c,code,week,payload,*,raw=None,source_file=None):
        from vision_contract import validate_delivery
        lock_site(c,code);s,p,start,end,tasks,key=scope(c,code,week)
        try:
            normalized=validate_delivery(payload,vision_contract(c,code,week))
            delivery=normalized['delivery'];bid=str(UUID(delivery['batch_id']));revision=delivery['revision']
            batch=Batch(batch_id=bid,status='completed',results=normalized['results'])
        except ValueError as exc:fail(str(exc))
        payload_sha=digest(payload)
        existing=c.execute(select(deliveries).where(deliveries.c.batch_id==bid)).mappings().first()
        latest=c.execute(select(deliveries).where(deliveries.c.cycle_key==key).order_by(deliveries.c.revision.desc()).limit(1)).mappings().first()
        if existing:
            if existing['cycle_key']!=key or existing['payload_digest']!=payload_sha:
                fail('Delivery batch ID is immutable; use a new batch ID and higher revision',409)
            data,_=report_input(c,code,week)
            return {'batch_id':bid,'revision':existing['revision'],'status':'completed',
                    'result_file_id':existing['result_file_id'],'idempotent':True,
                    'superseded':latest['batch_id']!=bid,'skipped':existing['skipped'],
                    'missing_task_ids':data['missing_task_ids'],'ready_for_final':data['ready_for_final']}
        if latest and revision<=latest['revision']:
            fail('Delivery revision must be greater than the last accepted revision',409)
        if c.execute(select(batches.c.id).where(batches.c.id==bid)).first():
            fail('Batch ID already exists; use a new delivery batch ID',409)
        for analysis in batch.results:
            task_allowed(tasks,analysis.task_id)
            for obs in analysis.observations:
                date_allowed(obs.date,start,end);verify_file(c,code,obs.photo_file_id,'photo')
                if obs.overlay_file_id:verify_file(c,code,obs.overlay_file_id,'photo')
        if source_file is None:
            source_file=save_result(c,code,p,week,delivery,raw)
            # Re-read the stored bytes: only a verified registered AWS file is accepted.
            source_file,stored=read_result(c,code,source_file['id'])
            if digest(stored)!=payload_sha:fail('Saved result changed during verification')
        ensure_cycle(c,key,code,p,week)
        result=batch.model_dump(mode='json')['results'];stamp=now()
        insert_state(c, 'workflow_vision_batches', dict(id=bid,cycle_key=key,status='completed',results=result,
                                        digest=digest(result),created_at=stamp,updated_at=stamp))
        insert_state(c, 'workflow_vision_deliveries', dict(batch_id=bid,cycle_key=key,revision=revision,
                                           result_file_id=str(source_file['id']),payload_digest=payload_sha,
                                           skipped=normalized['skipped'],created_at=stamp))
        update_state(c, 'workflow_cycles', key, dict(batch_id=bid,status='completed',updated_at=stamp))
        data,_=report_input(c,code,week)
        return {'batch_id':bid,'revision':revision,'status':'completed','idempotent':False,
                'superseded':False,'result_file_id':str(source_file['id']),
                'analyzed_task_count':len({x.task_id for x in batch.results}),
                'missing_task_ids':data['missing_task_ids'],'ready_for_final':data['ready_for_final'],
                'skipped':normalized['skipped']}

    def store_delivery(code,week,raw):
        payload=decode_vision_json(raw)
        with engine.begin() as c:return accept_delivery(c,code,week,payload,raw=raw)

    @router.post('/sites/{site_code}/weeks/{week}/vision-results')
    async def upload_vision_result(site_code:str,week:int,request:Request):
        authorize(request,'vision')
        if request.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json':
            fail('Content-Type must be application/json',415)
        chunks=[];size=0
        async for chunk in request.stream():
            size+=len(chunk)
            if size>32*1024*1024:fail('Vision JSON exceeds 32 MiB',413)
            chunks.append(chunk)
        return await run_in_threadpool(store_delivery,site_code,week,b''.join(chunks))

    @router.post('/sites/{site_code}/weeks/{week}/vision-imports')
    def import_vision_result(site_code:str,week:int,payload:VisionImport,request:Request):
        authorize(request,'vision')
        with engine.begin() as c:
            lock_site(c,site_code)
            source_file,raw_payload=read_result(c,site_code,payload.result_file_id)
            return accept_delivery(c,site_code,week,raw_payload,source_file=source_file)

    @router.post('/sites/{site_code}/weeks/{week}/vision-batches')
    def vision_batch(site_code:str,week:int,payload:Batch,request:Request):
        authorize(request,'vision')
        with engine.begin() as c:
            lock_site(c,site_code);s,p,start,end,tasks,key=scope(c,site_code,week)
            cycle=ensure_cycle(c,key,site_code,p,week);bid=str(payload.batch_id)
            existing=c.execute(select(batches).where(batches.c.id==bid)).mappings().first()
            if existing and existing['cycle_key']!=key:fail('Batch belongs to another week',409)
            result=payload.model_dump(mode='json')['results'];sha=digest(result)
            if existing and existing['status']=='completed':
                if payload.status=='completed' and existing['digest']==sha:return {'batch_id':bid,'status':'completed','idempotent':True}
                fail('Completed batch is immutable; use a new batch',409)
            if c.execute(select(deliveries.c.batch_id).where(deliveries.c.cycle_key==key)).first():
                fail('This week uses versioned vision deliveries; submit a new delivery with a higher revision',409)
            if payload.status=='processing':
                if existing and cycle['batch_id']!=bid:fail('Old batch cannot replace a newer batch',409)
                if not existing:insert_state(c, 'workflow_vision_batches', dict(id=bid,cycle_key=key,status='processing',results=[],digest=None,created_at=now(),updated_at=now()))
                else:update_state(c, 'workflow_vision_batches', bid, dict(status='processing',updated_at=now()))
                update_state(c, 'workflow_cycles', key, dict(batch_id=bid,status='processing',updated_at=now()))
                return {'batch_id':bid,'status':'processing'}
            if not existing or cycle['batch_id']!=bid:fail('Begin this batch before completing it; superseded batches cannot complete',409)
            for analysis in payload.results:
                task_allowed(tasks,analysis.task_id)
                for obs in analysis.observations:
                    date_allowed(obs.date,start,end);verify_file(c,site_code,obs.photo_file_id,'photo')
                    if obs.overlay_file_id:verify_file(c,site_code,obs.overlay_file_id,'photo')
            update_state(c, 'workflow_vision_batches', bid, dict(status=payload.status,results=result,digest=sha,updated_at=now()))
            update_state(c, 'workflow_cycles', key, dict(status=payload.status,updated_at=now()))
            return {'batch_id':bid,'status':payload.status,'analyzed_task_count':len({x.task_id for x in payload.results})}

    @router.post('/sites/{site_code}/weeks/{week}/manager-evidence',status_code=201)
    def manager_evidence(site_code:str,week:int,payload:ManagerEvidence,request:Request):
        authorize(request)
        with engine.begin() as c:
            lock_site(c,site_code);s,p,start,end,tasks,key=scope(c,site_code,week)
            task_allowed(tasks,payload.task_id)
            captured_day=payload.captured_at.astimezone(ZoneInfo(p['timezone'])).date()
            # Manager follow-up can be photographed after a Fri/Sat vision batch.
            # Preserve the real date; never present a weekend image as Friday.
            date_allowed(captured_day,start,end+timedelta(days=2))
            for fid in payload.photo_file_ids:verify_file(c,site_code,fid,'photo')
            raw=payload.model_dump(mode='json');raw['supplemental']=captured_day>end;eid=str(payload.evidence_id)
            existing=c.execute(select(evidence).where(evidence.c.id==eid)).mappings().first()
            if existing:
                if existing['cycle_key']==key and existing['payload']==raw:return {'evidence_id':eid,'source':'manager','idempotent':True}
                fail('Evidence ID is already used',409)
            ensure_cycle(c,key,site_code,p,week)
            insert_state(c, 'workflow_manager_evidence', dict(id=eid,cycle_key=key,task_id=str(payload.task_id),payload=raw,created_at=now()))
            return {'evidence_id':eid,'source':'manager'}

    def report_input(c,code,week):
        s,p,start,end,tasks,key=scope(c,code,week)
        cycle=c.execute(select(cycles).where(cycles.c.key==key)).mappings().first()
        state=cycle['status'] if cycle else 'awaiting_vision'
        batch=c.execute(select(batches).where(batches.c.id==cycle['batch_id'])).mappings().first() if cycle and cycle['batch_id'] else None
        analysis_rows=batch['results'] if batch and state=='completed' else []
        manager=[dict(r) for r in c.execute(select(evidence).where(evidence.c.cycle_key==key).order_by(evidence.c.created_at,evidence.c.id)).mappings()]
        output=[];missing=[]
        for task in tasks:
            tid=str(task['id']);analyses=[r for r in analysis_rows if r['task_id']==tid]
            submissions=[r['payload'] for r in manager if r['task_id']==tid]
            photos=[];verified=[];issues=[]
            for analysis in analyses:
                valid=[]
                for obs in analysis['observations']:
                    try:
                        verify_file(c,code,obs['photo_file_id'],'photo')
                        if obs.get('overlay_file_id'):verify_file(c,code,obs['overlay_file_id'],'photo')
                    except (HTTPException,ValueError,OSError):issues.append('vision_file_unavailable');continue
                    valid.append(obs);photos.append({'file_id':obs['photo_file_id'],'date':obs['date'],'description':'','source':'vision','url':'/files/'+obs['photo_file_id']+'/download'})
                if valid:verified.append({**analysis,'observations':valid})
            manager_photos=[]
            for item in submissions:
                for fid in item['photo_file_ids']:
                    try:verify_file(c,code,fid,'photo')
                    except (HTTPException,ValueError,OSError):issues.append('manager_file_unavailable');continue
                    progress=item.get('photo_progress')
                    value=progress.get(fid) if isinstance(progress,dict) else None
                    eligible=isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<=100 and math.isfinite(value)
                    manager_photos.append({'file_id':fid,'date':datetime.fromisoformat(item['captured_at']).astimezone(ZoneInfo(p['timezone'])).date().isoformat(),'description':item.get('description',''),'source':'manager','progress_percent':float(value) if eligible else None,'report_eligible':eligible,'supplemental':item.get('supplemental',False),'url':'/files/'+fid+'/download'})
            # Latest correction of a photo/date wins. Older incomplete photos
            # remain visible to the manager, but never supply report readiness.
            manager_photos=list({(x['file_id'],x['date']):x for x in manager_photos}.values())
            if any(not x['report_eligible'] for x in manager_photos):issues.append('manager_progress_missing')
            manager_ready=any(x['report_eligible'] for x in manager_photos)
            source='vision' if verified else ('manager' if manager_ready else 'missing')
            if source!='vision':photos=manager_photos
            elif source=='vision':photos+=manager_photos
            photos=list({(x['file_id'],x['date'],x['source']):x for x in photos}.values())
            status=('vision_ready' if source=='vision' else 'manager_ready' if source=='manager' else 'missing') if state=='completed' else ('vision_failed' if state=='failed' else 'awaiting_vision')
            if source=='missing':missing.append(tid)
            output.append({'task_id':tid,'source_task_id':task['source_task_id'],'task_name':task['task_name'],'planned_start':task['start'].isoformat(),'planned_finish':task['finish'].isoformat(),'source':source,'status':status,'photos':photos,'analyses':verified,'description':'\n'.join(dict.fromkeys(x['description'] for x in manager_photos if x['report_eligible'] and x['description'])),'issues':issues})
        following_start=start+timedelta(days=7);following_end=following_start+timedelta(days=4)
        next_tasks=scope(c,code,week+1,known_through_week=week)[4] if week<1000 else []
        following=[{'task_id':str(r['id']),'source_task_id':r['source_task_id'],'task_name':r['task_name'],'planned_start':r['start'].isoformat(),'planned_finish':r['finish'].isoformat()} for r in next_tasks]
        result={'site_code':code,'site_name':s['name'],'timezone':p['timezone'],'schedule_version':p['schedule_version'],'week':week,'period_start':start.isoformat(),'period_end':end.isoformat(),'vision_batch_status':state,'vision_batch_id':cycle['batch_id'] if cycle else None,'ready_for_final':state=='completed' and not missing,'missing_task_ids':missing if state=='completed' else [],'tasks':output,'next_week_tasks':following}
        result['extension_requests']=extensions.list_extensions(c,ts(),s,p,week)
        from report_assets import enrich_report
        enrich_report(c,ts(),s,p,result,verify_file)
        result['material_digest']=digest(result)
        current=c.execute(select(snapshots).where(snapshots.c.cycle_key==key).order_by(snapshots.c.created_at.desc())).mappings().first()
        result['latest_report']=None if current is None else {'snapshot_id':current['id'],'status':current['status'],'file_id':current['report_file_id'],'stale':current['material_digest']!=result['material_digest']}
        return result,key

    @router.get('/sites/{site_code}/weeks/{week}/checklist')
    def checklist(site_code:str,week:int,request:Request):
        authorize(request,'reader')
        with engine.connect() as c:return report_input(c,site_code,week)[0]

    @router.get('/sites/{site_code}/weeks/{week}/report-input')
    def inputs(site_code:str,week:int,request:Request):return checklist(site_code,week,request)

    @router.get('/sites/{site_code}/weeks/{week}/extensions')
    def get_extensions(site_code:str,week:int,request:Request):
        role=authorize(request,'reader')
        with engine.connect() as c:
            s,p,_,_,_,_=scope(c,site_code,week)
            who=actor(role,required=False)
            access=extensions.actor_access(c,ts(),s,who) if who else {
                'role':None,'can_request':False,'can_review':False,'recipient_organizations':[],
                'reason':'실제 신청자와 본사 승인 계정이 아직 연결되지 않았습니다.'}
            return {'requests':extensions.list_extensions(c,ts(),s,p,week),'access':access}

    @router.post('/sites/{site_code}/weeks/{week}/extensions',status_code=201)
    def request_extension(site_code:str,week:int,payload:ExtensionRequest,request:Request):
        authorize(request,'manager');who=actor('manager')
        with engine.begin() as c:
            s=lock_site(c,site_code);p=project(c,site_code)
            scope(c,site_code,week)
            return extensions.create_extension(c,ts(),s,p,week,who,payload.model_dump(mode='json'))

    @router.post('/sites/{site_code}/weeks/{week}/extensions/{request_id}/decision')
    def decide_extension(site_code:str,week:int,request_id:UUID,payload:ExtensionDecision,request:Request):
        authorize(request,'hq');who=actor('hq')
        with engine.begin() as c:
            s=lock_site(c,site_code);p=project(c,site_code)
            scope(c,site_code,week)
            return extensions.decide_extension(c,ts(),s,p,week,request_id,who,payload.model_dump(mode='json'))

    @router.post('/sites/{site_code}/weeks/{week}/extensions/{request_id}/apply')
    def apply_extension(site_code:str,week:int,request_id:UUID,payload:EmptyInput,request:Request):
        authorize(request,'hq');who=actor('hq')
        with engine.begin() as c:
            s=lock_site(c,site_code);p=project(c,site_code)
            scope(c,site_code,week)
            return extensions.apply_extension(c,ts(),s,p,week,request_id,who)

    @router.post('/sites/{site_code}/weeks/{week}/snapshots',status_code=201)
    def snapshot(site_code:str,week:int,payload:SnapshotRequest,request:Request):
        authorize(request)
        with engine.begin() as c:
            lock_site(c,site_code);data,key=report_input(c,site_code,week)
            if data['material_digest']!=payload.expected_digest:fail('Materials changed; refresh first',409)
            if payload.final and not data['ready_for_final']:fail('Final report needs completed vision batch and all task evidence',409)
            sid=str(uuid4());status='pending' if payload.final else 'draft'
            previous=c.execute(select(snapshots).where(snapshots.c.cycle_key==key,snapshots.c.material_digest==data['material_digest'],snapshots.c.status.in_(['pending','completed'] if payload.final else ['draft','draft_completed'])).order_by(snapshots.c.created_at.desc())).mappings().first()
            if previous:return {'snapshot_id':previous['id'],'status':previous['status'],'input':previous['payload'],'idempotent':True}
            insert_state(c, 'workflow_report_snapshots', dict(id=sid,cycle_key=key,material_digest=data['material_digest'],status=status,payload=data,report_file_id=None,created_at=now()))
            return {'snapshot_id':sid,'status':status,'input':data}

    @router.post('/snapshots/{snapshot_id}/complete')
    def complete(snapshot_id:UUID,payload:SnapshotComplete,request:Request):
        authorize(request)
        with engine.begin() as c:
            snap=lookup(c,snapshots,snapshots.c.id==str(snapshot_id),'Snapshot')
            code=snap['payload']['site_code'];lock_site(c,code)
            data,key=report_input(c,code,snap['payload']['week'])
            if data['material_digest']!=snap['material_digest']:fail('Snapshot is stale; regenerate report',409)
            if snap['status'] not in {'pending','draft'}:
                if snap['report_file_id']==str(payload.report_file_id):return {'snapshot_id':str(snapshot_id),'status':snap['status']}
                fail('Snapshot already completed',409)
            verify_file(c,code,payload.report_file_id,'weekly_report')
            status='completed' if snap['status']=='pending' else 'draft_completed'
            update_state(c, 'workflow_report_snapshots', str(snapshot_id), dict(status=status,report_file_id=str(payload.report_file_id)))
            return {'snapshot_id':str(snapshot_id),'status':status,'report_file_id':str(payload.report_file_id)}
    return router
