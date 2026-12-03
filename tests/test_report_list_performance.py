from uuid import uuid4
from sqlalchemy import event
from test_operating_project_api import api,base,headers


def test_report_revisions_share_current_period_read_without_mixing_weeks(api):
    client,ids,engine,_,_=api
    for week in ['2025-02-17']*8+['2025-02-24']:
        response=client.post(base(ids)+'/reports',json={'id':str(uuid4()),'week_start':week},headers=headers('hq'))
        assert response.status_code==201,response.text
    queries=[]
    def count(*args):queries.append(1)
    event.listen(engine,'before_cursor_execute',count)
    try:response=client.get(base(ids)+'/reports',headers=headers('hq'))
    finally:event.remove(engine,'before_cursor_execute',count)
    assert response.status_code==200,response.text
    items=response.json()['items']
    assert len(items)==9
    assert all(item['stale'] is False for item in items)
    assert len(queries)<=60,len(queries)
