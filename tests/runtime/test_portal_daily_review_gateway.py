"""Execute the deployed portal gateway method without importing its secrets."""
import ast
from pathlib import Path
import re
import secrets
from types import SimpleNamespace
from urllib.parse import urlparse
from uuid import uuid4

SOURCE = Path(__file__).resolve().parents[2]/'src/portal/live_portal.py'


def gateway(role='hq',csrf=True,backend_status=201,path_override=None):
    tree=ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
    method=next(node for cls in tree.body if isinstance(cls,ast.ClassDef)
                for node in cls.body if isinstance(node,ast.FunctionDef) and node.name=='gateway')
    calls=[]
    def request(verb,path,**kwargs):
        calls.append((verb,path,kwargs))
        return b'{}',backend_status
    scope={'re':re,'secrets':secrets,'urlparse':urlparse,'SITE':'test-site','ROOT':'/api/v1/sites/test-site/schedules/'+str(uuid4()),
           'MAX_REQUEST_BYTES':20*1024*1024,'request':request}
    exec(compile(ast.Module(body=[method],type_ignores=[]),str(SOURCE),'exec'),scope)
    path=path_override or '/api/v1/sites/brea/daily-records/'+str(uuid4())+'/reviews'
    handler=SimpleNamespace(path='/gateway/'+role+path,command='POST',
        account={'role':role,'token':'server-only-test-token'},session={'csrf':'test-csrf'},
        server=SimpleNamespace(csrf='test-csrf'),headers={'Content-Length':'2','Content-Type':'application/json',
            'X-CSRF-Token':'test-csrf' if csrf else 'wrong'},
        json=lambda data,status:(data,status),send=lambda data,status,mime:(data,status),read_body=lambda n:b'{}')
    return scope['gateway'](handler),calls,path


def test_hq_daily_review_reaches_membership_enforcing_api():
    response,calls,path=gateway()
    assert response[1]==201
    assert calls[0][:2]==('POST',path)
    assert calls[0][2]['role']=='hq'
    response,calls,_=gateway(backend_status=403)
    assert response[1]==403 and len(calls)==1


def test_daily_review_gateway_still_requires_hq_and_csrf():
    for role,csrf in [('field',True),('hq',False)]:
        response,calls,_=gateway(role=role,csrf=csrf)
        assert response[1]==403 and calls==[]


def test_report_creation_uses_selected_site_and_schedule_with_hq_and_csrf():
    path='/api/v1/sites/las-vegas/schedules/'+str(uuid4())+'/reports'
    response,calls,_=gateway(path_override=path)
    assert response[1]==201 and calls[0][:2]==('POST',path)
    for role,csrf in [('field',True),('hq',False)]:
        response,calls,_=gateway(role=role,csrf=csrf,path_override=path)
        assert response[1]==403 and calls==[]


def test_retired_test_mutations_set_response_state_and_never_reach_backend():
    tree=ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
    method=next(n for cls in tree.body if isinstance(cls,ast.ClassDef)
                for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='do_POST')
    scope={}
    exec(compile(ast.Module(body=[method],type_ignores=[]),str(SOURCE),'exec'),scope)
    for path in ['/submit','/create']:
        handler=SimpleNamespace(path=path)
        def reply(data,status):
            assert handler.body_read is False
            return status
        handler.json=reply
        assert scope['do_POST'](handler)==410


def test_field_submission_and_hq_review_keep_selected_site_and_schedule():
    root='/api/v1/sites/las-vegas/schedules/'+str(uuid4())+'/tasks/'+str(uuid4())
    for role,path in [('field','/api/v1/sites/las-vegas/files'),('field',root+'/submissions'),('hq',root+'/reviews')]:
        response,calls,_=gateway(role=role,path_override=path)
        assert response[1]==201 and calls[0][:2]==('POST',path)
        response,calls,_=gateway(role=role,csrf=False,path_override=path)
        assert response[1]==403 and calls==[]
    response,calls,_=gateway(role='field',path_override=root+'/reviews')
    assert response[1]==403 and calls==[]
    response,calls,_=gateway(role='field',backend_status=403,path_override=root+'/submissions')
    assert response[1]==403 and len(calls)==1
