"""Durable PDF intake queue. Unverified extraction never becomes official tasks."""
import contextlib,hashlib,json,os,tempfile,threading
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID,uuid5,NAMESPACE_URL
from sqlalchemy import select
from schedule_ingestion import prepare_pdf,source_rows,normalized,ExtractionDraft,validate_extraction

_lock=threading.RLock()
def write_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False) as f:
        json.dump(data,f,ensure_ascii=False,default=str);staging=Path(f.name)
    os.chmod(staging,0o640);os.replace(staging,path)

@contextlib.contextmanager
def locked(directory,blocking=True):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    with _lock,(directory/'worker.lock').open('a') as f:
        try:import fcntl
        except ImportError:fcntl=None  # Windows unit tests use the process lock; runtime is Linux.
        if fcntl:
            try:fcntl.flock(f,fcntl.LOCK_EX|(0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError:yield False;return
        try:yield True
        finally:
            if fcntl:fcntl.flock(f,fcntl.LOCK_UN)

def directory(root,code,job_id):
    job_id=str(UUID(str(job_id)))
    path=Path(root)/'sites'/code/'schedule-inbox'/job_id
    if not path.resolve().is_relative_to(Path(root).resolve()) or path.is_symlink():raise ValueError('Invalid queue path')
    return path

def read_job(path):return json.loads((Path(path)/'job.json').read_text(encoding='utf-8'))
def public(job):
    return {k:job.get(k) for k in ['id','site_code','version','status','filename','size_bytes','sha256','source_file_id','row_count','task_count','issues','schedule_id','created_at','updated_at','history']}
def save_job(path,job,*,event=None,actor_name=None,**values):
    now=datetime.now(timezone.utc).isoformat();previous=job.get('status');job.update(values,updated_at=now)
    history=job.setdefault('history',[])
    if event or previous!=job.get('status') or not history:
        history.append({'sequence':len(history)+1,'at':now,'action':event or job.get('status'),
            'status':job.get('status'),'actor_name':actor_name or '처리 서비스','issues':list(job.get('issues') or [])})
    write_json(Path(path)/'job.json',job);return job

def extracted_input(packet,source_file_id,project_name):
    rows=source_rows(packet['pages']);tasks=[];excluded=[]
    for row in rows:
        reason='week_summary' if row['is_week'] else 'project_summary' if normalized(row['name'])==normalized(project_name) else None
        if reason:excluded.append({'source_task_id':row['id'],'page':row['page'],'reason':reason});continue
        tasks.append({'source_task_id':row['id'],'display_order':len(tasks)+1,'week':row['week'],
            'task_name':row['name'] or row['quote'],'surface_type':None,'start':row['start'],'finish':row['finish'],
            'page':row['page'],'source_quote':row['quote'],'predecessor_source_id':None,'successor_source_id':None,
            'predecessor_status':'unknown','successor_status':'unknown'})
    return {'source_file_id':source_file_id,'document_date':None,'description':'PDF intake; source-preserving extraction',
        'draft':{'pdf_sha256':packet['pdf_sha256'],'page_count':packet['page_count'],'visual_checked':False,
                 'agent_model':None,'prompt_version':packet['prompt_version'],'tasks':tasks,'excluded_rows':excluded,'links':[]}},len(rows)

def run_one(s,tables,path):
    """Reuse the existing prepare/validate/import contract; never insert tasks directly."""
    import schedule_api as legacy
    with locked(path,blocking=False) as acquired:
        if not acquired:return
        job=read_job(path)
        if job['status'] not in {'queued','processing'}:return
        if job.get('attempts',0)>=3:
            save_job(path,job,status='failed',issues=['retry_limit']);return
        save_job(path,job,status='processing',attempts=job.get('attempts',0)+1)
        try:
            with s.engine.connect() as c:
                ctx=s.scope(c,job['site_code'],job['actor'],roles={'hq'})
                file=c.execute(select(tables['files']).where(tables['files'].c.id==UUID(job['source_file_id']))).mappings().one()
                versions=list(c.execute(select(tables['schedules']).where(tables['schedules'].c.site_id==ctx['site']['id'])).mappings())
                sources=tables['schedule_sources']
                existing=list(c.execute(select(sources).where(sources.c.schedule_id.in_([r['id'] for r in versions]))).mappings()) if versions else []
                same=next((r for r in existing if str(r['file_id'])==job['source_file_id']),None)
                if same:
                    save_job(path,job,status='completed',schedule_id=str(same['schedule_id']),issues=['existing_source']);return
                if versions:
                    save_job(path,job,status='conflict',issues=['existing_schedule_requires_reconciliation']);return
            original=s.root/file['relative_path']
            if hashlib.sha256(original.read_bytes()).hexdigest()!=job['sha256']:raise ValueError('source_checksum_mismatch')
            reviewed=Path(path)/'reviewed.json'
            shim=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(tables=tables,schedule_empty_only=True)))
            if reviewed.is_file():
                body=legacy.ExtractionInput.model_validate_json(reviewed.read_text(encoding='utf-8'))
                if str(body.source_file_id)!=job['source_file_id'] or body.draft.pdf_sha256!=job['sha256']:raise ValueError('review_source_mismatch')
                report=legacy.validate_payload(body,file,ctx['site']['name']);write_json(Path(path)/'validation.json',report)
                if report['status']!='passed':
                    save_job(path,job,status='needs_review',issues=sorted({x['code'] for x in report['issues']}));return
                result=legacy.import_verified(shim,job['site_code'],job['version'],body)
                save_job(path,job,status='completed',schedule_id=str(result['schedule_id']),task_count=result['task_count'],issues=[]);return
            output=Path(path)/'pages';packet_path=Path(path)/'packet.json'
            if packet_path.exists():packet=json.loads(packet_path.read_text(encoding='utf-8'))
            else:
                # A stopped render can leave only partial images; remove only this job's generated pages.
                if output.exists():
                    import shutil
                    assert output.resolve().is_relative_to(Path(path).resolve());shutil.rmtree(output)
                packet=prepare_pdf(original,output);write_json(packet_path,packet)
            body,count=extracted_input(packet,job['source_file_id'],ctx['site']['name']);write_json(Path(path)/'draft.json',body)
            if body['draft']['tasks']:
                report=validate_extraction(ExtractionDraft.model_validate(body['draft']),packet['pages'],job['sha256'],project_name=ctx['site']['name'])
            else:report={'status':'needs_review','issues':[{'code':'source_layout_unverified'}]}
            write_json(Path(path)/'validation.json',report)
            save_job(path,job,status='needs_review',row_count=count,task_count=len(body['draft']['tasks']),issues=sorted({x['code'] for x in report['issues']}))
        except Exception as error:
            # Exception strings may include SQL parameters; persist only the class name.
            save_job(path,job,status='conflict' if getattr(error,'status_code',None)==409 else 'failed',issues=[type(error).__name__])
