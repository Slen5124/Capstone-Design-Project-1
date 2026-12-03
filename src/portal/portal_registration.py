"""Signup and HQ decisions. Pending accounts never receive an API credential."""
from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4
from collections import deque
import hashlib, re, secrets
from sqlalchemy import MetaData, Table, select, insert, update, delete, func
from sqlalchemy.exc import IntegrityError
from portal_auth import AuthStore, AuthError, SESSION_TTL_SECONDS, SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN


class RegistrationError(AuthError):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def open_registration_store():
    from pathlib import Path
    from sqlalchemy import create_engine, URL
    password = Path('/etc/alo-backend/db_password').read_text().strip()
    engine = create_engine(URL.create('postgresql+psycopg',username='alo_app',password=password,
        host='127.0.0.1',port=5432,database='alo_db'),pool_pre_ping=True,pool_size=3,max_overflow=3)
    return DatabaseAuthStore(engine)


class DatabaseAuthStore(AuthStore):
    def __init__(self, engine, tables=None, *, clock=None):
        super().__init__({}, **({'clock': clock} if clock else {}))
        self.engine = engine
        if tables is None:
            m = MetaData()
            tables = {n: Table(n, m, autoload_with=engine, resolve_fks=False) for n in (
                'portal_accounts','portal_access_tokens','users','organizations','sites','schedules','site_memberships')}
        self.t = tables
        self._signup_attempts = {}

    def _now(self):
        return datetime.fromtimestamp(self._clock(), timezone.utc)

    def _find_account(self, username):
        a = self.t['portal_accounts']
        sites = self.t['sites']
        with self.engine.connect() as c:
            row = c.execute(select(a,sites.c.name.label('assigned_site_name')).outerjoin(sites,sites.c.id==a.c.site_id)
                .where(a.c.username == username)).mappings().first()
            if row and row['status'] == 'approved':
                u = self.t['users']
                if not c.execute(select(u.c.id).where(u.c.id == row['user_id'],u.c.is_active.is_(True))).first():
                    return None
        return dict(row) if row else None

    def _metadata(self, row):
        return {key: row[key] for key in ('username','display_name','email','company','requested_site','status','role','can_approve','decision_reason')} | {
            'id': str(row['id']), 'user_id': str(row['user_id']) if row['user_id'] else None,
            'organization_id': str(row['organization_id']) if row['organization_id'] else None,
            'created_at': row['created_at'].isoformat(), 'decided_at': row['decided_at'].isoformat() if row['decided_at'] else None,
            'version': row['version'], 'requested_role':row.get('requested_role'), 'assigned_site_name':row.get('assigned_site_name'), 'site_code': '', 'schedule_id': '', 'token': ''}

    def _session_account(self, row):
        account = self._metadata(row)
        if row['status'] != 'approved':
            return account
        with self.engine.begin() as c:
            sites, schedules, tokens = (self.t[n] for n in ('sites','schedules','portal_access_tokens'))
            site = c.execute(select(sites).where(sites.c.id == row['site_id'])).mappings().one()
            schedule = c.execute(select(schedules).where(schedules.c.site_id == row['site_id'])
                .order_by(schedules.c.created_at.desc(),schedules.c.id.desc()).limit(1)).mappings().first()
            if not schedule:
                raise RegistrationError('배정 현장의 공정표를 확인할 수 없습니다.',409)
            raw = secrets.token_urlsafe(48)
            c.execute(delete(tokens).where(tokens.c.expires_at <= self._now()))
            c.execute(insert(tokens).values(token_sha256=hashlib.sha256(raw.encode()).hexdigest(),account_id=row['id'],
                created_at=self._now(),expires_at=self._now()+timedelta(seconds=SESSION_TTL_SECONDS)))
        account.update(site_code=site['code'],schedule_id=str(schedule['id']),token=raw)
        return account

    def lookup(self, cookie_token):
        session = super().lookup(cookie_token)
        if not session:
            return None
        row = self._find_account(session['account']['username'])
        if not row:
            return None
        current = self._metadata(row)
        if current['status'] == 'approved' and session['account'].get('token'):
            current.update({k:session['account'][k] for k in ('token','site_code','schedule_id')})
        current['needs_relogin'] = current['status']=='approved' and not current['token']
        session['account'] = current
        return session

    def logout(self, token):
        session = super().lookup(token)
        if session and session['account'].get('token'):
            t = self.t['portal_access_tokens']
            with self.engine.begin() as c:
                c.execute(delete(t).where(t.c.token_sha256 == hashlib.sha256(session['account']['token'].encode()).hexdigest()))
        return super().logout(token)

    def signup_sites(self):
        sites,schedules=self.t['sites'],self.t['schedules']
        with self.engine.connect() as c:
            rows=c.execute(select(sites.c.code,sites.c.name).where(
                ~func.lower(sites.c.code).like('%test%'),
                select(schedules.c.id).where(schedules.c.site_id==sites.c.id).exists()
            ).order_by(sites.c.code)).mappings().all()
        return [{'code':r['code'],'name':r['name'] if '\ufffd' not in r['name'] else r['code'].replace('-',' ').title()} for r in rows]

    def register(self, data, ip):
        allowed = {'username','display_name','email','company','requested_role','requested_site','password','password_confirm','csrf'}
        if set(data)-allowed:
            raise RegistrationError('가입 요청에 허용되지 않은 항목이 있습니다.')
        with self._lock:
            now = self._clock()
            for key, values in list(self._signup_attempts.items()):
                while values and values[0] <= now-3600: values.popleft()
                if not values:self._signup_attempts.pop(key,None)
            attempts = self._signup_attempts.setdefault(ip[:128],deque())
            if len(attempts)>=10 or len(self._signup_attempts)>1024:
                raise RegistrationError('가입 신청이 많습니다. 잠시 후 다시 시도하세요.',429)
            attempts.append(now)
        requested_role=data.get('requested_role')
        if not isinstance(requested_role,str) or requested_role not in {'field','hq'}:
            raise RegistrationError('현장관리자 또는 중앙관리자를 선택하세요.')
        clean = {'requested_role':requested_role}
        for key, maximum, required in [('username',48,True),('display_name',100,True),('email',254,True),('company',200,False),('requested_site',200,requested_role=='field')]:
            value = data.get(key,'')
            if not isinstance(value,str) or len(value)>maximum or (required and not value.strip()):
                raise RegistrationError('필수 항목과 입력 길이를 확인하세요.')
            clean[key] = value.strip()
        if requested_role=='hq':
            clean['requested_site']=''
        elif clean['requested_site'] not in {s['code'] for s in self.signup_sites()}:
            raise RegistrationError('등록된 담당 현장을 선택하세요.')
        clean['username'] = clean['username'].lower()
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{2,47}',clean['username']):
            raise RegistrationError('아이디는 영문 소문자·숫자·점·밑줄·하이픈 3~48자로 입력하세요.')
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',clean['email']):
            raise RegistrationError('이메일 주소를 확인하세요.')
        password = data.get('password','')
        if not isinstance(password,str) or not 10<=len(password)<=128 or password!=data.get('password_confirm'):
            raise RegistrationError('비밀번호는 10~128자로 입력하고 확인 값도 일치해야 합니다.')
        salt = secrets.token_bytes(16)
        hashed = hashlib.scrypt(password.encode(),salt=salt,n=SCRYPT_N,r=SCRYPT_R,p=SCRYPT_P,dklen=SCRYPT_DKLEN).hex()
        a,u = self.t['portal_accounts'],self.t['users']
        try:
            with self.engine.begin() as c:
                if c.execute(select(func.count()).select_from(a).where(a.c.status=='pending')).scalar_one()>=200:
                    raise RegistrationError('현재 가입 신청이 많습니다. 본사에 문의해 주세요.',429)
                if c.execute(select(u.c.id).where(u.c.auth_provider=='alo-portal',u.c.auth_subject==clean['username'])).first():
                    raise RegistrationError('이미 사용 중인 아이디입니다.',409)
                c.execute(insert(a).values(id=uuid4(),**clean,password_salt=salt.hex(),password_hash=hashed,
                    status='pending',role=None,can_approve=False,user_id=None,organization_id=None,site_id=None,
                    created_at=self._now(),decided_at=None,decided_by=None,decision_reason='',version=0))
        except IntegrityError:
            raise RegistrationError('이미 사용 중인 아이디입니다.',409) from None
        return clean['username']

    def _approver(self, c, actor):
        a,m,u,sites = (self.t[n] for n in ('portal_accounts','site_memberships','users','sites'))
        row = c.execute(select(a).where(a.c.id==UUID(actor['id']),a.c.status=='approved',a.c.role=='hq',a.c.can_approve.is_(True))).mappings().first()
        if not row:
            raise RegistrationError('본사 가입 승인 권한이 필요합니다.',403)
        managed = list(c.execute(select(sites.c.id,sites.c.code,sites.c.name)
            .join(m,m.c.site_id==sites.c.id).join(u,u.c.id==m.c.user_id)
            .where(m.c.user_id==row['user_id'],m.c.organization_id==row['organization_id'],m.c.role=='hq',
                   m.c.is_active.is_(True),u.c.is_active.is_(True))).mappings())
        if not managed:
            raise RegistrationError('관리하는 현장이 없습니다.',403)
        return row,managed

    @staticmethod
    def public(row):
        return {key:row[key] for key in ('username','display_name','email','company','requested_site','status','decision_reason','role','version')} | {
            'id':str(row['id']),'created_at':row['created_at'].isoformat(),
            'decided_at':row['decided_at'].isoformat() if row['decided_at'] else None,
            'requested_role':row.get('requested_role'), 'assigned_site_name':row.get('assigned_site_name')}

    def requests(self, actor):
        a = self.t['portal_accounts']
        with self.engine.connect() as c:
            _,sites = self._approver(c,actor)
            site_table=self.t['sites']
            rows = c.execute(select(a,site_table.c.name.label('assigned_site_name')).outerjoin(site_table,site_table.c.id==a.c.site_id)
                .where(a.c.email!='').order_by(a.c.created_at.desc()).limit(500)).mappings()
            return {'items':[self.public(r) for r in rows], 'sites':[{'code':r['code'],'name':r['name']} for r in sites]}

    def decide(self, actor, account_id, payload, outcome):
        if set(payload)-{'version','site_code','role','reason'}:
            raise RegistrationError('허용되지 않은 승인 항목입니다.')
        if type(payload.get('version')) is not int:
            raise RegistrationError('신청 버전을 확인하세요.')
        reason = payload.get('reason','')
        if not isinstance(reason,str) or len(reason)>1000 or (outcome=='reject' and not reason.strip()):
            raise RegistrationError('거절 사유를 입력하세요.')
        a,u,org,m = (self.t[n] for n in ('portal_accounts','users','organizations','site_memberships'))
        with self.engine.begin() as c:
            approver,sites = self._approver(c,actor)
            row = c.execute(select(a).where(a.c.id==UUID(account_id)).with_for_update()).mappings().first()
            if not row:raise RegistrationError('가입 신청을 찾을 수 없습니다.',404)
            if row['id']==approver['id']:raise RegistrationError('자신의 가입 신청을 승인할 수 없습니다.',403)
            if row['status']!='pending' or row['version']!=payload['version']:
                raise RegistrationError('이미 처리되었거나 변경된 신청입니다. 새로고침하세요.',409)
            values={'status':'rejected','decided_at':self._now(),'decided_by':approver['user_id'],
                    'decision_reason':reason.strip(),'version':row['version']+1}
            if outcome=='approve':
                role = payload.get('role')
                if role not in {'field','hq'}:raise RegistrationError('승인 역할을 선택하세요.')
                site = next((s for s in sites if s['code']==payload.get('site_code')),None)
                if not site:raise RegistrationError('관리하는 현장 안에서만 배정할 수 있습니다.',403)
                schedules = self.t['schedules']
                if not c.execute(select(schedules.c.id).where(schedules.c.site_id==site['id'])).first():
                    raise RegistrationError('공정표가 등록된 현장을 선택하세요.',409)
                org_id = approver['organization_id'] if role=='hq' else uuid4()
                if role=='field':c.execute(insert(org).values(id=org_id,name=row['company'] or row['display_name'],organization_type='partner'))
                c.execute(insert(u).values(id=row['id'],auth_provider='alo-portal',auth_subject=row['username'],display_name=row['display_name'],is_active=True))
                c.execute(insert(m).values(site_id=site['id'],user_id=row['id'],organization_id=org_id,role=role,is_active=True))
                values.update(status='approved',role=role,site_id=site['id'],user_id=row['id'],organization_id=org_id)
            changed = c.execute(update(a).where(a.c.id==row['id'],a.c.status=='pending',a.c.version==payload['version']).values(**values))
            if changed.rowcount!=1:raise RegistrationError('다른 담당자가 이미 처리했습니다.',409)
            current = c.execute(select(a).where(a.c.id==row['id'])).mappings().one()
            return self.public(current)
