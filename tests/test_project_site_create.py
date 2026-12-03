"""New stores persist with an explicit creator HQ membership, no invented schedule."""
from uuid import uuid4
import pytest
from sqlalchemy import select, func
from test_operating_project_api import api, headers

def new_store(**values):
    return dict(id=str(uuid4()),name='새 서울 매장',country='대한민국',city='서울',timezone='Asia/Seoul',
        latitude=37.52,longitude=127.03,camera_url='https://app.oxblue.com/example',**values)

def test_create_retry_persists_only_one_hq_membership_and_no_schedule(api):
    client,ids,engine,tables,_=api
    body=new_store(code='seoul-test')
    response=client.post('/api/v1/sites',headers=headers('hq'),json=body)
    assert response.status_code==201,response.text
    assert response.json()['code']=='seoul-test'
    assert client.post('/api/v1/sites',headers=headers('hq'),json=body).status_code==200
    assert client.post('/api/v1/sites',headers=headers('hq'),json=body|{'name':'다른 이름'}).status_code==409
    assert client.post('/api/v1/sites',headers=headers('hq'),json=body|{'id':str(uuid4())}).status_code==409
    assert 'seoul-test' in [s['code'] for s in client.get('/api/v1/sites',headers=headers('hq')).json()]
    assert client.get('/api/v1/sites/seoul-test/schedules',headers=headers('hq')).json()==[]
    assert client.get('/api/v1/sites/seoul-test/schedules',headers=headers('field')).status_code==403
    with engine.connect() as c:
        members=c.execute(select(tables['site_memberships']).where(tables['site_memberships'].c.site_id==__import__('uuid').UUID(body['id']))).mappings().all()
        assert len(members)==1 and members[0]['role']=='hq' and members[0]['user_id']==ids['hq']

@pytest.mark.parametrize('role',['field','viewer','vision','agent'])
def test_non_hq_cannot_create_a_store(api,role):
    client,_,_,_,_=api
    assert client.post('/api/v1/sites',headers=headers(role),json=new_store()).status_code==403

@pytest.mark.parametrize('change',[{'timezone':'Mars/Base'},{'latitude':91.0},{'longitude':181.0},
    {'camera_url':'javascript:alert(1)'},{'camera_url':'https://user:secret@example.com'},
    {'code':'../escape'},{'organization_id':str(uuid4())},{'role':'hq'}])
def test_invalid_store_input_never_writes(api,change):
    client,_,engine,tables,_=api
    assert client.post('/api/v1/sites',headers=headers('hq'),json=new_store()|change).status_code==422
    with engine.connect() as c:assert c.execute(select(func.count()).select_from(tables['sites'])).scalar_one()==2

@pytest.mark.parametrize('lat,lon,zone',[(33.92,-117.90,'America/Los_Angeles'),(40.44,-79.99,'America/New_York'),(37.56,126.97,'Asia/Seoul'),(51.5,-0.12,'Europe/London'),(-33.87,151.20,'Australia/Sydney')])
def test_hq_coordinate_timezone_lookup(api,lat,lon,zone):
    c,*_=api
    response=c.get('/api/v1/site-timezone',headers=headers('hq'),params={'latitude':lat,'longitude':lon})
    assert response.status_code==200,response.text
    assert response.json()['timezone']==zone
    assert c.get('/api/v1/site-timezone',headers=headers('field'),params={'latitude':lat,'longitude':lon}).status_code==403
    assert c.get('/api/v1/site-timezone',headers=headers('hq'),params={'latitude':91,'longitude':lon}).status_code==422
