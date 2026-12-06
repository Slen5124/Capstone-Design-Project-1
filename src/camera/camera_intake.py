"""Device-bound photo push channel. No camera URL fetching or business DB access."""
import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException, Request, Response

MAX_BYTES = 20 * 1024**2
# 5 cameras × 24 hours × 14 days × about 6MB (raw + clean) ≈ 10GB.
MAX_STORAGE = 16 * 1024**3
BODY_TIMEOUT_SECONDS = 10
SLUG = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$')
FORMATS = {'image/jpeg': 'JPEG', 'image/png': 'PNG', 'image/webp': 'WEBP'}


def fail(status, detail):
    raise HTTPException(status, detail)


def directory(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Symlink camera paths are not permitted')
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def registry(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        fail(503, 'Camera registry unavailable')
    info = path.stat()
    if os.name == 'posix' and (info.st_uid != 0 or info.st_mode & 0o022):
        fail(503, 'Camera registry permissions are unsafe')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if set(data) != {'schema_version', 'devices'} or data['schema_version'] != 1:
            raise ValueError()
        if not isinstance(data['devices'], list) or len(data['devices']) > 5:
            raise ValueError()
        seen, hashes = set(), set()
        for d in data['devices']:
            if set(d) - {'id','enabled','token_sha256','site_code','view_key','timezone','vision_delivery'}:
                raise ValueError()
            for key in ('id', 'site_code', 'view_key'):
                if not SLUG.fullmatch(d[key]):
                    raise ValueError()
            if type(d['enabled']) is not bool or not re.fullmatch('[0-9a-f]{64}',d['token_sha256']):
                raise ValueError()
            if d['id'] in seen or d['token_sha256'] in hashes:
                raise ValueError()
            seen.add(d['id']); hashes.add(d['token_sha256']); ZoneInfo(d['timezone'])
            delivery = d.get('vision_delivery')
            if delivery is not None:
                if set(delivery) != {'enabled','filename_prefix'} or type(delivery['enabled']) is not bool:
                    raise ValueError()
                if not re.fullmatch(r'[A-Za-z0-9_ #,().-]{1,100}',delivery['filename_prefix']) or '..' in delivery['filename_prefix']:
                    raise ValueError()
        return data['devices']
    except (ValueError, TypeError, KeyError, OSError):
        fail(503, 'Camera registry is invalid')


def database(root):
    path = root/'receipts.sqlite3'
    if path.is_symlink():
        raise ValueError('Symlink database is not permitted')
    db = sqlite3.connect(path, timeout=0.1)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS receipts(
        id TEXT PRIMARY KEY, camera_id TEXT NOT NULL, capture_hour TEXT NOT NULL,
        digest TEXT NOT NULL, receipt TEXT NOT NULL, created_at TEXT NOT NULL,
        raw_size INTEGER NOT NULL, clean_size INTEGER NOT NULL,
        received_hour TEXT NOT NULL, UNIQUE(camera_id,capture_hour),
        UNIQUE(camera_id,received_hour))''')
    if os.name == 'posix': path.chmod(0o600)
    return db


def write_new(path, data):
    directory(path.parent)
    flags = os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)
    try:
        fd=os.open(path, flags, 0o600)
    except FileExistsError:
        # Recover our own completed write after a crash before the receipt commit.
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:raise
        with os.fdopen(os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)),'rb') as stream:
            actual=os.fstat(stream.fileno())
            if actual.st_ino!=info.st_ino or actual.st_size!=len(data) or hashlib.file_digest(stream,'sha256').digest()!=hashlib.sha256(data).digest():raise FileExistsError(path)
        return False
    try:
        with os.fdopen(fd,'wb') as output:
            output.write(data);output.flush();os.fsync(output.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return True


def stored_bytes(root):
    total=0
    for name in ('quarantine','accepted','staging'):
        for path in (root/name).rglob('*'):
            if path.is_symlink():raise ValueError('Symlink spool entry is not permitted')
            if path.is_file():total+=path.stat().st_size
    return total


def cleanup(storage_root, *, now=None):
    root=directory(storage_root);now=now or datetime.now(timezone.utc)
    with closing(database(root)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT id,camera_id FROM receipts WHERE created_at < ?',((now-timedelta(days=14)).isoformat(),)).fetchall()
        for row in rows:
            # Rows came from our own canonical UUID/slug boundary, verify again before deletion.
            if str(UUID(row['id']))!=row['id'] or not SLUG.fullmatch(row['camera_id']):
                raise ValueError('Unsafe receipt cleanup identity')
            for folder,suffix in [('quarantine','.bin'),('accepted','.jpg')]:
                path=root/folder/row['camera_id']/(row['id']+suffix)
                if any(p.is_symlink() for p in (path,*path.parents)):
                    raise ValueError('Unsafe receipt cleanup path')
                path.unlink(missing_ok=True)
            db.execute('DELETE FROM receipts WHERE id=?',(row['id'],))
        live={(r['camera_id'],r['id']) for r in db.execute('SELECT id,camera_id FROM receipts')}
        # A stopped process may leave files before committing its receipt.
        cutoff=(now-timedelta(days=1)).timestamp()
        for folder,suffix in [('quarantine','.bin'),('accepted','.jpg')]:
            for path in (root/folder).glob('*/*'):
                if path.is_symlink() or path.parent.is_symlink():raise ValueError('Unsafe orphan path')
                if (path.suffix!=suffix or not SLUG.fullmatch(path.parent.name) or
                        not re.fullmatch('[0-9a-f-]{36}',path.stem)):continue
                if str(UUID(path.stem))!=path.stem:continue
                if (path.parent.name,path.stem) not in live and path.stat().st_mtime<cutoff:path.unlink()
        for path in (root/'staging').glob('tmp*.bin'):
            if path.is_symlink():raise ValueError('Unsafe staging path')
            if path.is_file() and path.stat().st_mtime<cutoff:path.unlink()
    return len(rows)


def create_app(*, config_path=None, storage_root=None, inspector=None, clock=None,
               vision_inbox='/var/lib/alo-vision/inbox'):
    from photo_guard import process_photo, PhotoRejected, GuardUnavailable
    inspect = inspector or process_photo
    config=Path(config_path or os.environ.get('ALO_CAMERA_REGISTRY','/etc/alo-camera/devices.json'))
    root=directory(storage_root or os.environ.get('ALO_CAMERA_STORAGE','/var/lib/alo-camera'))
    for name in ('staging','quarantine','accepted'):directory(root/name)
    clock=clock or (lambda:datetime.now(timezone.utc))
    queue=asyncio.Semaphore(1)
    app=FastAPI(title='ALOHA Camera Photo Intake',docs_url=None,redoc_url=None,openapi_url=None)

    def authenticate(camera_id, request):
        supplied=request.headers.get('authorization','')
        if not supplied.startswith('Bearer ') or not 16 <= len(supplied[7:]) <= 512:
            fail(401,'Camera authentication required')
        digest=hashlib.sha256(supplied[7:].encode()).hexdigest()
        for device in registry(config):
            if (device['id']==camera_id and device['enabled'] and
                    secrets.compare_digest(device['token_sha256'],digest)):
                return device
        fail(401,'Camera authentication required')

    @app.get('/health')
    def health():
        return {'status':'ok','registered_devices':sum(d['enabled'] for d in registry(config))}

    @app.get('/v1/cameras/{camera_id}/receipts/{receipt_id}')
    def receipt(camera_id: str, receipt_id: UUID, request: Request):
        authenticate(camera_id,request)
        with closing(database(root)) as db:
            row=db.execute('SELECT receipt FROM receipts WHERE id=? AND camera_id=?',(str(receipt_id),camera_id)).fetchone()
        if row is None:fail(404,'Receipt not found')
        return json.loads(row['receipt'])

    @app.post('/v1/cameras/{camera_id}/photos',status_code=201)
    async def photo(camera_id: str, request: Request, response: Response,
                    request_id: UUID=Header(alias='X-Request-ID'),
                    captured_at: str=Header(alias='X-Captured-At'),
                    checksum: str=Header(alias='X-Content-SHA256',pattern='^[0-9a-f]{64}$')):
        device=authenticate(camera_id,request)
        expected=FORMATS.get(request.headers.get('content-type','').split(';')[0].lower())
        if expected is None:fail(415,'Only JPEG, PNG and WebP photos are supported')
        try:
            captured=datetime.fromisoformat(captured_at.replace('Z','+00:00'))
            if captured.utcoffset() is None:raise ValueError()
            captured=captured.astimezone(timezone.utc);now=clock()
        except (ValueError,OverflowError):fail(422,'Use an explicit capture timezone within the last 24 hours')
        hour=captured.replace(minute=0,second=0,microsecond=0).isoformat()
        rid=str(request_id)
        digest=hashlib.sha256(json.dumps([rid,camera_id,captured.isoformat(),checksum,expected],separators=(',',':')).encode()).hexdigest()
        if queue.locked():fail(429,'Another photo inspection is in progress; retry later')
        await queue.acquire()
        temp=None;written=[];db=None
        try:
            db=database(root);db.execute('BEGIN IMMEDIATE')
            prior=db.execute('SELECT * FROM receipts WHERE id=?',(rid,)).fetchone()
            if prior is None and (captured>now+timedelta(minutes=5) or captured<now-timedelta(days=1)):
                fail(422,'Use a capture time within the last 24 hours')
            received_hour=now.replace(minute=0,second=0,microsecond=0).isoformat()
            if prior is None and db.execute('SELECT 1 FROM receipts WHERE camera_id=? AND (capture_hour=? OR received_hour=?)',(camera_id,hour,received_hour)).fetchone():
                fail(409,'One photo per camera per capture hour is permitted')
            # Never replay before verifying the received bytes against the submitted checksum.
            total=stored_bytes(root)
            if ((prior is None and (total+2*MAX_BYTES>MAX_STORAGE or shutil.disk_usage(root).free<1024**3))
                    or (prior is not None and shutil.disk_usage(root).free<MAX_BYTES+1024**2)):
                fail(507,'Camera storage capacity is exhausted')
            with tempfile.NamedTemporaryFile(dir=root/'staging',suffix='.bin',delete=False) as output:
                temp=Path(output.name);size=0;hasher=hashlib.sha256()
                async def read_body():
                    nonlocal size
                    async for chunk in request.stream():
                        size+=len(chunk)
                        if size>MAX_BYTES:fail(413,'Photo exceeds 20MiB')
                        hasher.update(chunk);output.write(chunk)
                try:await asyncio.wait_for(read_body(),timeout=BODY_TIMEOUT_SECONDS)
                except asyncio.TimeoutError:fail(408,'Photo upload timed out')
            if size==0 or hasher.hexdigest()!=checksum:fail(422,'Empty photo or checksum mismatch')
            if authenticate(camera_id,request)!=device:fail(409,'Camera configuration changed; retry after administrator review')
            if prior:
                if prior['camera_id']!=camera_id or prior['digest']!=digest:fail(409,'Request ID has different photo or capture metadata')
                payload=json.loads(prior['receipt'])
                if device.get('vision_delivery',{}).get('enabled') and not payload['vision_queued']:
                    publish(device,payload,root/'accepted'/camera_id/(rid+'.jpg'))
                    db.execute('UPDATE receipts SET receipt=? WHERE id=?',(json.dumps(payload),rid));db.commit()
                response.status_code=200;return payload
            try:
                job=asyncio.create_task(asyncio.to_thread(inspect,temp,expected_format=expected,normalize=True))
                try:result=await asyncio.shield(job)
                except asyncio.CancelledError:
                    await job
                    raise
            except PhotoRejected:fail(422,'Photo failed isolated image inspection')
            except GuardUnavailable:fail(503,'Photo inspection unavailable; no photo was accepted')
            if authenticate(camera_id,request)!=device:fail(409,'Camera configuration changed; retry after administrator review')
            clean=result.get('jpeg_bytes')
            if (result.get('sha256')!=checksum or not isinstance(clean,bytes) or
                    not 0<len(clean)<=MAX_BYTES or not clean.startswith(b'\xff\xd8') or not clean.endswith(b'\xff\xd9')):
                fail(503,'Photo inspection returned an invalid result')
            raw_path=root/'quarantine'/camera_id/(rid+'.bin')
            clean_path=root/'accepted'/camera_id/(rid+'.jpg')
            for path,data in [(raw_path,temp.read_bytes()),(clean_path,clean)]:
                if write_new(path,data):written.append(path)
            payload={'id':rid,'camera_id':camera_id,'site_code':device['site_code'],
                     'view_key':device['view_key'],'status':'accepted','captured_at':captured.isoformat(),
                     'source_sha256':checksum,'processed_sha256':hashlib.sha256(clean).hexdigest(),
                     'width':result['width'],'height':result['height'],
                     'inspection_ms':result['elapsed_ms'],'vision_queued':False}
            db.execute('INSERT INTO receipts VALUES(?,?,?,?,?,?,?,?,?)',
                       (rid,camera_id,hour,digest,json.dumps(payload),now.isoformat(),size,len(clean),received_hour))
            db.commit();written.clear()
            # Publish only after durable acceptance. Retrying resumes a pending delivery.
            if device.get('vision_delivery',{}).get('enabled'):
                publish(device,payload,clean_path)
                db.execute('UPDATE receipts SET receipt=? WHERE id=?',(json.dumps(payload),rid));db.commit()
            return payload
        except sqlite3.OperationalError:fail(503,'Camera receipt store is busy; retry later')
        except FileExistsError:fail(409,'Photo storage path is already reserved; administrator review required')
        finally:
            if db:db.close()
            for path in written:path.unlink(missing_ok=True)
            if temp:temp.unlink(missing_ok=True)
            queue.release()

    def publish(device,payload,clean_path):
        try:
            captured=datetime.fromisoformat(payload['captured_at']).astimezone(ZoneInfo(device['timezone']))
            leaf=device['vision_delivery']['filename_prefix']+captured.strftime('%Y%m%d-%H%M%S')+'.jpg'
            if clean_path.is_symlink():raise ValueError('Unsafe delivery source')
            clean=clean_path.read_bytes()
            if hashlib.sha256(clean).hexdigest()!=payload['processed_sha256']:raise ValueError('Delivery hash mismatch')
            write_new(Path(vision_inbox)/device['site_code']/device['view_key']/leaf,clean)
            payload['vision_queued']=True
        except (OSError,ValueError):fail(503,'Photo accepted; Vision delivery pending. Retry the same request ID.')

    return app


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cleanup',action='store_true');args=parser.parse_args()
    if args.cleanup:print(json.dumps({'expired_receipts':cleanup(os.environ.get('ALO_CAMERA_STORAGE','/var/lib/alo-camera'))}))
