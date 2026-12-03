"""Site-scoped PDF queue, extraction status and reviewed imports."""
import hashlib,json,os,re,tempfile
from pathlib import Path
from uuid import UUID,uuid5,NAMESPACE_URL
from fastapi import APIRouter,Depends,Request,Query,Header
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer
from sqlalchemy import MetaData,Table,insert,select
from project_service import fail
from schedule_jobs import directory,read_job,public,save_job,locked,write_json

MAX_BYTES=20*1024*1024
def create_router(s):
    router=APIRouter(prefix='/api/v1/sites/{site_code}/schedule-imports',tags=['공정표 접수·하네스'])
    extra={}
    def tables():
        result=dict(s.tables() if callable(s.tables) else s.tables)
        if 'schedule_sources' not in result:
            if not extra:extra['schedule_sources']=Table('schedule_sources',MetaData(),autoload_with=s.engine,resolve_fks=False)
            result.update(extra)
        return result
    def identity(request:Request,credentials=Depends(HTTPBearer(auto_error=False,scheme_name='ProjectBearer'))):return s.authenticate(request)
    def scope(code,actor):
        with s.engine.connect() as c:return s.scope(c,code,actor,roles={'hq'})
    def actor_name(actor):
        u=s.table('users')
        with s.engine.connect() as c:
            row=c.execute(select(u).where(u.c.id==UUID(actor['user_id']))).mappings().first()
        return row.get('display_name') or '본사 담당자' if row else '본사 담당자'
    def job(code,id,actor):
        scope(code,actor);path=directory(s.root,code,id)
        if not (path/'job.json').is_file():fail(404,'공정표 접수 내역이 없습니다.')
        return path,read_job(path)

    @router.post('',status_code=202,summary='공정표 PDF 저장·하네스 대기열 등록')
    async def upload(site_code:str,request:Request,filename:str=Query(max_length=160),
                     x_content_sha256:str=Header(alias='X-Content-SHA256'),actor=Depends(identity)):
        ctx=scope(site_code,actor)
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',site_code):fail(422,'공정표 현장 코드를 확인하세요.')
        if Path(filename).suffix.lower()!='.pdf' or not re.fullmatch(r'[0-9a-f]{64}',x_content_sha256):fail(422,'PDF 파일과 SHA256을 확인하세요.')
        base=s.root/'sites'/site_code/'schedules/v001/originals';base.mkdir(parents=True,exist_ok=True)
        size=0;digest=hashlib.sha256();staging=None
        try:
            with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
                staging=Path(f.name)
                async for part in request.stream():
                    size+=len(part)
                    if size>MAX_BYTES:fail(413,'공정표 PDF는 20MiB 이하로 올려 주세요.')
                    digest.update(part);f.write(part)
            with staging.open('rb') as stream:header=stream.read(5)
            if size==0 or header!=b'%PDF-' or digest.hexdigest()!=x_content_sha256:fail(422,'PDF 형식 또는 해시가 일치하지 않습니다.')
            target=base/(digest.hexdigest()+'.pdf');relative=target.relative_to(s.root).as_posix()
            try:os.link(staging,target)
            except FileExistsError:
                if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest.hexdigest():fail(409,'보관된 원본과 충돌합니다.')
            os.chmod(target,0o640)
            file_id=uuid5(NAMESPACE_URL,relative);job_id=uuid5(NAMESPACE_URL,site_code+':v001:'+digest.hexdigest());path=directory(s.root,site_code,job_id)
            t=tables()['files']
            with s.engine.begin() as c:
                old=c.execute(select(t).where(t.c.id==file_id)).mappings().first()
                if not old:c.execute(insert(t).values(id=file_id,site_id=ctx['site']['id'],relative_path=relative,kind='schedule_pdf',size_bytes=size,sha256=digest.hexdigest(),status='ready',visibility='site',uploaded_by=UUID(actor['user_id']),created_at=s.clock()))
                elif old['sha256']!=digest.hexdigest() or old['site_id']!=ctx['site']['id']:fail(409,'기존 원본 등록과 충돌합니다.')
            with locked(path):
                if (path/'job.json').exists():
                    return public(save_job(path,read_job(path),event='upload_reused',actor_name=actor_name(actor)))
                value={'id':str(job_id),'site_code':site_code,'version':'v001','status':'queued','filename':Path(filename).name,'sha256':digest.hexdigest(),
                    'source_file_id':str(file_id),'size_bytes':size,'created_at':s.clock().isoformat(),'actor':{k:actor[k] for k in ['user_id','organization_id']},'issues':[]}
                return public(save_job(path,value,event='uploaded',actor_name=actor_name(actor)))
        finally:
            if staging:staging.unlink(missing_ok=True)

    @router.get('')
    def listing(site_code:str,actor=Depends(identity)):
        scope(site_code,actor);base=s.root/'sites'/site_code/'schedule-inbox'
        paths=sorted(base.glob('*/job.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:50]
        return {'items':[public(read_job(p.parent)) for p in paths if not p.is_symlink()]}
    @router.get('/{job_id}')
    def status(site_code:str,job_id:UUID,actor=Depends(identity)):
        _,value=job(site_code,job_id,actor);return public(value)
    @router.get('/{job_id}/artifacts/{name}')
    def artifact(site_code:str,job_id:UUID,name:str,actor=Depends(identity)):
        path,value=job(site_code,job_id,actor)
        if name=='original.pdf':
            with s.engine.connect() as c:r=c.execute(select(tables()['files']).where(tables()['files'].c.id==UUID(value['source_file_id']))).mappings().one()
            target=s.root/r['relative_path']
        elif name in {'packet.json','draft.json','validation.json'}:target=path/name
        elif re.fullmatch(r'page-\d{3}-(full|top|middle|bottom)\.png',name):target=path/'pages'/name
        else:fail(404,'자료가 없습니다.')
        if not target.is_file() or target.is_symlink() or not target.resolve().is_relative_to(s.root):fail(404,'자료가 없습니다.')
        return FileResponse(target,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    @router.post('/{job_id}/review',status_code=202)
    async def review(site_code:str,job_id:UUID,request:Request,actor=Depends(identity)):
        import schedule_api
        path,value=job(site_code,job_id,actor)
        content=bytearray()
        async for part in request.stream():
            content.extend(part)
            if len(content)>4*1024*1024:fail(413,'검토 결과가 너무 큽니다.')
        try:
            data=json.loads(content)
            if not isinstance(data,dict):fail(422,'검토 결과 객체가 필요합니다.')
            if data.get('reviewed') is not True:fail(422,'원본 대조 확인이 필요합니다.')
            body=schedule_api.ExtractionInput.model_validate(data.get('input'))
            if str(body.source_file_id)!=value['source_file_id'] or body.draft.pdf_sha256!=value['sha256'] or not body.draft.visual_checked:fail(422,'원본과 검토 결과의 확인 상태가 일치하지 않습니다.')
        except (ValueError,TypeError):fail(422,'검토 결과 형식을 확인하세요.')
        with locked(path):
            value=read_job(path)
            if value['status'] not in {'needs_review','failed'}:fail(409,'현재 상태에서는 검토 결과를 적용할 수 없습니다.')
            write_json(path/'reviewed.json',body.model_dump(mode='json'));save_job(path,value,status='queued',attempts=0,issues=[],event='review_submitted',actor_name=actor_name(actor))
        return public(value)
    return router
