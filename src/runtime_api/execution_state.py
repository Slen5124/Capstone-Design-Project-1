"""Read and write system execution state in the canonical task_events table."""
from datetime import date, datetime
import hashlib
import json
from uuid import UUID

from sqlalchemy import Column, Date, Integer, JSON, MetaData, String, Table, cast, insert, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID


metadata = MetaData()
events = Table('task_events', metadata,
    Column('id', PGUUID(as_uuid=True)), Column('site_id', PGUUID(as_uuid=True)),
    Column('schedule_id', PGUUID(as_uuid=True)), Column('event_type', String),
    Column('occurred_at'), Column('details', JSONB))

# Keys tag existing JSON records. They are not database table or view names.
FORMATS = {
    'workflow_projects': {
        'key': 'site_code',
        'fields': {'site_code': String, 'schedule_id': String, 'schedule_version': String,
                   'project_start': String, 'timezone': String}, 'optional': set()},
    'workflow_cycles': {
        'key': 'key',
        'fields': {'key': String, 'site_code': String, 'schedule_id': String, 'week': Integer,
                   'batch_id': String, 'status': String, 'updated_at': String}, 'optional': {'batch_id'}},
    'workflow_vision_batches': {
        'key': 'id',
        'fields': {'id': String, 'cycle_key': String, 'status': String, 'results': JSON,
                   'digest': String, 'created_at': String, 'updated_at': String}, 'optional': {'digest'}},
    'workflow_manager_evidence': {
        'key': 'id',
        'fields': {'id': String, 'cycle_key': String, 'task_id': String, 'payload': JSON,
                   'created_at': String}, 'optional': set()},
    'workflow_report_snapshots': {
        'key': 'id',
        'fields': {'id': String, 'cycle_key': String, 'material_digest': String, 'status': String,
                   'payload': JSON, 'report_file_id': String, 'created_at': String}, 'optional': {'report_file_id'}},
    'workflow_vision_deliveries': {
        'key': 'batch_id',
        'fields': {'batch_id': String, 'cycle_key': String, 'revision': Integer, 'result_file_id': String,
                   'payload_digest': String, 'skipped': JSON, 'created_at': String}, 'optional': set()},
    'workflow_extension_context': {
        'key': 'request_id',
        'fields': {'request_id': String, 'site_code': String, 'schedule_id': String, 'task_id': String,
                   'requested_week': Integer, 'applies_from_week': Integer, 'baseline_start': Date,
                   'baseline_end': Date, 'baseline_digest': String, 'created_at': String}, 'optional': set()},
}


def state_query(kind):
    fields = FORMATS[kind]['fields']
    expressions = []
    for name, data_type in fields.items():
        value = events.c.details['row'][name]
        expressions.append(cast(value if data_type is JSON else value.astext, data_type).label(name))
    return select(*expressions).where(
        events.c.event_type == 'workflow_state', events.c.details['relation'].astext == kind
    ).subquery(kind.removeprefix('workflow_'))


def _encode(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError('Unsupported execution-state value')


def _payload(kind, row):
    definition = FORMATS[kind]
    if row.keys() - definition['fields'].keys():
        raise ValueError('Unknown execution-state field')
    for name in definition['fields'].keys() - definition['optional']:
        if row.get(name) is None:
            raise ValueError('Missing execution-state field: ' + name)
    key = row[definition['key']]
    if not isinstance(key, str) or not key.strip():
        raise ValueError('Execution-state identity is required')
    payload = json.loads(json.dumps(row, default=_encode, allow_nan=False))
    for name, value in payload.items():
        data_type = definition['fields'][name]
        if value is None:
            continue
        if data_type is Integer and type(value) is not int:
            raise ValueError('Execution-state integer required: ' + name)
        if data_type is String and not isinstance(value, str):
            raise ValueError('Execution-state text required: ' + name)
        if data_type is Date and date.fromisoformat(value).isoformat() != value:
            raise ValueError('Execution-state date required: ' + name)
    return payload


def _scope(connection, kind, row):
    if kind in {'workflow_projects', 'workflow_cycles', 'workflow_extension_context'}:
        code, schedule_id = row['site_code'], row['schedule_id']
    else:
        cycles = state_query('workflow_cycles')
        cycle = connection.execute(select(cycles).where(cycles.c.key == row['cycle_key'])).mappings().first()
        if cycle:
            code, schedule_id = cycle['site_code'], cycle['schedule_id']
        else:
            parts = row['cycle_key'].split(':')
            if len(parts) != 3 or not parts[2].isdigit() or int(parts[2]) < 1:
                raise ValueError('Invalid execution cycle identity')
            code, schedule_id = parts[:2]
    scope = connection.execute(text(
        'SELECT s.id AS site_id, sc.id AS schedule_id FROM sites s '
        'JOIN schedules sc ON sc.site_id=s.id WHERE s.code=:code AND sc.id::text=:schedule'
    ), {'code': code, 'schedule': schedule_id}).mappings().one()
    if kind in {'workflow_manager_evidence', 'workflow_extension_context'}:
        task = connection.execute(text('SELECT id FROM schedule_tasks WHERE id::text=:task AND schedule_id=:schedule'),
                                  {'task': row['task_id'], 'schedule': scope['schedule_id']}).first()
        if not task:
            raise ValueError('Evidence task is outside its project')
    if kind == 'workflow_extension_context':
        request = connection.execute(text(
            'SELECT id FROM change_requests WHERE id::text=:request AND site_id=:site '
            'AND schedule_id=:schedule AND task_id::text=:task'
        ), {'request': row['request_id'], 'site': scope['site_id'],
            'schedule': scope['schedule_id'], 'task': row['task_id']}).first()
        if not request:
            raise ValueError('Extension context does not match its canonical request')
    return scope


def _identity(kind, key):
    # Preserve record IDs assigned by 005; this hash is an identifier, not a security check.
    return UUID(hashlib.md5((kind + ':' + key).encode()).hexdigest())


def insert_state(connection, kind, row):
    payload = _payload(kind, row)
    key = payload[FORMATS[kind]['key']]
    scope = _scope(connection, kind, payload)
    connection.execute(insert(events).values(
        id=_identity(kind, key), site_id=scope['site_id'], schedule_id=scope['schedule_id'],
        event_type='workflow_state', details={'relation': kind, 'key': key, 'row': payload}))


def update_state(connection, kind, key, changes):
    condition = (events.c.id == _identity(kind, key), events.c.event_type == 'workflow_state',
                 events.c.details['relation'].astext == kind, events.c.details['key'].astext == key)
    stored = connection.execute(select(events).where(*condition).with_for_update()).mappings().one()
    payload = _payload(kind, {**stored['details']['row'], **changes})
    if payload[FORMATS[kind]['key']] != key:
        raise ValueError('Execution-state identity is immutable')
    scope = _scope(connection, kind, payload)
    if (scope['site_id'], scope['schedule_id']) != (stored['site_id'], stored['schedule_id']):
        raise ValueError('Execution-state scope is immutable')
    connection.execute(update(events).where(*condition).values(
        details={'relation': kind, 'key': key, 'row': payload}, occurred_at=text('now()')))
