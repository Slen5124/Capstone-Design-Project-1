"""Approval lifecycle and real HTTP boundaries; no AWS credentials or writes."""
import ast
import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import insert, select, func, update
from sqlalchemy.exc import IntegrityError
from test_operating_project_api import api
from test_portal_auth import account_record, BACKEND
from project_accounts import auth_tables, token_identity
from portal_registration import DatabaseAuthStore, RegistrationError

NOW = datetime(2025, 2, 20, 9, tzinfo=timezone.utc)


@pytest.fixture
def registration(api):
    client, ids, engine, tables, root = api
    accounts, tokens = auth_tables(tables['users'].metadata)
    accounts.create(engine); tokens.create(engine)
    tables = dict(tables) | {accounts.name: accounts, tokens.name: tokens}
    store = DatabaseAuthStore(engine, tables, clock=lambda: NOW.timestamp())
    for role in ('hq', 'field'):
        credentials = account_record(role)
        with engine.begin() as c:
            c.execute(insert(accounts).values(id=uuid4(),username=role,
                password_salt=credentials['password_salt'],password_hash=credentials['password_hash'],
                display_name=role,email='',company='',requested_site='',status='approved',role=role,
                can_approve=role=='hq',user_id=ids[role],organization_id=ids[role+'org'],site_id=ids['site'],
                created_at=NOW,decision_reason='',version=1))
    client.app.state.project_service.identity_lookup = lambda hashed: token_identity(engine,accounts,tokens,tables['users'],hashed,NOW)
    yield store, client, ids, tables


def payload(username='new.worker'):
    # Entirely synthetic fixture password, never a live credential.
    return dict(username=username,display_name='<script>name</script>',email=username+'@example.invalid',
        company='Example contractor',requested_role='field',requested_site='brea',password='fixture-pass-123',password_confirm='fixture-pass-123')


def actor(store, role='hq'):
    return store.login(role,'field-secret','127.0.0.1')['account']


def test_pending_approval_fresh_login_scoping_and_revocation(registration):
    store, client, ids, tables = registration
    store.register(payload(),'signup-ip')
    pending=store.login('new.worker','fixture-pass-123','signup-ip')
    assert pending['account']['status']=='pending' and pending['account']['token']==''
    admin=actor(store)
    listing=store.requests(admin)
    assert len(listing['items'])==1 and listing['sites']==[{'code':'brea','name':'brea'}]
    assert not any(key in json.dumps(listing) for key in ('password_hash','password_salt','token_sha256'))
    item=listing['items'][0]
    approved=store.decide(admin,item['id'],dict(version=0,site_code='brea',role='field'),'approve')
    assert approved['status']=='approved'
    old=store.lookup(pending['token'])['account']
    assert old['needs_relogin'] and old['token']==''
    fresh=store.login('new.worker','fixture-pass-123','signup-ip')
    token=fresh['account']['token']; headers={'Authorization':'Bearer '+token}
    assert client.get('/api/v1/sites',headers=headers).json()[0]['code']=='brea'
    assert client.get('/api/v1/sites/other/schedules',headers=headers).status_code==403
    with store.engine.connect() as c:
        rows=c.execute(select(tables['site_memberships']).where(tables['site_memberships'].c.user_id==UUID(item['id']))).mappings().all()
        assert len(rows)==1 and rows[0]['role']=='field'
        stored=c.execute(select(tables['portal_access_tokens'])).mappings().all()
        assert token not in json.dumps([dict(r) for r in stored],default=str)
    with pytest.raises(RegistrationError) as duplicate:
        store.decide(admin,item['id'],dict(version=0,site_code='brea',role='field'),'approve')
    assert duplicate.value.status==409
    store.logout(fresh['token'])
    assert client.get('/api/v1/sites',headers=headers).status_code==401


def test_no_privilege_injection_wrong_scope_field_approval_or_empty_rejection(registration):
    store, _, ids, tables = registration
    with pytest.raises(RegistrationError):store.register(payload()|{'can_approve':True},'ip')
    store.register(payload(),'ip')
    admin=actor(store); item=store.requests(admin)['items'][0]
    for actor_value, values, outcome, status in [
        (actor(store,'field'),dict(version=0,site_code='brea',role='field'),'approve',403),
        (admin,dict(version=0,site_code='other',role='field'),'approve',403),
        (admin,dict(version=0,site_code='brea',role='superuser'),'approve',422),
        (admin,dict(version=0,reason=' '),'reject',422),
        (admin,dict(version=4,reason='declined'),'reject',409),
    ]:
        with pytest.raises(RegistrationError) as error:store.decide(actor_value,item['id'],values,outcome)
        assert error.value.status==status
    with store.engine.connect() as c:
        assert c.execute(select(func.count()).select_from(tables['users']).where(tables['users'].c.id==UUID(item['id']))).scalar_one()==0
    store.decide(admin,item['id'],dict(version=0,reason='<img src=x onerror=alert(1)>'),'reject')
    rejected=store.login('new.worker','fixture-pass-123','ip')['account']
    assert rejected['status']=='rejected' and not rejected['token']
    from registration_views import status_page
    html=status_page(rejected,'csrf')
    assert '<script>name</script>' not in html and '<img src=x' not in html
    assert '&lt;script&gt;name&lt;/script&gt;' in html


def test_approved_hq_is_not_automatically_an_approver_and_expired_tokens_fail(registration):
    store, client, _, tables = registration
    store.register(payload(),'ip'); admin=actor(store); item=store.requests(admin)['items'][0]
    store.decide(admin,item['id'],dict(version=0,site_code='brea',role='hq'),'approve')
    fresh=store.login('new.worker','fixture-pass-123','ip')['account']
    assert fresh['role']=='hq' and not fresh['can_approve']
    with pytest.raises(RegistrationError) as error:store.requests(fresh)
    assert error.value.status==403
    with store.engine.begin() as c:c.execute(update(tables['portal_access_tokens']).values(expires_at=NOW))
    assert client.get('/api/v1/sites',headers={'Authorization':'Bearer '+fresh['token']}).status_code==401


def test_duplicates_and_rate_limit(registration):
    store, _, _, _ = registration
    store.register(payload(),'ip')
    with pytest.raises(RegistrationError) as error:store.register(payload(),'ip')
    assert error.value.status==409
    for _ in range(8):
        with pytest.raises(RegistrationError):store.register(payload()|{'password_confirm':'mismatch'},'ip')
    with pytest.raises(RegistrationError) as error:store.register(payload('another'),'ip')
    assert error.value.status==429


@pytest.mark.parametrize('role,site',[('field','brea'),('hq','')])
def test_requested_role_and_site_survive_without_granting_permissions(registration,role,site):
    store,_,_,tables=registration
    store.register(payload()|{'requested_role':role,'requested_site':site},'role-ip')
    account=store.login('new.worker','fixture-pass-123','role-ip')['account']
    assert account['requested_role']==role and account['requested_site']==site
    assert account['status']=='pending' and account['role'] is None
    assert not account['can_approve'] and account['token']==''
    item=store.requests(actor(store))['items'][0]
    assert item['requested_role']==role and item['requested_site']==site
    store.decide(actor(store),item['id'],dict(version=0,site_code='brea',role=role),'approve')
    approved=store.requests(actor(store))['items'][0]
    assert approved['requested_role']==role and approved['requested_site']==site
    assert not store.login('new.worker','fixture-pass-123','role-ip')['account']['can_approve']


@pytest.mark.parametrize('changes',[
    {'requested_role':''},{'requested_role':'superuser'},{'requested_role':['hq']},
    {'requested_site':''},{'requested_site':'not-a-site'},{'role':'hq'},
])
def test_requested_role_and_site_are_validated_on_server(registration,changes):
    store,_,_,_=registration
    with pytest.raises(RegistrationError) as error:store.register(payload()|changes,'bad-role-ip')
    assert error.value.status==422


def test_hq_request_clears_irrelevant_site_and_legacy_request_remains_visible(registration):
    store,_,_,tables=registration
    store.register(payload()|{'requested_role':'hq','requested_site':'brea'},'hq-ip')
    assert store.requests(actor(store))['items'][0]['requested_site']==''
    with store.engine.begin() as c:
        c.execute(update(tables['portal_accounts']).where(tables['portal_accounts'].c.username=='new.worker')
            .values(requested_role=None,requested_site='Legacy free text / work'))
    legacy=store.requests(actor(store))['items'][0]
    assert legacy['requested_role'] is None and legacy['requested_site']=='Legacy free text / work'
    from registration_views import status_page
    assert 'Legacy free text / work' in status_page(store.login('new.worker','fixture-pass-123','hq-ip')['account'],'csrf')


def test_signup_uses_role_and_registered_site_selects_with_escaped_labels(registration):
    store,_,_,_=registration
    sites=store.signup_sites()
    assert any(s['code']=='brea' for s in sites)
    assert all('test' not in s['code'].lower() and set(s)=={'code','name'} for s in sites)
    from registration_views import signup_page
    html=signup_page(csrf='fixture-csrf',sites=sites+[{'code':'unsafe','name':'<script>label</script>'}])
    assert '<select name="requested_role"' in html and '<select name="requested_site"' in html
    assert '현장관리자' in html and '중앙관리자' in html
    assert 'value="field"' in html and 'value="hq"' in html
    assert '<script>label</script>' not in html and '&lt;script&gt;label&lt;/script&gt;' in html


def test_test_sites_and_sites_without_schedule_cannot_be_requested(registration):
    store,_,_,tables=registration
    test_site,empty_site=uuid4(),uuid4()
    with store.engine.begin() as c:
        c.execute(insert(tables['sites']),[
            {'id':test_site,'code':'qa-test-with-schedule','name':'Test site'},
            {'id':empty_site,'code':'new-empty-site','name':'No schedule yet'}])
        c.execute(insert(tables['schedules']).values(id=uuid4(),site_id=test_site,version='test'))
    codes={s['code'] for s in store.signup_sites()}
    for code in ['qa-test-with-schedule','new-empty-site']:
        assert code not in codes
        with pytest.raises(RegistrationError):store.register(payload()|{'requested_site':code},'excluded-site-ip')


def test_database_rejects_unknown_requested_role(registration):
    store,_,_,tables=registration
    store.register(payload(),'db-check-ip')
    with pytest.raises(IntegrityError):
        with store.engine.begin() as c:
            c.execute(update(tables['portal_accounts']).where(tables['portal_accounts'].c.username=='new.worker')
                .values(requested_role='superuser'))


@pytest.fixture
def registration_http(registration,tmp_path):
    store,api_client,ids,tables=registration
    source=BACKEND/'live_portal.py';tree=ast.parse(source.read_text(encoding='utf-8-sig'))
    nodes=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) or isinstance(n,ast.ClassDef) and n.name=='Handler']
    ns={'__name__':'registration_http_test'};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),ns)
    def request(method,path,**kwargs):
        response=api_client.request(method,path,headers={'Authorization':'Bearer '+kwargs['token']})
        return response.content,response.status_code
    ns.update(SITE='brea',ROOT='/api/v1/sites/brea/schedules/'+str(ids['schedule']),STATIC_ROOT=tmp_path,
        PUBLIC_ASSETS=set(),MAX_REQUEST_BYTES=25*1024*1024,request=request)
    server=ThreadingHTTPServer(('127.0.0.1',0),ns['Handler']);server.auth=store
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    with httpx.Client(base_url=base,follow_redirects=False) as client:yield client,store,base
    server.shutdown();server.server_close();thread.join(timeout=2)


def test_http_signup_status_hq_decision_csrf_and_fresh_login(registration_http):
    client,store,base=registration_http
    assert '가입 신청' in client.get('/login').text
    assert client.post('/signup',data=payload()).status_code==403
    page=client.get('/signup'); csrf=re.search(r'name="csrf" value="([^"]+)"',page.text)[1]
    response=client.post('/signup',headers={'Origin':base},data=payload()|{'csrf':csrf})
    assert response.status_code==303 and response.headers['location']=='/account-status'
    session=client.get('/session').json()
    assert session['status']=='pending' and 'token' not in session
    assert client.get('/fe/index.html?mode=aws').headers['location']=='/account-status'
    assert client.get('/gateway/field/api/v1/sites').status_code==403
    assert client.get('/api/account-requests').status_code==403
    assert client.post('/logout',headers={'Origin':base},data={'csrf':session['csrf']}).status_code==303
    client.post('/login',headers={'Origin':base},data={'username':'hq','password':'field-secret'})
    session=client.get('/session').json();assert session['can_approve']
    assert client.get('/account-requests').status_code==200
    item=client.get('/api/account-requests').json()['items'][0]
    url='/api/account-requests/'+item['id']+'/approve'
    values=dict(version=0,site_code='brea',role='field')
    assert client.post(url,json=values,headers={'Origin':base}).status_code==403
    assert client.post(url,json=values,headers={'Origin':base,'X-CSRF-Token':session['csrf']}).status_code==200
    client.post('/logout',headers={'Origin':base},data={'csrf':session['csrf']})
    assert client.post('/login',headers={'Origin':base},data={'username':'new.worker','password':'fixture-pass-123'}).status_code==303
    session=client.get('/session').json(); assert session['status']=='approved' and session['role']=='field'
    assert client.get('/gateway/field/api/v1/sites').status_code==200
    assert client.get('/api/account-requests').status_code==403
    assert client.get('/gateway/hq/api/v1/sites').status_code==403
