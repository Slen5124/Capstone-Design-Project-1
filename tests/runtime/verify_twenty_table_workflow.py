"""Run with the service account on the restored verification DB."""
from datetime import datetime, timedelta, timezone
import json
import importlib.util
from pathlib import Path
import sys
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import MetaData, Table, create_engine, insert, select, text, update
from sqlalchemy.exc import IntegrityError


def run(database_url, extension_path):
    spec = importlib.util.spec_from_file_location('schedule_extensions', extension_path)
    extensions = importlib.util.module_from_spec(spec)
    sys.modules['schedule_extensions'] = extensions
    spec.loader.exec_module(extensions)
    from execution_state import state_query, insert_state, update_state
    engine = create_engine(database_url)
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text('SET LOCAL ROLE alo_app'))
            tables = extensions._resolve(connection, {})
            sites = Table('sites', MetaData(), autoload_with=connection, resolve_fks=False)
            projects = state_query('workflow_projects')
            project = dict(connection.execute(select(projects)).mappings().first())
            site = dict(connection.execute(select(sites).where(sites.c.code == project['site_code'])).mappings().one())
            tasks = tables['schedule_tasks']
            task = dict(connection.execute(select(tasks).where(tasks.c.schedule_id == extensions._uuid(project['schedule_id']))
                        .order_by(tasks.c.display_order)).mappings().first())
            organization_ids = [connection.execute(text('INSERT INTO organizations(name) VALUES (:name) RETURNING id'),
                                {'name': name}).scalar_one() for name in ['DB20 field fixture', 'DB20 HQ fixture']]
            actors = [connection.execute(text('INSERT INTO users(auth_subject,display_name) VALUES (:subject,:name) RETURNING id'),
                      {'subject': str(uuid4()), 'name': name}).scalar_one() for name in ['Field fixture', 'HQ fixture']]
            for actor, organization, role in zip(actors, organization_ids, ['field', 'hq']):
                connection.execute(text('INSERT INTO site_memberships(site_id,user_id,organization_id,role) VALUES (:site,:actor,:org,:role)'),
                                   {'site': site['id'], 'actor': actor, 'org': organization, 'role': role})
            week = max(2, (task['start'] - extensions._date(project['project_start'])).days // 7 + 1)
            request_id = uuid4()
            payload = {'request_id': str(request_id), 'task_id': str(task['id']), 'recipient_org_id': str(organization_ids[1]),
                       'proposed_finish': (task['finish'] + timedelta(days=7)).isoformat(), 'reason': 'Fixture extension reason',
                       'expected_start': task['start'].isoformat(), 'expected_finish': task['finish'].isoformat()}
            extensions.create_extension(connection, tables, site, project, week, actors[0], payload)
            assert extensions.create_extension(connection, tables, site, project, week, actors[0], payload)['idempotent']
            try:
                extensions.decide_extension(connection, tables, site, project, week, request_id, actors[0], {'outcome': 'accepted'})
            except HTTPException as error:
                assert error.status_code == 403
            else:
                raise AssertionError('Request sender could decide the request')
            extensions.decide_extension(connection, tables, site, project, week, request_id, actors[1], {'outcome': 'accepted'})
            extensions.apply_extension(connection, tables, site, project, week, request_id, actors[1])
            assert extensions.apply_extension(connection, tables, site, project, week, request_id, actors[1])['idempotent']
            changed = connection.execute(select(tasks).where(tasks.c.id == task['id'])).mappings().one()
            assert changed['start'] == task['start'] and changed['finish'] == task['finish']
            assert changed['effective_finish'] == task['finish'] + timedelta(days=7)
            previous = extensions.effective_tasks(connection, tables, site, project, week - 1, [task])[0]
            preview = extensions.effective_tasks(connection, tables, site, project, week + 1, [task], known_through_week=week - 1)[0]
            current = extensions.effective_tasks(connection, tables, site, project, week, [task])[0]
            assert previous['finish'] == task['finish'] and preview['finish'] == task['finish']
            assert current['finish'] == task['finish'] + timedelta(days=7)
            cycle = state_query('workflow_cycles')
            batches = state_query('workflow_vision_batches')
            stamp = datetime.now(timezone.utc).isoformat()
            key, batch = 'db20-fixture-' + str(uuid4()), str(uuid4())
            insert_state(connection, 'workflow_cycles', dict(key=key, site_code=site['code'], schedule_id=project['schedule_id'],
                               week=week, batch_id=None, status='awaiting_vision', updated_at=stamp))
            insert_state(connection, 'workflow_vision_batches', dict(id=batch, cycle_key=key, status='processing', results=[],
                               digest=None, created_at=stamp, updated_at=stamp))
            update_state(connection, 'workflow_vision_batches', batch, dict(status='completed', results=[{'ok': True}]))
            assert connection.execute(select(batches.c.results).where(batches.c.id == batch)).scalar_one() == [{'ok': True}]
            attachments = state_query('workflow_manager_evidence')
            snapshots = state_query('workflow_report_snapshots')
            deliveries = state_query('workflow_vision_deliveries')
            evidence_id, snapshot_id = str(uuid4()), str(uuid4())
            insert_state(connection, 'workflow_manager_evidence', dict(id=evidence_id, cycle_key=key, task_id=str(task['id']),
                               payload={'test': True}, created_at=stamp))
            insert_state(connection, 'workflow_report_snapshots', dict(id=snapshot_id, cycle_key=key, material_digest='fixture', status='draft',
                               payload={'test': True}, report_file_id=None, created_at=stamp))
            update_state(connection, 'workflow_report_snapshots', snapshot_id, dict(status='completed', report_file_id='fixture-file'))
            insert_state(connection, 'workflow_vision_deliveries', dict(batch_id=batch, cycle_key=key, revision=1,
                               result_file_id='fixture-file', payload_digest='fixture', skipped=[], created_at=stamp))
            assert connection.execute(select(attachments.c.payload).where(attachments.c.id == evidence_id)).scalar_one() == {'test': True}
            assert connection.execute(select(snapshots.c.report_file_id).where(snapshots.c.id == snapshot_id)).scalar_one() == 'fixture-file'
            assert connection.execute(select(deliveries.c.skipped).where(deliveries.c.batch_id == batch)).scalar_one() == []
            early_snapshot = str(uuid4())
            insert_state(connection, 'workflow_report_snapshots', dict(id=early_snapshot,
                               cycle_key=f"{site['code']}:{project['schedule_id']}:1000", material_digest='fixture',
                               status='draft', payload={'test': 'before-cycle'}, created_at=stamp))
            assert connection.execute(select(snapshots.c.payload).where(snapshots.c.id == early_snapshot)).scalar_one() == {'test': 'before-cycle'}
            with connection.begin_nested() as savepoint:
                try:
                    insert_state(connection, 'workflow_vision_batches', dict(id=batch, cycle_key=key, status='completed', results=[],
                                       created_at=stamp, updated_at=stamp))
                except IntegrityError:
                    savepoint.rollback()
                else:
                    raise AssertionError('Duplicate workflow identity was accepted')
            print('PASS: canonical extension create/decide/apply/retry, recipient authorization, original dates, all seven execution-state kinds and JSON/duplicate handling')
        finally:
            transaction.rollback()
    # Exercise the deployed route code against the view-free clone after fixture rollback.
    from fastapi import FastAPI
    import socket, threading, time, urllib.request, urllib.error
    import uvicorn
    from backend_workflow import create_router
    tokens = {name: str(uuid4()) for name in ['manager', 'vision', 'hq']}
    metadata = MetaData()
    with engine.connect() as connection:
        metadata.reflect(bind=connection, views=False)
        assert len(metadata.tables) == 20
    app = FastAPI()
    app.include_router(create_router(engine, lambda: metadata.tables, tokens=tokens))
    listener = socket.socket()
    listener.bind(('localhost', 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='localhost', port=port, log_level='error'))
    worker = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started, 'HTTP regression server did not start'
        def request(path, payload=None):
            data = None if payload is None else json.dumps(payload).encode()
            req = urllib.request.Request('http://localhost:' + str(port) + path, data=data,
                headers={'Authorization': 'Bearer ' + tokens['manager'], 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=15) as response:
                return json.load(response)
        project = request('/workflow/projects')[0]
        prefix = '/workflow/sites/' + project['site_code'] + '/weeks/7'
        material = request(prefix + '/checklist')
        request(prefix + '/extensions')
        if not material['ready_for_final']:
            try:
                request(prefix + '/snapshots', {'expected_digest': material['material_digest'], 'final': True})
            except urllib.error.HTTPError as error:
                assert error.code == 409
            else:
                raise AssertionError('Final report accepted incomplete evidence')
        snapshot = request(prefix + '/snapshots', {'expected_digest': material['material_digest'], 'final': False})
        assert snapshot['snapshot_id']
    finally:
        server.should_exit = True
        worker.join(timeout=10)
        listener.close()
    print('PASS: project, checklist, extension and snapshot HTTP routes without SQL views')
    engine.dispose()


if __name__ == '__main__':
    run(sys.argv[1], Path(sys.argv[2]))
