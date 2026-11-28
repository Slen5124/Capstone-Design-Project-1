"""Opt-in disposable PostgreSQL tests and bilingual SQLite migration benchmark."""
import hashlib,json,os,sqlite3,statistics,tempfile,time,unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID,uuid4

from sqlalchemy import Boolean,Column,DateTime,Integer,MetaData,String,Table,Uuid,create_engine,insert,select,text,update
from sqlalchemy.engine import make_url
from project_service import ProjectService
from copilot_history import scope_id
import copilot_search as search
import copilot_pg_lexical as pg

CARDS=[
 ('조명 사진 반려','사진에서 조명이 꺼져 있어서 다시 촬영해야 합니다.','조명 사진을 다시 찍으라고 한 이유는?','Why was the lighting photo rejected?'),
 ('벽체 석고보드 진행률','벽 보드 설치 진행률은 85%입니다.','벽체 진행률은 얼마였어?','What was the drywall progress?'),
 ('스프링클러 기간 연장','소방 점검 방문 일정 때문에 검사 기한 연장을 요청했습니다.','스프링클러 검사 기간을 늘린 이유는?','Why was the sprinkler inspection extension requested?'),
 ('피팅룸 조명 재제출','피팅룸 전체 조명을 켠 사진으로 재제출했습니다.','탈의실 전등 재촬영 기록을 찾아줘.','Find the fitting room lights resubmission.'),
 ('바닥 타일 파손','바닥 타일이 파손되어 자재를 교환했습니다.','파손된 바닥 타일은 어떻게 처리했어?','What was done about the damaged floor tiles?'),
 ('천장 검사 보류','천장 위 배선 점검을 기다리고 있습니다.','천장 검사는 왜 보류했어?','Why was the ceiling inspection on hold?'),
 ('출입문 자재 배송','출입문 자재는 배송 중이며 금요일 도착 예정입니다.','출입문 배송은 어디까지 됐어?','What was the door delivery status?'),
 ('페인트 색상 변경','본사 요청으로 도장 색상을 흰색으로 변경했습니다.','페인트 색상 변경 내용을 알려줘.','What paint colour change was requested?'),
 ('전기 배선 사진','전기 배선 점검 사진은 관리자가 제출했습니다.','전기 배선 사진 제출 기록이 있어?','Was the electrical wiring photo submitted?'),
 ('디퓨저 납품 지연','디퓨저 납품이 늦어져 설치를 미뤘습니다.','디퓨저 설치가 늦어진 이유는?','Why was the diffuser installation delayed?'),
 ('유리 패널 운송','유리 패널 배송이 악천후로 지연되었습니다.','유리 패널 운송은 왜 늦었지?','Why was the glazing panel shipment late?'),
 ('안전 점검 장비 교체','안전 점검에서 소화기 교체를 요청했습니다.','안전 점검에서 어떤 장비를 교체했어?','What equipment replacement followed the safety inspection?'),
 ('보고서 다운로드','주간 보고서 탭에서 생성된 PDF를 열 수 있습니다.','주간 보고서 PDF를 어디서 열어?','Where can I download the weekly report PDF?'),
 ('사진 첨부 방법','현장 제출 화면에서 사진을 첨부하고 진행률을 입력합니다.','진행률과 사진은 어떻게 제출해?','How do I submit photos and progress?'),
 ('금속 프레임 검토','금속 프레임 설치 증빙을 본사에서 수락했습니다.','금속 프레임 증빙 검토 결과는?','Was the metal frame evidence accepted?'),
 ('카운터 목공 치수','카운터 치수가 달라 목공 작업을 수정했습니다.','카운터 목공 작업을 수정한 이유는?','Why was the counter carpentry revised?'),
 ('Schedule extension for plumbing','Plumbing inspection needs two more days for pressure testing.','배관 공정 기간 연장을 왜 요청했어?','Why did the plumbing inspection need a schedule extension?'),
 ('Restroom waterproofing report','Waterproofing is 90% complete; a leakage check remains.','화장실 방수 진행률은 얼마였어?','What progress was reported for restroom waterproofing?'),
 ('Fire door handle delivery','The replacement handles were delivered to the site office.','방화문 손잡이는 어디로 배송됐어?','Where were the replacement fire door handles delivered?'),
 ('Roof leak review','The roof leak photograph was rejected because its location was unclear.','지붕 누수 사진을 반려한 이유는?','Why was the roof leak photo rejected?'),
 ('Elevator test schedule','The elevator safety test is scheduled after the cable inspection.','엘리베이터 시험 일정은 어떻게 돼?','When was the elevator safety test scheduled?'),
 ('Signage permit document','The signage permit must be attached before installation begins.','간판 설치 전에 필요한 허가 자료는?','What permit is required before installing signage?'),
 ('Floor protection removal','Temporary floor protection stays until equipment delivery finishes.','바닥 보호재는 언제 제거해?','When should temporary floor protection be removed?'),
 ('Door frame resubmission','A closer photograph of the door frame fixings was requested.','문틀 고정 부위 사진을 왜 다시 제출했어?','Why was a closer door frame photograph requested?'),
]

@unittest.skipUnless(os.getenv('ALO_TEST_DISPOSABLE_DB')=='1','Explicit disposable database required')
class PostgresLexicalTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  url=make_url(os.environ['ALO_TEST_PG_LEXICAL_URL'])
  if not url.database or ('stage' not in url.database and not url.database.endswith('_test')):
   raise ValueError('Only explicitly disposable stage/test databases accepted')
  if url.host not in {'127.0.0.1','localhost'}:raise ValueError('Loopback DB required')
  cls.admin=create_engine(url);cls.url=url
  migration=Path(os.environ['ALO_TEST_LEXICAL_MIGRATION'])
  with cls.admin.connect() as c:
   if os.getenv('ALO_TEST_LEXICAL_APPLY_MIGRATION')=='1':
    c.connection.driver_connection.execute(migration.read_text(encoding='utf-8'));c.commit()
   else:c.execute(text('SELECT 1 FROM copilot_search.turn_lexical LIMIT 0'))
 @classmethod
 def tearDownClass(cls):cls.admin.dispose()
 def setUp(self):
  self.schema='lexical_test_'+uuid4().hex
  self.version='test-'+uuid4().hex
  with self.admin.begin() as c:c.execute(text('CREATE SCHEMA '+self.schema))
  self.engine=create_engine(self.url,connect_args={'options':'-csearch_path='+self.schema+',public'})
  self.tmp=tempfile.TemporaryDirectory(prefix='alo-lexical-test-')
  self.root=Path(self.tmp.name)
  meta=MetaData()
  Table('users',meta,Column('id',Uuid,primary_key=True),Column('is_active',Boolean))
  Table('site_memberships',meta,Column('site_id',Uuid),Column('user_id',Uuid),Column('organization_id',Uuid),Column('is_active',Boolean))
  Table('files',meta,Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('relative_path',String),Column('size_bytes',Integer),Column('sha256',String),Column('kind',String),Column('status',String),Column('uploaded_by',Uuid))
  Table('question_archives',meta,Column('id',Uuid,primary_key=True),Column('site_id',Uuid),Column('archive_file_id',Uuid),Column('description',String),Column('asked_at',DateTime(timezone=True)))
  # The test schema must own its own tables even when the stage public schema
  # already contains canonical tables with the same names.
  meta.create_all(self.engine,checkfirst=False);self.tables=meta.tables
  self.service=ProjectService(self.engine,self.tables,[],self.root)
  self.ctx={'user_id':uuid4(),'organization_id':uuid4(),'site':{'id':uuid4(),'timezone':'UTC'},'schedule':{'id':uuid4()}}
  self.other={**self.ctx,'user_id':uuid4()}
  for ctx in (self.ctx,self.other):
   with self.engine.begin() as c:
    c.execute(insert(self.tables['users']).values(id=ctx['user_id'],is_active=True))
    c.execute(insert(self.tables['site_memberships']).values(site_id=ctx['site']['id'],user_id=ctx['user_id'],organization_id=ctx['organization_id'],is_active=True))
  self.flag=patch.dict(os.environ,{'ALO_COPILOT_LEXICAL_BACKEND':'postgres','ALO_COPILOT_SEMANTIC_SEARCH':'0'})
  self.flag.start();self.version_patch=patch.object(pg,'VERSION',self.version);self.version_patch.start()
  self.sequence=0
 def tearDown(self):
  self.flag.stop();self.version_patch.stop()
  self.engine.dispose()
  with self.admin.begin() as c:
   c.execute(text('DELETE FROM copilot_search.turn_lexical WHERE index_version=:v'),{'v':self.version})
   c.execute(text('DROP SCHEMA '+self.schema+' CASCADE'))
  self.tmp.cleanup()
 def save(self,q,a,ctx=None,turn=None):
  ctx=ctx or self.ctx;turn=turn or str(uuid4());fid=uuid4();self.sequence+=1
  doc={'request_id':turn,'question':q,'answer':a,'status':'complete','schedule_id':str(ctx['schedule']['id']),
       'week_start':'2031-02-17','asked_at':(datetime(2031,2,17,tzinfo=timezone.utc)+timedelta(seconds=self.sequence)).isoformat(),
       'conversation_id':scope_id(ctx,date(2031,2,17))}
  raw=json.dumps(doc,ensure_ascii=False).encode();path=str(fid)+'.json';(self.root/path).write_bytes(raw)
  with self.engine.begin() as c:
   c.execute(insert(self.tables['files']).values(id=fid,site_id=ctx['site']['id'],relative_path=path,size_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),kind='copilot_turn',status='ready',uploaded_by=ctx['user_id']))
   exists=c.execute(select(self.tables['question_archives'].c.id).where(self.tables['question_archives'].c.id==UUID(turn))).first()
   if exists:c.execute(update(self.tables['question_archives']).where(self.tables['question_archives'].c.id==UUID(turn)).values(archive_file_id=fid))
   else:c.execute(insert(self.tables['question_archives']).values(id=UUID(turn),site_id=ctx['site']['id'],archive_file_id=fid,description='copilot:v1:'+doc['conversation_id'],asked_at=datetime.fromisoformat(doc['asked_at'])))
  return doc,fid
 def test_bilingual_benchmark_and_ranking_parity(self):
  data=[]
  for i,(q,a,ko,en) in enumerate(CARDS):
   doc,_=self.save(q+' / Task '+str(101+i),a);data.append((doc,ko,en,i))
  self.save('조명 사진 반려 / Task 101','다른 사용자에게만 보이는 자료',self.other)
  search.rebuild_sqlite(self.service);result=search.rebuild(self.service)
  self.assertEqual(25,result['indexed'])
  self.assertEqual(25,search.rebuild(self.service)['unchanged'])
  rows=[]
  for doc,ko,en,i in data:
   for language,question in [('ko',ko),('en',en)]:
    start=time.perf_counter();old=search.sqlite_candidates(self.service,self.ctx,question,[]);old_ms=(time.perf_counter()-start)*1000
    start=time.perf_counter();new=search.text_candidates(self.service,self.ctx,question,[]);new_ms=(time.perf_counter()-start)*1000
    old_ids=[str(r[0]) for r in old];new_ids=[str(r[0]) for r in new]
    self.assertEqual(set(old_ids),set(new_ids),'Candidate-set regression: '+question)
    rows.append({'language':language,'question':question,'expected':doc['request_id'],'sqlite':old_ids,'postgres':new_ids,'sqlite_ms':old_ms,'postgres_ms':new_ms})
  self.assertGreaterEqual(sum(bool(r['postgres']) and r['postgres'][0]==r['expected'] for r in rows),sum(bool(r['sqlite']) and r['sqlite'][0]==r['expected'] for r in rows))
  for language in ('ko','en'):
   subset=[r for r in rows if r['language']==language]
   print(json.dumps({'language':language,'n':len(subset),'sqlite_top1':sum(bool(r['sqlite']) and r['sqlite'][0]==r['expected'] for r in subset),
    'postgres_top1':sum(bool(r['postgres']) and r['postgres'][0]==r['expected'] for r in subset),
    'sqlite_top3':sum(r['expected'] in r['sqlite'][:3] for r in subset),'postgres_top3':sum(r['expected'] in r['postgres'][:3] for r in subset),
    'sqlite_median_ms':round(statistics.median(r['sqlite_ms'] for r in subset),2),'postgres_median_ms':round(statistics.median(r['postgres_ms'] for r in subset),2)}))
  output=os.getenv('ALO_TEST_LEXICAL_RESULT')
  if output:Path(output).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 def test_postgres_only_permissions_updates_and_deletions(self):
  doc,fid=self.save('조명 사진 반려 이유','등기구 점등 상태를 확인할 수 없었습니다.')
  with patch('copilot_search.database',side_effect=AssertionError('SQLite must not be opened')):
   search.rebuild(self.service)
   self.assertTrue(search.search(self.service,self.ctx,'조명 사진 반려',[]))
   for field in ('user_id','organization_id'):
    self.assertEqual([],search.search(self.service,{**self.ctx,field:uuid4()},'조명 사진 반려',[]))
   for other in ({**self.ctx,'site':{'id':uuid4()}},{**self.ctx,'schedule':{'id':uuid4()}}):
    self.assertEqual([],search.search(self.service,other,'조명 사진 반려',[]))
   self.assertEqual([],search.search(self.service,self.ctx,'조명 사진 반려',[doc['request_id']]))
   new,newfid=self.save('조명 사진 반려 이유','전체 조명을 켠 사진으로 보완했습니다.',turn=doc['request_id'])
   self.assertEqual([],search.search(self.service,self.ctx,'조명 사진 반려',[]))
   search.record(self.service,self.ctx,new,newfid)
   self.assertIn('보완',search.search(self.service,self.ctx,'조명 사진 반려',[])[0]['answer'])
   with self.engine.begin() as c:c.execute(self.tables['question_archives'].delete())
   self.assertEqual([],search.search(self.service,self.ctx,'조명 사진 반려',[]))
   self.assertEqual(1,search.rebuild(self.service)['removed'])

if __name__=='__main__':unittest.main(verbosity=2)
