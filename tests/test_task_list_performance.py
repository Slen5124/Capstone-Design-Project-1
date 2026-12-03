from uuid import uuid4
from datetime import timedelta
from sqlalchemy import select,insert,event,update
from test_operating_project_api import api,submit


def test_batch_task_reads_match_existing_review_state_without_per_task_queries(api):
    client,ids,engine,tables,_=api
    assert submit(client,ids).status_code==201
    with engine.begin() as c:
        original=dict(c.execute(select(tables['schedule_tasks']).where(tables['schedule_tasks'].c.id==ids['task'])).mappings().one())
        for index in range(12):
            c.execute(insert(tables['schedule_tasks']).values(**{**original,'id':uuid4(),'source_task_id':f'perf-{index}','display_order':index+2}))
    service=client.app.state.project_service
    with engine.connect() as c:
        ctx=service.scope(c,'brea',{'user_id':str(ids['hq']),'organization_id':str(ids['hqorg'])},ids['schedule'],roles={'hq'})
        rows=[dict(r) for r in c.execute(select(tables['schedule_tasks']).where(tables['schedule_tasks'].c.schedule_id==ids['schedule'])).mappings()]
        expected=[service.task_data(c,{**ctx,'task':r}) for r in rows]
        calls=[]
        def count(*args):calls.append(1)
        event.listen(engine,'before_cursor_execute',count)
        try:
            scoped=service.task_read_context(c,ctx,rows)
            actual=[service.task_data(c,{**scoped,'task':r}) for r in rows]
        finally:event.remove(engine,'before_cursor_execute',count)
        assert actual==expected
        assert len(calls)<=8, len(calls)


def test_batch_reads_preserve_historical_daily_rejection_and_refresh_each_request(api):
    client,ids,engine,tables,_=api
    service=client.app.state.project_service;now=service.clock()
    observation=uuid4()
    with engine.begin() as c:
        c.execute(insert(tables['task_observations']).values(id=observation,site_id=ids['site'],
            schedule_id=ids['schedule'],task_id=ids['task'],daily_record_id=ids['daily'],
            target_key='wall',view_key='camera',revision=1,installed_ratio=.5,status='observed',created_at=now-timedelta(minutes=1)))
        c.execute(insert(tables['task_events']).values(id=uuid4(),site_id=ids['site'],schedule_id=ids['schedule'],
            task_id=None,actor_id=ids['hq'],event_type='workflow_state',occurred_at=now+timedelta(minutes=1),
            body='late rejection',details={'kind':'vision_daily_review','daily_record_id':str(ids['daily'])}))
    with engine.connect() as c:
        ctx=service.scope(c,'brea',{'user_id':str(ids['hq']),'organization_id':str(ids['hqorg'])},ids['schedule'],roles={'hq'})
        task=dict(c.execute(select(tables['schedule_tasks']).where(tables['schedule_tasks'].c.id==ids['task'])).mappings().one())
        for cutoff,rejected in [(now,False),(now+timedelta(minutes=2),True)]:
            historical={**ctx,'_as_of':cutoff,'task':task}
            legacy=service.task_data(c,historical)
            batched=service.task_data(c,{**service.task_read_context(c,historical,[task]),'task':task})
            assert batched==legacy
            assert batched['observations'][0]['photo_file_id']==ids['photo']
            assert batched['observations'][0]['review_state']==('rejected' if rejected else 'not_reviewed')


def test_many_tasks_with_evidence_batch_attachment_metadata_without_losing_scope(api):
    client,ids,engine,tables,_=api
    service=client.app.state.project_service
    with engine.begin() as c:
        original=dict(c.execute(select(tables['schedule_tasks'])).mappings().one())
        for index in range(40):
            task_id=ids['task'] if index==0 else uuid4()
            if index:
                c.execute(insert(tables['schedule_tasks']).values(**{**original,'id':task_id,'source_task_id':f'evidence-{index}','display_order':index+1}))
            event_id=uuid4()
            c.execute(insert(tables['task_events']).values(id=event_id,site_id=ids['site'],schedule_id=ids['schedule'],task_id=task_id,actor_id=ids['field'],event_type='submission',occurred_at=service.clock(),details={'attempt':1,'progress_percent':50}))
            c.execute(insert(tables['task_event_files']).values(site_id=ids['site'],event_id=event_id,file_id=ids['photo'],sort_order=0))
    with engine.connect() as c:
        ctx=service.scope(c,'brea',{'user_id':str(ids['hq']),'organization_id':str(ids['hqorg'])},ids['schedule'],roles={'hq'})
        tasks=[dict(r) for r in c.execute(select(tables['schedule_tasks'])).mappings()]
        expected=[service.task_data(c,{**ctx,'task':r}) for r in tasks]
        calls=[]
        def count(*args):calls.append(1)
        event.listen(engine,'before_cursor_execute',count)
        try:
            batch=service.task_read_context(c,ctx,tasks)
            actual=[service.task_data(c,{**batch,'task':r}) for r in tasks]
        finally:event.remove(engine,'before_cursor_execute',count)
        assert actual==expected
        assert all(len(row['latest_submission']['files'])==1 for row in actual)
        assert len(calls)<=6, f'Per-task evidence queries returned: {len(calls)}'


def test_attachment_batch_preserves_visibility_checks_and_refreshes_new_requests(api):
    import pytest
    from fastapi import HTTPException
    client,ids,engine,tables,_=api
    assert submit(client,ids).status_code==201
    service=client.app.state.project_service
    with engine.begin() as c:
        c.execute(update(tables['files']).where(tables['files'].c.id==ids['photo']).values(visibility='internal'))
    with engine.connect() as c:
        ctx=service.scope(c,'brea',{'user_id':str(ids['viewer']),'organization_id':str(ids['fieldorg'])},ids['schedule'],roles={'viewer'})
        task=dict(c.execute(select(tables['schedule_tasks'])).mappings().one())
        batch=service.task_read_context(c,ctx,[task])
        with pytest.raises(HTTPException) as denied:
            service.task_data(c,{**batch,'task':task})
        assert denied.value.status_code==403
    with engine.begin() as c:
        c.execute(update(tables['files']).where(tables['files'].c.id==ids['photo']).values(visibility='site'))
    with engine.connect() as c:
        batch=service.task_read_context(c,ctx,[task])
        assert service.task_data(c,{**batch,'task':task})['latest_submission']['files'][0]['id']==ids['photo']
