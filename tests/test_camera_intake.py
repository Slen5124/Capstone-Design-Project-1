import hashlib,io,json,sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from protected_file_fixtures import protected_files

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src/camera'),str(ROOT/'src/backend')]

@pytest.fixture
def camera(tmp_path,protected_files):
 from camera_intake import create_app
 source=io.BytesIO();Image.new('RGB',(320,180),'green').save(source,format='JPEG',comment=b'untrusted metadata');photo=source.getvalue()
 processed=io.BytesIO();Image.new('RGB',(320,180),'green').save(processed,format='JPEG');clean=processed.getvalue()
 cfg=tmp_path/'devices.json';device={'id':'china-store-camera','enabled':True,'token_sha256':hashlib.sha256(b'camera-only-test-key').hexdigest(),'site_code':'china-store','view_key':'camera-main','timezone':'Asia/Shanghai'}
 cfg.write_text(json.dumps({'schema_version':1,'devices':[device]}))
 cfg.chmod(0o600);protected_files(cfg)
 calls=[]
 def inspect(path,expected_format=None,normalize=False):
  calls.append(path.read_bytes());return {'format':'JPEG','width':320,'height':180,'elapsed_ms':12.5,'sha256':hashlib.sha256(photo).hexdigest(),'jpeg_bytes':clean}
 now=datetime(2026,12,4,5,0,tzinfo=timezone.utc)
 app=create_app(config_path=cfg,storage_root=tmp_path/'spool',inspector=inspect,clock=lambda:now)
 return TestClient(app),photo,clean,calls,cfg,device,now,tmp_path/'spool'

def send(c,photo,*,token='camera-only-test-key',camera='china-store-camera',id=None,captured='2026-12-04T12:59:00+08:00',sha=None):
 return c.post('/v1/cameras/'+camera+'/photos',content=photo,headers={'Authorization':'Bearer '+token,'X-Request-ID':str(id or uuid4()),'X-Captured-At':captured,'X-Content-SHA256':sha or hashlib.sha256(photo).hexdigest(),'Content-Type':'image/jpeg'})

def test_device_receipt_preserves_raw_and_uses_normalized_copy(camera):
 c,photo,clean,calls,cfg,dev,now,root=camera
 rid=uuid4();r=send(c,photo,id=rid);assert r.status_code==201,r.text
 d=r.json();assert d['status']=='accepted' and d['vision_queued'] is False and d['inspection_ms']==12.5
 assert len(calls)==1 and next((root/'quarantine').rglob('*.bin')).read_bytes()==photo
 assert next((root/'accepted').rglob('*.jpg')).read_bytes()==clean
 assert 'path' not in r.text and 'camera-only-test-key' not in r.text
 replay=send(c,photo,id=rid);assert replay.status_code==200 and replay.json()==d and len(calls)==1
 assert send(c,photo+b'x',id=rid).status_code==409
 assert send(c,photo).status_code==409
 assert c.get('/v1/cameras/'+dev['id']+'/receipts/'+str(rid),headers={'Authorization':'Bearer camera-only-test-key'}).json()==d

def test_scope_time_checksum_and_revoke_before_decoding(camera):
 c,p,clean,calls,cfg,dev,now,root=camera
 assert send(c,p,token='wrong').status_code==401
 assert send(c,p,camera='other').status_code==401
 assert send(c,p,captured='2026-12-04T13:10:00+08:00').status_code==422
 assert send(c,p,captured='2026-12-04T12:00:00').status_code==422
 assert send(c,p,sha='0'*64).status_code==422
 dev['enabled']=False;cfg.write_text(json.dumps({'schema_version':1,'devices':[dev]}))
 assert send(c,p).status_code==401 and not calls

def test_missing_registry_and_inspector_failure_do_not_accept(tmp_path,camera,protected_files):
 from camera_intake import create_app
 from photo_guard import GuardUnavailable,PhotoRejected
 c,p,clean,calls,cfg,dev,now,root=camera
 empty=tmp_path/'empty.json';empty.write_text('{"schema_version":1,"devices":[]}')
 empty.chmod(0o600);protected_files(empty)
 app=create_app(config_path=empty,storage_root=tmp_path/'empty',clock=lambda:now)
 assert send(TestClient(app),p).status_code==401
 for error,expected in [(GuardUnavailable('down'),503),(PhotoRejected('malformed'),422)]:
  def inspect(*a,**k):raise error
  fail=create_app(config_path=cfg,storage_root=tmp_path/str(expected),clock=lambda:now,inspector=inspect)
  assert send(TestClient(fail),p).status_code==expected
  assert not list((tmp_path/str(expected)/'accepted').rglob('*.jpg'))

def test_cleanup_only_expired_camera_material(camera):
 from camera_intake import cleanup
 c,p,clean,calls,cfg,dev,now,root=camera
 assert send(c,p).status_code==201
 assert cleanup(root,now=now+timedelta(days=13))==0
 assert cleanup(root,now=now+timedelta(days=15))==1
 assert not list((root/'quarantine').rglob('*.bin')) and not list((root/'accepted').rglob('*.jpg'))

def test_symlink_spool_rejected(tmp_path):
 from camera_intake import create_app
 real=tmp_path/'real';real.mkdir();link=tmp_path/'link'
 try:link.symlink_to(real,target_is_directory=True)
 except OSError:pytest.skip('symlink privilege unavailable')
 with pytest.raises(ValueError):create_app(config_path=tmp_path/'cfg',storage_root=link)

def test_crash_orphan_recovery_and_retention(camera):
 import os
 from camera_intake import write_new,cleanup
 c,p,clean,calls,cfg,dev,now,root=camera;rid=uuid4()
 raw=root/'quarantine'/dev['id']/(str(rid)+'.bin');processed=root/'accepted'/dev['id']/(str(rid)+'.jpg')
 write_new(raw,p);write_new(processed,clean)
 assert send(c,p,id=rid).status_code==201
 orphan=root/'quarantine'/dev['id']/(str(uuid4())+'.bin');write_new(orphan,b'orphan')
 old=(now-timedelta(days=2)).timestamp();os.utime(orphan,(old,old))
 assert cleanup(root,now=now)==0 and not orphan.exists() and raw.exists()

def test_receiving_hour_limit_blocks_backdated_burst(camera):
 c,p,*_=camera
 assert send(c,p).status_code==201
 assert send(c,p,captured='2026-12-04T11:00:00+08:00').status_code==409

def test_delayed_exact_retry_keeps_retained_receipt(camera):
 from camera_intake import create_app
 c,p,clean,calls,cfg,dev,now,root=camera;rid=uuid4()
 original=send(c,p,id=rid);assert original.status_code==201
 later=TestClient(create_app(config_path=cfg,storage_root=root,clock=lambda:now+timedelta(days=2)))
 retry=send(later,p,id=rid);assert retry.status_code==200 and retry.json()==original.json()

def test_slow_body_deadline_releases_camera_slot(camera,monkeypatch):
 import asyncio,httpx,camera_intake
 c,p,*_=camera
 monkeypatch.setattr(camera_intake,'BODY_TIMEOUT_SECONDS',.01)
 async def check():
  async def slow():
   yield p[:20];await asyncio.sleep(.1);yield p[20:]
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.app),base_url='http://camera') as client:
   r=await client.post('/v1/cameras/china-store-camera/photos',content=slow(),headers={'Authorization':'Bearer camera-only-test-key','X-Request-ID':str(uuid4()),'X-Captured-At':'2026-12-04T12:59:00+08:00','X-Content-SHA256':hashlib.sha256(p).hexdigest(),'Content-Type':'image/jpeg'})
   assert r.status_code==408
 asyncio.run(check())
 assert send(c,p).status_code==201

def test_revocation_during_inspection_prevents_acceptance(camera):
 from camera_intake import create_app
 c,p,clean,calls,cfg,dev,now,root=camera
 def inspect(*a,**k):
  dev['enabled']=False;cfg.write_text(json.dumps({'schema_version':1,'devices':[dev]}))
  return {'format':'JPEG','width':320,'height':180,'elapsed_ms':1,'sha256':hashlib.sha256(p).hexdigest(),'jpeg_bytes':clean}
 app=create_app(config_path=cfg,storage_root=root,clock=lambda:now,inspector=inspect)
 assert send(TestClient(app),p).status_code==401
 assert not list((root/'accepted').rglob('*.jpg'))
