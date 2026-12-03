"""Real HTTP login/cookie/gateway tests without production secrets or DB writes."""
import ast,json,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
import pytest,httpx
from test_portal_auth import portal_auth,account_record,write_store

SOURCE=Path(__file__).resolve().parents[2]/'src/portal/live_portal.py'

@pytest.fixture
def portal(tmp_path):
    (tmp_path/'assets').mkdir()
    (tmp_path/'assets/fonts').mkdir()
    (tmp_path/'assets/report-source.pdf').write_bytes(b'%PDF private source fixture')
    (tmp_path/'assets/demo-data.js').write_text('window.privateExample="other-site";')
    (tmp_path/'assets/fonts/PretendardVariable.woff2').write_bytes(b'wOF2 local font fixture')
    (tmp_path/'assets/fonts/LICENSE').write_text('SIL OPEN FONT LICENSE Version 1.1')
    (tmp_path/'fonts.css').write_text('@font-face{font-family:Pretendard}')
    (tmp_path/'brand-motion.css').write_text('.brand-motion{opacity:1}')
    (tmp_path/'brand-motion.js').write_text('window.brandMotion=true;')
    (tmp_path/'private.json').write_bytes(b'private configuration fixture')
    tree=ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
    imports=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))]
    handler=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Handler')
    ns={'__name__':'portal_test'}
    exec(compile(ast.Module(body=imports+[handler],type_ignores=[]),str(SOURCE),'exec'),ns)
    calls=[]
    def request(method,path,**kwargs):
        calls.append((method,path,kwargs))
        return json.dumps({'ok':True}).encode(),200
    ns.update(SITE='brea',ROOT='/api/v1/sites/brea/schedules/00000000-0000-0000-0000-000000000000',
              STATIC_ROOT=tmp_path,PUBLIC_ASSETS={'aws-index.html'},MAX_REQUEST_BYTES=25*1024*1024,request=request)
    asset_updates=[n for n in tree.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                   and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='update'
                   and isinstance(n.value.func.value,ast.Name) and n.value.func.value.id=='PUBLIC_ASSETS']
    exec(compile(ast.Module(body=asset_updates,type_ignores=[]),str(SOURCE),'exec'),ns)
    store=portal_auth.AuthStore.load(write_store(tmp_path,account_record('brea.manager',role='field'),account_record('central.admin',role='hq')))
    server=ThreadingHTTPServer(('127.0.0.1',0),ns['Handler']);server.auth=store
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    with httpx.Client(base_url=base,follow_redirects=False) as client:
        yield client,calls,base
    server.shutdown();server.server_close();thread.join(timeout=2)

def test_login_session_token_is_hidden_roles_are_enforced_and_logout_revokes(portal):
    client,calls,base=portal
    assert client.get('/session').status_code==401
    assert client.get('/gateway/hq/api/v1/sites').status_code==401
    assert client.post('/login',data={'username':'brea.manager','password':'field-secret'}).status_code==401
    response=client.post('/login',headers={'Origin':base},data={'username':'brea.manager','password':'field-secret'})
    assert response.status_code==303
    assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=Strict' in response.headers['set-cookie']
    session=client.get('/session').json()
    assert session['site_code']=='brea' and session['role']=='field'
    assert 'server-only' not in json.dumps(session)
    assert client.get('/gateway/hq/api/v1/sites').status_code==403
    assert client.get('/gateway/field/api/v1/sites').status_code==200
    assert client.get('/fe/assets/report-source.pdf').status_code==404
    assert client.get('/fe/assets/demo-data.js').status_code==404
    assert calls[-1][2]['token']=='server-only-project-token-brea.manager'
    path='/gateway/field/api/v1/sites/brea/files'
    assert client.post(path,content=b'xx').status_code==403
    assert client.post(path,content=b'xx',headers={'Origin':base,'X-CSRF-Token':session['csrf']}).status_code==200
    assert client.post('/logout',headers={'Origin':base},data={'csrf':'wrong'}).status_code==403
    assert client.post('/logout',headers={'Origin':base},data={'csrf':session['csrf']}).status_code==303
    assert client.get('/session').status_code==401
    assert client.get('/material?week=6').status_code==410

def test_sessions_cannot_reuse_another_users_csrf(portal):
    client,calls,base=portal
    client.post('/login',headers={'Origin':base},data={'username':'brea.manager','password':'field-secret'})
    old=client.get('/session').json()['csrf']
    client.post('/login',headers={'Origin':base},data={'username':'central.admin','password':'field-secret'})
    session=client.get('/session').json()
    assert session['role']=='hq' and old!=session['csrf']
    path='/gateway/hq/api/v1/sites/brea/daily-records/00000000-0000-0000-0000-000000000001/reviews'
    assert client.post(path,json={},headers={'Origin':base,'X-CSRF-Token':old}).status_code==403
    assert client.post(path,json={},headers={'Origin':base,'X-CSRF-Token':session['csrf']}).status_code==200


def test_new_store_gateway_is_hq_and_csrf_only(portal):
    client,calls,base=portal
    client.post('/login',headers={'Origin':base},data={'username':'brea.manager','password':'field-secret'})
    session=client.get('/session').json()
    assert client.post('/gateway/field/api/v1/sites',json={},headers={'Origin':base,'X-CSRF-Token':session['csrf']}).status_code==403
    client.post('/login',headers={'Origin':base},data={'username':'central.admin','password':'field-secret'})
    session=client.get('/session').json()
    assert client.post('/gateway/hq/api/v1/sites',json={},headers={'Origin':base}).status_code==403
    assert client.post('/gateway/hq/api/v1/sites',json={},headers={'Origin':base,'X-CSRF-Token':session['csrf']}).status_code==200
    assert calls[-1][0:2]==('POST','/api/v1/sites')


@pytest.mark.parametrize('path,mime,body',[
    ('/brand/fonts.css','text/css',b'@font-face'),
    ('/brand/PretendardVariable.woff2','font/woff2',b'wOF2'),
    ('/brand/LICENSE','text/plain',b'SIL OPEN FONT LICENSE'),
    ('/brand/brand-motion.css','text/css',b'.brand-motion'),
    ('/brand/brand-motion.js','text/javascript',b'window.brandMotion'),
])
def test_login_brand_assets_are_public_and_revalidate_without_business_access(portal,path,mime,body):
    client,calls,_=portal
    assert client.get('/session').status_code==401
    response=client.get(path)
    assert response.status_code==200
    assert response.headers['content-type'].startswith(mime)
    assert body in response.content
    assert response.headers['x-content-type-options']=='nosniff'
    cached=client.get(path,headers={'If-None-Match':response.headers['etag']})
    assert cached.status_code==304 and cached.content==b''
    assert client.get('/gateway/hq/api/v1/sites').status_code==401
    assert calls==[]


@pytest.mark.parametrize('path',[
    '/brand/', '/brand/private.json', '/brand/LICENSE.txt', '/brand/assets/demo-data.js',
    '/brand/assets/report-source.pdf', '/brand/fonts.css/../private.json',
    '/brand/%2e%2e/private.json', '/brand/%2e%2e/assets/report-source.pdf',
    '/brand/%50retendardVariable.woff2', '/brand/brand-motion.js/anything',
])
def test_public_brand_assets_do_not_open_directories_private_files_or_traversal(portal,path):
    client,calls,_=portal
    response=client.get(path)
    assert response.status_code==404
    assert b'private configuration fixture' not in response.content
    assert b'private source fixture' not in response.content
    assert calls==[]


def test_authenticated_frontend_can_load_pretendard_but_private_assets_stay_denied(portal):
    client,_,base=portal
    assert client.get('/fe/assets/fonts/PretendardVariable.woff2').headers['location']=='/login'
    client.post('/login',headers={'Origin':base},data={'username':'central.admin','password':'field-secret'})
    response=client.get('/fe/assets/fonts/PretendardVariable.woff2')
    assert response.status_code==200 and response.content==b'wOF2 local font fixture'
    assert client.get('/fe/private.json').status_code==404
    assert client.get('/fe/assets/report-source.pdf').status_code==404


def test_missing_public_brand_asset_is_not_a_server_error(portal,tmp_path):
    client,_,_=portal
    (tmp_path/'brand-motion.js').unlink()
    assert client.get('/brand/brand-motion.js').status_code==404


def test_page_policy_and_static_html_transfer(portal,tmp_path):
    client,_,base=portal
    page=client.get('/login')
    assert "frame-ancestors 'none'" in page.headers.get('Content-Security-Policy','')
    assert page.headers['Referrer-Policy']=='same-origin'
    assert 'content-encoding' not in page.headers
    shell=b'<html><body>'+b'field task '*600+b'</body></html>'
    (tmp_path/'aws-index.html').write_bytes(shell)
    client.post('/login',headers={'Origin':base},data={'username':'central.admin','password':'field-secret'})
    for accept,compressed in [('gzip',True),('gzip;q=0, identity',False),('identity',False)]:
        result=client.get('/fe/index.html?mode=aws',headers={'Accept-Encoding':accept})
        assert result.content==shell and result.headers['cache-control']=='no-store'
        assert (result.headers.get('content-encoding')=='gzip')==compressed
        assert result.headers['vary']=='Accept-Encoding'
    assert client.get('/session').headers.get('content-encoding') is None
