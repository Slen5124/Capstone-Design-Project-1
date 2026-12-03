"""Loopback-only review UI for the test site; token stays on the server."""
import os, base64, gzip, hashlib, json, mimetypes, re, secrets, subprocess, time, urllib.error, urllib.request
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, urlencode, unquote
from uuid import uuid4, UUID
from zoneinfo import ZoneInfo
from http.cookies import SimpleCookie
from html import escape
from sqlalchemy.exc import SQLAlchemyError
from portal_auth import AuthStore, AuthError, SESSION_COOKIE_NAME, login_form, account_page, session_cookie, clear_session_cookie
from portal_registration import open_registration_store, RegistrationError
from registration_views import signup_page, status_page, approval_page
from portal_boundary import PortalBoundary

BASE = Path(os.environ.get('ALO_PROJECT_HOME', str(Path(__file__).resolve().parent)))
CONFIG = json.loads((BASE/'private.json').read_text())
SITE = os.environ.get('ALO_DEFAULT_SITE', 'demo-site')
SCHEDULE = os.environ.get('ALO_DEFAULT_SCHEDULE', '00000000-0000-4000-8000-000000000001')
ROOT = f'/api/v1/sites/{SITE}/schedules/{SCHEDULE}'
HTML = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ALOHA 새 API 보고서 시험</title>
<style>body{font:16px system-ui;max-width:800px;margin:4rem auto;padding:1rem;color:#1e2925}button,select{font:inherit;padding:.6rem;margin:.2rem}button{background:#203e34;color:white;border:0;border-radius:6px}section{border:1px solid #bac7bf;border-radius:8px;padding:1.2rem;margin:1.2rem 0}small{color:#57645d}pre{white-space:pre-wrap;overflow-wrap:anywhere}a{color:#126749}</style>
<h1>주차별 보고서 · 새 API 시험</h1><p>시험 현장: brea-weekly-test-20261109 · 실제 카메라 사진 참조 · 보고서에 TEST 표시</p><section><label>보고 주차 <select id="week"></select></label><button id="load">자료 확인</button><button id="create">선택한 주차 초안 만들기</button><p id="status" role="status"></p></section><section><h2>선택 주차 자료</h2><div id="info"></div></section><section><h2>생성된 보고서</h2><div id="reports"></div></section>
<script>const $=id=>document.getElementById(id),token='__CSRF__';for(let i=1;i<=15;i++){const o=document.createElement('option');o.value=i;o.textContent=i+'주차';$('week').append(o)}$('week').value='7';async function api(path,opts={}){const r=await fetch(path,{credentials:'same-origin',...opts});const v=await r.json();if(!r.ok)throw Error(v.error||'요청 실패');return v}async function load(){try{const week=$('week').value;const [m,r]=await Promise.all([api('/material?week='+week),api('/reports?week='+week)]);$('info').textContent=`기간 ${m.period_start}~${m.period_end} / 작업 ${m.tasks.length}개 / 카메라 사진 ${m.daily_site_photos.length}장 / 누락 작업 ${m.missing_task_ids.length}개`;const box=$('reports');box.replaceChildren();for(const row of r.items){const p=document.createElement('p');p.textContent=`${row.mode} · ${row.status} · ${row.period_start} · revision ${row.revision} `;if(row.report_file_id){const a=document.createElement('a');a.href='/pdf/'+row.id;a.target='_blank';a.textContent='PDF 열기';p.append(a)}box.append(p)}$('status').textContent='AWS 새 API에서 자료를 확인했습니다.'}catch(e){$('status').textContent=e.message}}$('load').onclick=load;$('week').onchange=load;$('create').onclick=async()=>{try{$('status').textContent='PDF 생성 중...';const v=await api('/create',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify({week:Number($('week').value)})});$('status').textContent=v.reused?'같은 자료의 기존 PDF를 사용했습니다.':'새 PDF를 생성했습니다.';await load()}catch(e){$('status').textContent=e.message}};load();</script></html>'''
FRONT_HTML=(Path(__file__).resolve().parents[2]/'frontend/src/aws-index.html').read_text(encoding='utf-8')
STATIC_ROOT=Path(os.environ.get('ALO_FRONTEND_ROOT', str(Path(__file__).resolve().parents[2]/'frontend/dist'))).resolve()
MAX_REQUEST_BYTES = 25 * 1024 * 1024
# Publish only assets referenced by live pages. Photos and report PDFs use the
# authenticated, site-scoped file API rather than legacy demo asset paths.
PUBLIC_ASSETS={p.name for p in STATIC_ROOT.glob('aws-*.html')}
for page in STATIC_ROOT.glob('aws-*.html'):
    for ref in re.findall(r'(?:src|href)=[\"\x27]([^\"\x27]+)',page.read_text(encoding='utf-8')):
        name=ref.split('?',1)[0]
        if Path(name).suffix.lower() in {'.js','.css','.svg','.ttf','.woff2'}:PUBLIC_ASSETS.add(name)
PUBLIC_ASSETS.update({'assets/noto-sans-kr.ttf','assets/noto-sans-kr.woff2','assets/fonts/PretendardVariable.woff2'})

def request(method,path,body=None,*,role='hq',raw=None,headers=None,token=None):
    payload=raw if raw is not None else None if body is None else json.dumps(body).encode()
    r=urllib.request.Request('http://127.0.0.1:8002'+path,data=payload,method=method,
        headers={'Authorization':'Bearer '+(token if token is not None else CONFIG[role+'_token']),**({'Content-Type':'application/json'} if body is not None else {}),**(headers or {})})
    try:
        with urllib.request.urlopen(r,timeout=90) as res:return res.read(),res.status
    except urllib.error.HTTPError as e:return e.read(),e.code

class Server(ThreadingHTTPServer):
    request_queue_size = 128
    def __init__(self):
        self.boundary=PortalBoundary()
        self.auth=open_registration_store()
        super().__init__(('127.0.0.1',8003),Handler)

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    timeout=10
    def setup(self):
        super().setup()
        self.boundary=getattr(self.server,'boundary',None) or PortalBoundary()
    def client_ip(self):
        return self.boundary.client_ip(self.headers,self.client_address[0])
    def secure_cookie(self):
        return self.boundary.secure(self.headers)
    def signup_cookie(self,token):
        return 'alo_signup_csrf='+token+'; Path=/; Max-Age=1800; HttpOnly; SameSite=Strict'+('; Secure' if self.secure_cookie() else '')
    def end_headers(self):
        self.send_header('Content-Security-Policy', "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'same-origin')
        super().end_headers()

    def accepts_gzip(self):
        wildcard = False
        for entry in self.headers.get('Accept-Encoding', '').lower().split(','):
            encoding, _, parameter = entry.strip().partition(';')
            if encoding.strip() not in {'gzip', '*'}:
                continue
            quality = parameter.strip()
            match = re.fullmatch(r'q\s*=\s*(0(?:\.\d{0,3})?|1(?:\.0{0,3})?)', quality)
            enabled = not quality or bool(match and float(match[1]) > 0)
            if encoding.strip() == 'gzip':
                return enabled
            wildcard = enabled
        return wildcard

    def session_view(self):
        return {'csrf':self.session['csrf'],'site_code':self.account['site_code'],'schedule_id':self.account['schedule_id'],'role':self.account['role'],'username':self.account['username'],'status':self.account.get('status','approved'),'can_approve':self.account.get('can_approve',False),'needs_relogin':self.account.get('needs_relogin',False),'test_only':False}

    def send_shell(self, data, mime):
        # The HTML route already checked this session; avoid another network round trip.
        if urlparse(self.path).path.startswith('/fe/') and getattr(self,'session',None) and b'</head>' in data:
            snapshot=json.dumps({'issued_at':int(time.time()*1000),'session':self.session_view()},ensure_ascii=True,separators=(',',':'))
            snapshot=snapshot.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
            bootstrap=b'<script id="aloha-session-bootstrap" type="application/json">'+snapshot.encode()+b'</script>'
            data=data.replace(b'</head>',bootstrap+b'</head>',1)
        headers = {'Vary': 'Accept-Encoding'}
        if self.accepts_gzip():
            data = gzip.compress(data, compresslevel=3, mtime=0)
            headers['Content-Encoding'] = 'gzip'
        return self.send(data, mime=mime, headers=headers)

    def current_session(self):
        cookie=SimpleCookie()
        try:cookie.load(self.headers.get('Cookie',''))
        except Exception:return None
        item=cookie.get(SESSION_COOKIE_NAME)
        return self.server.auth.lookup(item.value) if item else None
    def require_session(self,redirect=False,approved=True):
        try:self.session=self.current_session()
        except SQLAlchemyError:
            self.json({'detail':'계정 저장소에 연결할 수 없습니다. 잠시 후 다시 시도하세요.'},503)
            return False
        if self.session:
            self.account=self.session['account']
            if approved and (self.account.get('status','approved')!='approved' or self.account.get('needs_relogin')):
                if redirect:self.redirect('/account-status')
                else:self.json({'detail':'본사 승인 후 다시 로그인하세요.','status':self.account.get('status')},403)
                return False
            return True
        if redirect:self.redirect('/login')
        else:self.json({'detail':'로그인이 필요합니다.'},401)
        return False
    def redirect(self,path,cookie=None):
        self.send_response(303);self.send_header('Location',path)
        if cookie:self.send_header('Set-Cookie',cookie)
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length','0');self.end_headers()
    def credentials_form(self):
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=4096:raise ValueError('Invalid login length')
        if not self.boundary.accepts(self.headers,require_origin=True):raise ValueError('Invalid origin')
        return parse_qs(self.read_body(n).decode('utf-8'),max_num_fields=4)
    def login(self):
        try:
            values=self.credentials_form();username=values.get('username',[''])[0];password=values.get('password',[''])[0]
            if len(username)>128 or len(password)>256:raise ValueError('Invalid login')
            session=self.server.auth.login(username,password,self.client_ip());a=session['account']
        except (ValueError,UnicodeError,AuthError):
            return self.send(login_form(message='계정 또는 비밀번호를 확인하세요.').encode(),401,'text/html; charset=utf-8')
        except SQLAlchemyError:
            return self.send(login_form(message='계정 저장소에 연결할 수 없습니다. 잠시 후 다시 시도하세요.').encode(),503,'text/html; charset=utf-8')
        old=self.current_session()
        if old:self.server.auth.logout(old['token'])
        if a.get('status','approved')!='approved':
            return self.redirect('/account-status',session_cookie(session['token'],secure=self.secure_cookie()))
        page='02-field-submission.html' if a['role']=='field' else 'index.html'
        self.redirect('/fe/'+page+'?'+urlencode({'mode':'aws','week':6,'site':a['site_code']}),session_cookie(session['token'],secure=self.secure_cookie()))
    def logout(self):
        if not self.require_session(approved=False):return
        try:values=self.credentials_form()
        except (ValueError,UnicodeError):return self.json({'detail':'Invalid request'},403)
        if not secrets.compare_digest(values.get('csrf',[''])[0],self.session['csrf']):return self.json({'detail':'Invalid CSRF'},403)
        self.server.auth.logout(self.session['token']);self.redirect('/login',clear_session_cookie(secure=self.secure_cookie()))
    def signup_screen(self,csrf,*,message='',status=200):
        try:sites=getattr(self.server.auth,'signup_sites',lambda:[])()
        except SQLAlchemyError:return self.json({'detail':'현장 목록을 불러오지 못했습니다. 잠시 후 다시 시도하세요.'},503)
        return self.send(signup_page(csrf=csrf,message=message,sites=sites).encode(),status,'text/html; charset=utf-8',
            headers={'Set-Cookie':self.signup_cookie(csrf)})
    def registration_form(self):
        if not self.boundary.accepts(self.headers,require_origin=True):raise RegistrationError('요청 출처를 확인하세요.',403)
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=8192:raise RegistrationError('요청 크기를 확인하세요.',413)
        values=parse_qs(self.read_body(n).decode('utf-8'),max_num_fields=10,keep_blank_values=True)
        if any(len(v)!=1 for v in values.values()):raise RegistrationError('중복 입력 항목입니다.')
        cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''))
        token=cookie.get('alo_signup_csrf')
        if not token or not secrets.compare_digest(token.value.encode(),values.get('csrf',[''])[0].encode()):raise RegistrationError('가입 화면을 새로고침하고 다시 시도하세요.',403)
        return {key:value[0] for key,value in values.items()}
    def signup(self):
        if not hasattr(self.server.auth,'register'):return self.json({'detail':'회원가입을 준비 중입니다.'},503)
        try:
            values=self.registration_form();username=self.server.auth.register(values,self.client_ip())
            session=self.server.auth.login(username,values['password'],self.client_ip())
            return self.redirect('/account-status',session_cookie(session['token'],secure=self.secure_cookie()))
        except RegistrationError as error:
            csrf=secrets.token_urlsafe(32)
            return self.signup_screen(csrf,message=str(error),status=error.status)
        except (ValueError,UnicodeError):return self.json({'detail':'가입 입력을 확인하세요.'},422)
        except SQLAlchemyError:return self.json({'detail':'가입 신청을 처리하지 못했습니다. 잠시 후 로그인 여부를 확인하세요.'},503)
    def account_request(self,parsed):
        if not self.require_session():return
        try:
            if parsed.path=='/api/account-requests' and self.command=='GET':return self.json(self.server.auth.requests(self.account))
            match=re.fullmatch(r'/api/account-requests/([0-9a-fA-F-]{36})/(approve|reject)',parsed.path)
            if not match or self.command!='POST':return self.json({'detail':'Not found'},404)
            if not self.boundary.accepts(self.headers,require_origin=True) or not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),self.session['csrf']):return self.json({'detail':'세션을 새로고침하세요.'},403)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192:return self.json({'detail':'요청 크기를 확인하세요.'},413)
            payload=json.loads(self.read_body(n))
            if not isinstance(payload,dict):return self.json({'detail':'요청 형식을 확인하세요.'},422)
            return self.json(self.server.auth.decide(self.account,match[1],payload,match[2]))
        except RegistrationError as error:return self.json({'detail':str(error)},error.status)
        except (ValueError,UnicodeError):return self.json({'detail':'입력 형식을 확인하세요.'},422)
        except SQLAlchemyError:return self.json({'detail':'가입 승인을 처리하지 못했습니다. 목록을 새로고침하세요.'},503)
    def static(self,candidate,mime):
        data=candidate.read_bytes()
        # Only public FE assets are reusable; business responses remain no-store.
        if candidate.suffix.lower()=='.html':return self.send_shell(data,mime)
        compressed=self.accepts_gzip() and candidate.suffix.lower() in {'.js','.css','.svg'}
        digest=hashlib.sha256(data).hexdigest()
        etag='"'+digest+('-gzip' if compressed else '')+'"'
        versioned=parse_qs(urlparse(self.path).query).get('v')==[digest[:12]]
        fresh=self.headers.get('If-None-Match')==etag
        if compressed and not fresh:data=gzip.compress(data,compresslevel=6,mtime=0)
        self.send_response(304 if fresh else 200)
        self.send_header('ETag',etag);self.send_header('Cache-Control','private, max-age=31536000, immutable' if versioned else 'private, max-age=0, must-revalidate')
        self.send_header('Vary','Accept-Encoding');self.send_header('X-Content-Type-Options','nosniff')
        if not fresh:
            self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)))
            if compressed:self.send_header('Content-Encoding','gzip')
        self.end_headers()
        if not fresh:self.wfile.write(data)
    def gateway(self):
        parsed=urlparse(self.path)
        match=re.fullmatch(r'/gateway/(field|hq)(/api/v1/.*)',parsed.path)
        if not match:return self.json({'detail':'Not found'},404)
        role,path=match.groups();method=self.command
        if role!=self.account['role']:return self.json({'detail':'이 계정에 허용되지 않은 역할입니다.'},403)
        uuid=r'[0-9a-fA-F-]{36}'
        # Read access follows the authenticated API's site memberships. Do not
        # grant memberships here or substitute the default site's schedule.
        target=re.fullmatch(r'/api/v1/sites/([A-Za-z0-9_-]+)(?:/.*)?',path)
        site=f'/api/v1/sites/{target.group(1) if target else SITE}'
        scoped=re.match(re.escape(site)+r'/schedules/('+uuid+r')(?:/|$)',path)
        read_root=site+'/schedules/'+scoped.group(1) if scoped else ROOT
        source_ask=re.escape(site)+r'/copilot/ask'
        completion=re.escape(site)+r'/completion'
        daily_review=re.escape(site)+r'/daily-records/'+uuid+r'/reviews'
        reads=[r'/api/v1/me',r'/api/v1/sites',r'/api/v1/site-timezone',re.escape(site)+r'/lifecycle',re.escape(site)+r'/(schedules|overview|participants|source-material)',
            re.escape(site)+r'/schedule-imports(?:/'+uuid+r'(?:/artifacts/(?:original\.pdf|draft\.json|packet\.json|validation\.json|page-\d{3}-(?:full|top|middle|bottom)\.png))?)?',
            re.escape(site)+r'/files/'+uuid,
            re.escape(site)+r'/daily-records',
            re.escape(site)+r'/daily-records/'+uuid+r'(/candidates)?',
            re.escape(read_root)+r'/(tasks|field-home|change-requests|report-input|reports)',re.escape(read_root)+r'/copilot/status',
            re.escape(read_root)+r'/copilot/history',re.escape(site)+r'/copilot/history',
            re.escape(read_root)+r'/tasks/'+uuid+r'(/history|/rejection-records/'+uuid+r'|/copilot-source/(manager_submission|ai_observation)/'+uuid+r')?',
            re.escape(read_root)+r'/change-requests/'+uuid]
        writes={'field':[re.escape(site)+r'/lifecycle/restore-requests',re.escape(site)+r'/files',re.escape(read_root)+r'/tasks/'+uuid+r'/(submissions|change-requests)',
                         re.escape(read_root)+r'/copilot/ask',
                         re.escape(read_root)+r'/change-requests/'+uuid+r'/messages'],
                'hq':[r'/api/v1/sites',re.escape(site)+r'/lifecycle/(close|restore-requests(?:/'+uuid+r'/decision)?)',re.escape(site)+r'/schedule-imports(?:/'+uuid+r'/review)?',source_ask,daily_review,re.escape(read_root)+r'/reports',re.escape(site)+r'/files',re.escape(read_root)+r'/tasks/'+uuid+r'/(reviews|change-requests)',
                      re.escape(read_root)+r'/copilot/ask',
                      re.escape(read_root)+r'/change-requests/'+uuid+r'/(messages|decision)',
                      re.escape(site)+r'/reports/'+uuid+r'/decision']}
        allowed=reads if method=='GET' else writes[role] if method=='POST' else [re.escape(read_root)+r'/tasks/'+uuid+r'/classification', completion] if method=='PATCH' and role=='hq' else []
        if not any(re.fullmatch(rule,path) for rule in allowed):return self.json({'detail':'시험 현장에 허용된 기능만 사용할 수 있습니다.'},403)
        raw=None;headers={}
        if method!='GET':
            if not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),self.session['csrf']):return self.json({'detail':'세션을 새로고침하세요.'},403)
            if self.headers.get('Origin') and not self.boundary.accepts(self.headers):return self.json({'detail':'Invalid origin'},403)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=MAX_REQUEST_BYTES:return self.json({'detail':'파일 또는 요청 크기를 확인하세요.'},413)
            raw=self.read_body(n)
            headers={'Content-Type':self.headers.get('Content-Type','application/json')}
            if self.headers.get('X-Content-SHA256'):headers['X-Content-SHA256']=self.headers['X-Content-SHA256']
        data,status=request(method,path+('?' + parsed.query if parsed.query else ''),role=role,raw=raw,headers=headers,token=self.account['token'])
        mime='application/json'
        if method=='GET' and (re.fullmatch(r'/api/v1/sites/[A-Za-z0-9_-]+/files/'+uuid,path) or '/schedule-imports/' in path and '/artifacts/' in path) and status==200:
            sample=data.lstrip()
            mime='image/jpeg' if data.startswith(b'\xff\xd8') else 'image/png' if data.startswith(b'\x89PNG') else 'image/webp' if data.startswith(b'RIFF') else 'application/pdf' if data.startswith(b'%PDF') else 'application/json' if sample[:1] in {b'{',b'['} else 'application/octet-stream'
        return self.send(data,status,mime)
    def read_body(self, length):
        self.body_read = True
        return self.rfile.read(length)
    def discard_body(self):
        try:
            remaining = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return
        if not 0 < remaining <= MAX_REQUEST_BYTES:
            return
        deadline = time.monotonic() + 1
        while remaining:
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                return
            self.connection.settimeout(timeout)
            try:
                chunk = self.rfile.read1(min(remaining, 64 * 1024))
            except OSError:
                return
            if not chunk:
                return
            remaining -= len(chunk)
    def send(self,data,status=200,mime='application/json',headers=None):
        headers=dict(headers or {})
        if status==200 and mime.split(';',1)[0].strip().lower()=='application/json' and len(data)>=1024 and self.accepts_gzip():
            data=gzip.compress(data,compresslevel=3,mtime=0)
            headers['Content-Encoding']='gzip'
            vary=[value.strip() for value in headers.get('Vary','').split(',') if value.strip()]
            if 'accept-encoding' not in {value.lower() for value in vary}:vary.append('Accept-Encoding')
            headers['Vary']=', '.join(vary)
        original_timeout=self.connection.gettimeout()
        try:
            self.send_response(status)
            rejected_unread_write = status >= 400 and self.command in {'POST', 'PATCH'} and not self.body_read
            if rejected_unread_write:
                self.send_header('Connection', 'close')
            self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            for key,value in (headers or {}).items():self.send_header(key,value)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            if mime=='application/pdf':self.connection.settimeout(60)
            self.wfile.write(data)
            if rejected_unread_write:
                # Discard the unread body before closing so the response can reach the client.
                self.discard_body()
        except (ConnectionError,TimeoutError) as error:
            self.close_connection=True
            self.log_error('Response transfer stopped (%s)',type(error).__name__)
        finally:
            try:self.connection.settimeout(original_timeout)
            except OSError:pass
    def allowed(self):return self.boundary.accepts(self.headers)
    def json(self,value,status=200):self.send(json.dumps(value,ensure_ascii=False,default=str).encode(),status)
    def do_GET(self):
        self.body_read=False
        if not self.allowed():return self.json({'error':'Invalid host'},403)
        parsed=urlparse(self.path)
        if parsed.path.startswith('/brand/'):
            assets={
                '/brand/fonts.css':('fonts.css','text/css; charset=utf-8'),
                '/brand/PretendardVariable.woff2':('assets/fonts/PretendardVariable.woff2','font/woff2'),
                '/brand/LICENSE':('assets/fonts/LICENSE','text/plain; charset=utf-8'),
                '/brand/brand-motion.css':('brand-motion.css','text/css; charset=utf-8'),
                '/brand/brand-motion.js':('brand-motion.js','text/javascript; charset=utf-8'),
            }
            asset=assets.get(parsed.path)
            if not asset:return self.json({'error':'Not found'},404)
            relative,mime=asset;candidate=(STATIC_ROOT/relative).resolve()
            if not candidate.is_relative_to(STATIC_ROOT) or not candidate.is_file():return self.json({'error':'Not found'},404)
            return self.static(candidate,mime)
        if parsed.path=='/signup':
            csrf=secrets.token_urlsafe(32)
            return self.signup_screen(csrf)
        if parsed.path=='/login':
            current=self.current_session()
            if current:
                if current['account'].get('status','approved')!='approved' or current['account'].get('needs_relogin'):return self.redirect('/account-status')
                account=current['account'];page='02-field-submission.html' if account['role']=='field' else 'index.html'
                content=account_page(username=account['username'],role=account['role'],csrf=current['csrf'],continue_url='/fe/'+page+'?'+urlencode({'mode':'aws','week':6,'site':account['site_code']}),can_approve=account.get('can_approve',False))
                return self.send(content.encode(),mime='text/html; charset=utf-8')
            return self.send(login_form().encode(),mime='text/html; charset=utf-8')
        if parsed.path in {'/account-status','/session'}:
            if not self.require_session(redirect=parsed.path=='/account-status',approved=False):return
            if parsed.path=='/account-status':return self.send(status_page(self.account,self.session['csrf']).encode(),mime='text/html; charset=utf-8')
            return self.json(self.session_view())
        if parsed.path=='/api/account-requests':return self.account_request(parsed)
        if parsed.path=='/account-requests':
            if not self.require_session(redirect=True):return
            try:self.server.auth.requests(self.account)
            except RegistrationError as error:return self.json({'detail':str(error)},error.status)
            return self.send(approval_page().encode(),mime='text/html; charset=utf-8')
        if parsed.path in {'/material','/reports'} or parsed.path.startswith('/pdf/'):
            return self.json({'error':'Legacy unscoped reads retired.'},410)
        if not self.require_session(redirect=parsed.path=='/' or parsed.path.startswith('/fe/')):return
        if parsed.path.startswith('/gateway/'):
            try:return self.gateway()
            except Exception:return self.json({'detail':'서버 연결을 확인하세요.'},503)
        if parsed.path=='/' or parsed.path=='/fe' and self.account['role']=='field':
            page='02-field-submission.html' if self.account['role']=='field' else 'index.html'
            return self.redirect('/fe/'+page+'?'+urlencode({'mode':'aws','week':6,'site':self.account['site_code']}))
        if parsed.path=='/connected':return self.json({'error':'Legacy test UI retired; use the scoped FE.'},410)
        if parsed.path.startswith('/fe/'):
            relative=unquote(parsed.path.removeprefix('/fe/'))
            if self.account['role']=='field':
                query=parse_qs(parsed.query,keep_blank_values=True)
                page=relative.removeprefix('aws-')
                # Redirect before reading HTML so the HQ shell can never flash.
                if page in {'','index.html','01-hq-review.html'}:
                    week=query.get('week',['6'])[0]
                    if not re.fullmatch(r'(?:[1-9]|[1-4][0-9]|5[0-2])',week):week='6'
                    return self.redirect('/fe/02-field-submission.html?'+urlencode({'mode':'aws','week':week,'site':self.account['site_code']}))
                if page in {'00-site-overview.html','02-field-submission.html','03-weekly-report.html'}:
                    if query.get('site')!=[self.account['site_code']] or query.get('mode') not in (['aws'],['api']):
                        query['site']=[self.account['site_code']]
                        if query.get('mode') not in (['aws'],['api']):query['mode']=['aws']
                        return self.redirect('/fe/'+relative+'?'+urlencode(query,doseq=True))
            if relative in {'index.html','00-site-overview.html','01-hq-review.html','02-field-submission.html','03-weekly-report.html'} and parse_qs(parsed.query).get('mode',[''])[0] in {'aws','api'}:
                relative='aws-'+relative
            candidate=(STATIC_ROOT/relative).resolve()
            if (relative not in PUBLIC_ASSETS or not candidate.is_relative_to(STATIC_ROOT) or not candidate.is_file() or
                    candidate.suffix.lower() not in {'.html','.js','.css','.jpg','.jpeg','.png','.svg','.ttf','.woff2','.pdf'}):
                return self.json({'error':'Not found'},404)
            mime=mimetypes.guess_type(candidate.name)[0] or 'application/octet-stream'
            if candidate.suffix.lower() in {'.html','.js','.css'}:mime+='; charset=utf-8'
            return self.static(candidate,mime)
        try:
            if parsed.path in {'/material','/reports'}:
                week=int(parse_qs(parsed.query)['week'][0]);assert 1<=week<=15
                from datetime import date,timedelta
                start=(date(2025,1,6)+timedelta(weeks=week-1)).isoformat()
                route=ROOT+('/report-input?week_start='+start if parsed.path=='/material' else '/reports')
                raw,status=request('GET',route)
                if parsed.path=='/reports' and status==200:
                    rows=json.loads(raw)['items'];raw=json.dumps({'items':[x for x in rows if x['period_start']==start]},default=str).encode()
                return self.send(raw,status)
            if parsed.path.startswith('/pdf/'):
                rid=str(UUID(parsed.path.removeprefix('/pdf/')))
                raw,status=request('GET',ROOT+'/reports')
                if status!=200:return self.send(raw,status)
                row=next((x for x in json.loads(raw)['items'] if str(x['id'])==rid and x['report_file_id']),None)
                if not row:return self.json({'error':'PDF not available'},404)
                raw,status=request('GET',f'/api/v1/sites/{SITE}/files/{row["report_file_id"]}')
                return self.send(raw,status,'application/pdf' if status==200 else 'application/json')
        except (KeyError,ValueError,AssertionError):return self.json({'error':'Invalid week or ID'},400)
        return self.json({'error':'Not found'},404)
    def do_POST(self):
        self.body_read = False
        if self.path in {'/submit','/create'}:return self.json({'error':'Legacy test mutation retired; use the scoped API.'},410)
        if not self.allowed():return self.json({'detail':'Invalid host'},403)
        if self.path=='/login':return self.login()
        if self.path=='/logout':return self.logout()
        if self.path=='/signup':return self.signup()
        if self.path.startswith('/api/account-requests/'):return self.account_request(urlparse(self.path))
        if not self.require_session():return
        if self.path.startswith('/gateway/'):
            if not self.allowed():return self.json({'detail':'Invalid host'},403)
            try:return self.gateway()
            except Exception:return self.json({'detail':'요청을 처리하지 못했습니다.'},503)
        if not self.allowed() or self.path not in {'/create','/submit'} or self.headers.get('X-CSRF-Token')!=self.server.csrf:return self.json({'error':'Invalid request'},403)
        if not self.boundary.accepts(self.headers):return self.json({'error':'Invalid origin'},403)
        try:
            n=int(self.headers.get('Content-Length','0'));assert 0<n<MAX_REQUEST_BYTES
            data=json.loads(self.read_body(n));week=data['week'];assert type(week)==int and 1<=week<=15
            start=(date(2025,1,6)+timedelta(weeks=week-1)).isoformat()
            if self.path=='/submit':
                task=str(UUID(data['task_id']))
                material,status=request('GET',ROOT+'/report-input?week_start='+start)
                if status!=200:return self.send(material,status)
                if task not in {t['task_id'] for t in json.loads(material)['tasks']}:return self.json({'error':'이 주차의 작업을 선택하세요.'},422)
                progress=data['progress_percent'];assert type(progress) in (int,float) and 0<=progress<=100
                captured=datetime.fromisoformat(data['captured_local']);assert captured.tzinfo is None
                captured=captured.replace(tzinfo=ZoneInfo('America/Los_Angeles'))
                assert date.fromisoformat(start)<=captured.date()<=date.fromisoformat(start)+timedelta(days=6)
                filename=data['filename'];assert isinstance(filename,str) and len(filename)<=160
                suffix=Path(filename).suffix.lower();assert suffix in {'.jpg','.jpeg','.png','.webp'}
                photo=base64.b64decode(data['photo'],validate=True);assert 0<len(photo)<=15*1024*1024
                fid=str(uuid4());name='site-evidence'+suffix
                query=urlencode({'file_id':fid,'filename':name,'purpose':'photo'})
                uploaded,status=request('POST',f'/api/v1/sites/{SITE}/files?'+query,role='field',raw=photo,
                    headers={'Content-Type':'application/octet-stream','X-Content-SHA256':hashlib.sha256(photo).hexdigest()})
                if status not in (200,201):return self.send(uploaded,status)
                row,status=request('POST',ROOT+'/tasks/'+task+'/submissions',{'id':str(uuid4()),'photo_file_ids':[fid],
                    'captured_at':captured.isoformat(),'reporting_week_start':start,'progress_percent':progress,
                    'photo_progress':{fid:progress},'body':'TEST ONLY: test-site photo and manager percentage for frontend integration.'},role='field')
                return self.send(row,status)
            mode=data.get('mode','draft');assert mode in {'draft','final'}
            raw,status=request('POST',ROOT+'/reports',{'id':str(uuid4()),'week_start':start,'mode':mode})
            if status not in (200,201):return self.send(raw,status)
            # Agent runs only against the isolated test site. Keep request/worker paths identical to the scheduled flow.
            run=subprocess.run(['/home/ubuntu/alo-backend/project-api/venv/bin/python','/home/ubuntu/alo-backend/project-api/current/agent/project_worker.py','--once',
                '--cache','/home/ubuntu/alo-backend/project-api/cache'],env={**__import__('os').environ,'ALO_PROJECT_API_BASE':'http://127.0.0.1:8002','ALO_PROJECT_AGENT_TOKEN':CONFIG['agent_token']},capture_output=True,timeout=120)
            if run.returncode:return self.json({'error':'보고서 생성 프로그램 오류'},503)
            return self.send(raw,status)
        except (ValueError,KeyError,TypeError,AssertionError,base64.binascii.Error):return self.json({'error':'입력한 주차·사진·촬영 시각을 확인하세요.'},400)
        except Exception:return self.json({'error':'보고서 생성 확인 실패'},503)

    def do_PATCH(self):
        self.do_POST()

if __name__=='__main__':Server().serve_forever()
