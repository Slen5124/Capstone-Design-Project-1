"""Owner-only, explicit historical surface replay; never a public API route."""
import argparse
import base64
from datetime import datetime, time, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

try:
    import pwd
except ModuleNotFoundError:
    pwd = None

from PIL import Image
from fastapi.encoders import jsonable_encoder
from sqlalchemy import MetaData, URL, create_engine, insert, select, update

from project_daily_records import _candidate_set_digest, _write_storage_file
from project_daily_review import daily_review_state
from project_service import ProjectService, digest, fail
from project_surface_import import EXPECTED_CHECKPOINT_SHA256, persist_surface_result
from project_surface_selection import finalize_surface
from project_vision_approval import mapping_allows_auto_finalize, mapping_config_digest
from project_vision_models import DailyFinalize, VisionSurfaceArtifact


def _instant(value):
    stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        fail(422, 'An explicit timezone is required.')
    return stamp.astimezone(timezone.utc)


def replay_surface(service, *, site_code, schedule_id, mapping_id, candidate_id,
                   captured_at, source_sha256, model_sha256, reason, photo_path,
                   surface_result, historical_replay=False, execute=False,
                   attach_legacy_day=None, required_surface='all'):
    """Select a new taskless result, optionally attaching an explicit untouched day."""
    if not historical_replay or not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 1000:
        fail(422, 'Explicit historical replay opt-in and a review reason are required.')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', site_code):
        fail(422, 'Invalid site code.')
    if any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in (source_sha256, model_sha256)):
        fail(422, 'Explicit source and model SHA-256 values are required.')
    schedule_id, mapping_id, candidate_id = (UUID(str(v)) for v in (schedule_id, mapping_id, candidate_id))
    attach_legacy_day = UUID(str(attach_legacy_day)) if attach_legacy_day is not None else None
    if required_surface not in {'all', 'wall'}:
        fail(422, 'Required surface must be all or wall.')
    now, captured = _instant(service.clock()), _instant(captured_at)
    photo_path = Path(photo_path)
    if not photo_path.is_file() or not 0 < photo_path.stat().st_size <= 20 * 1024 * 1024:
        fail(422, 'Photo size must be between 1 byte and 20 MiB.')
    photo = photo_path.read_bytes()
    if hashlib.sha256(photo).hexdigest() != source_sha256:
        fail(409, 'Original photo SHA-256 differs.')
    payload = VisionSurfaceArtifact.model_validate(surface_result)
    raw_bytes = base64.b64decode(payload.raw_result_bytes_base64, validate=True)
    raw = payload.raw_result
    generated = _instant(raw.get('generated_utc'))
    if not captured < generated <= now:
        fail(422, 'Actual inference time must follow capture and must not be in the future.')
    try:
        from surface_normalization import normalize_surface_result
    except ModuleNotFoundError:
        from src.vision.surface_normalization import normalize_surface_result
    normalized = normalize_surface_result(raw_bytes, candidate_id=str(candidate_id),
        expected_source_sha256=source_sha256, expected_model_fingerprint=model_sha256, photo_bytes=photo)
    quality = normalized.selection_quality
    required = ('wall', 'ceiling', 'floor') if required_surface == 'all' else ('wall',)
    if (quality.get('decision') != 'pass' or
            (required_surface == 'all' and quality.get('eligible_surface_count') != 3) or
            any(quality.get('surfaces', {}).get(name, {}).get('held') is not False or
                quality['surfaces'][name].get('status') != 'estimated' or
                normalized.surface_measurements[name].get('installed_fraction') is None
                for name in required)):
        fail(422, 'Required surfaces must pass the existing quality policy.')
    with Image.open(io.BytesIO(photo)) as image:
        if image.format not in {'JPEG', 'PNG', 'WEBP'} or image.width * image.height > 25_000_000:
            fail(422, 'Unsupported original photo.')
        suffix = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}[image.format]
        image.verify()
    allowed = {'preview.jpg', 'semantic_mask.png', 'state_mask.png', 'image_content_mask.png',
        'surfaces_overlay.png', 'installation_overlay.png', *(name + ending
        for name in ('wall', 'ceiling', 'floor') for ending in ('_surface_mask.png', '_installation_overlay.png'))}
    for artifact in payload.artifacts:
        if artifact.filename not in allowed:
            fail(422, 'Unsupported runtime artifact filename.')
        with Image.open(io.BytesIO(base64.b64decode(artifact.bytes_base64, validate=True))) as image:
            if image.format not in {'JPEG', 'PNG'} or image.width * image.height > 25_000_000:
                fail(422, 'Unsupported runtime artifact image.')
            image.verify()
    if len({a.filename for a in payload.artifacts}) != len(payload.artifacts):
        fail(422, 'Runtime image artifact filenames must be unique.')

    created_paths = []
    configuration_check = None
    def write_file(s, key, data):
        if configuration_check is not None:
            configuration_check()
        result = _write_storage_file(s, key, data)
        if result[2]:
            created_paths.append((result[0], result[1]))
        return result

    try:
        with service.engine.begin() as c:
            sites, mappings = service.table('sites'), service.table('vision_location_mappings')
            query = select(sites).where(sites.c.code == site_code)
            site = c.execute(query.with_for_update() if execute else query).mappings().first()
            if site is None:
                fail(404, 'Site not found.')
            ctx = service.scope(c, site_code, {'kind': 'vision', 'site_ids': [str(site['id'])]},
                                schedule_id, roles={'vision'})
            captured_local = captured.astimezone(ZoneInfo(site['timezone']))
            observation_date = captured_local.date()
            cutoff = datetime.combine(observation_date + timedelta(days=1), time(1), ZoneInfo(site['timezone']))
            if now <= cutoff:
                fail(422, 'Use normal intake until the historical date has closed.')
            mapping_query = select(mappings).where(mappings.c.id == mapping_id,
                mappings.c.site_id == site['id'], mappings.c.schedule_id == schedule_id)
            # alo_app cannot modify config; site locking serializes normal writes.
            # Rechecks detect separate owner config changes at write boundaries.
            mapping = c.execute(mapping_query).mappings().first()
            if mapping is None:
                fail(404, 'Site/schedule mapping not found.')
            mapping = dict(mapping)
            targets = mapping['target_map']
            if (not isinstance(targets, list) or len(targets) != 3 or
                    {t.get('surface_type') for t in targets} != {'wall', 'ceiling', 'floor'} or
                    any(t.get('measurement_scope') != 'semantic_detected_surface_union' or
                        t.get('task_id') is not None or 'roi' in t or
                        t.get('target_key') != 'surface.' + t['surface_type'] for t in targets)):
                fail(422, 'Only approved taskless three-surface mappings are supported.')
            if not mapping_allows_auto_finalize(mapping):
                fail(409, 'Mapping approval and policy fingerprint must permit selection.')
            models = service.table('model_versions')
            model = c.execute(select(models).where(models.c.id == mapping['model_version_id'])).mappings().first()
            if (model is None or model['model_type'] != 'upernet' or
                    model_sha256 != EXPECTED_CHECKPOINT_SHA256 or mapping['model_fingerprint'] != model_sha256 or
                    mapping['quality_policy_version'] != quality['policy_version']):
                fail(409, 'Registered model, mapping, checkpoint or quality policy differs.')
            configuration_fingerprint = digest({'mapping': mapping, 'model': dict(model)})
            def check_configuration():
                current_mapping = c.execute(mapping_query).mappings().first()
                current_model = c.execute(select(models).where(models.c.id == mapping['model_version_id'])).mappings().first()
                if (current_mapping is None or current_model is None or
                        not mapping_allows_auto_finalize(current_mapping) or
                        digest({'mapping': dict(current_mapping), 'model': dict(current_model)}) != configuration_fingerprint):
                    fail(409, 'Owner mapping, approval or model configuration changed during replay.')
            configuration_check = check_configuration
            config_digest = mapping_config_digest(mapping)
            inputs = {'site_code': site_code, 'schedule_id': str(schedule_id), 'mapping_id': str(mapping_id),
                'candidate_id': str(candidate_id), 'mapping_config_digest': config_digest,
                'captured_at': captured.isoformat(), 'source_sha256': source_sha256,
                'model_sha256': model_sha256, 'raw_result_sha256': payload.raw_result_sha256,
                'surface_payload_digest': digest(payload.model_dump(mode='json')), 'reason': reason.strip(),
                'attach_legacy_day': str(attach_legacy_day) if attach_legacy_day else None,
                'required_surface': required_surface}
            request_digest = digest(inputs)
            daily_id = uuid5(NAMESPACE_URL, f'aloha-historical-surface-day:{site["id"]}:{mapping["location_id"]}:{observation_date}')
            photo_id = uuid5(NAMESPACE_URL, f'aloha-historical-surface-photo:{site["id"]}:{source_sha256}')
            event_id = uuid5(NAMESPACE_URL, f'aloha-historical-surface-audit:{candidate_id}')
            final_id = uuid5(NAMESPACE_URL, f'aloha-historical-surface-finalize:{candidate_id}')
            daily_table, candidate_table, files, events = (service.table(name) for name in
                ('daily_records', 'vision_photo_candidates', 'files', 'task_events'))
            existing = c.execute(select(candidate_table).where(candidate_table.c.id == candidate_id)).mappings().first()
            day_query = select(daily_table).where(daily_table.c.site_id == site['id'],
                daily_table.c.location_id == mapping['location_id'], daily_table.c.observation_date == observation_date)
            found_day = c.execute(day_query.with_for_update() if execute else day_query).mappings().first()
            day = dict(found_day) if found_day else None
            if attach_legacy_day:
                if day is None or day['id'] != attach_legacy_day or day['schedule_id'] != schedule_id:
                    fail(409, 'Explicit legacy day must match site, schedule, approved location and capture date.')
                daily_id, photo_id = attach_legacy_day, day['photo_file_id']
                original_photo = service.file(c, ctx, photo_id, kind='photo')
                if (original_photo['sha256'] != source_sha256 or original_photo['size_bytes'] != len(photo) or
                        day.get('captured_at') is None or
                        _instant(day['captured_at'].replace(tzinfo=timezone.utc) if day['captured_at'].tzinfo is None
                                 else day['captured_at']) != captured):
                    fail(409, 'Legacy original photo bytes or actual capture time differs.')
                service.verify_bytes(original_photo)
            audit = c.execute(select(events).where(events.c.id == event_id)).mappings().first()
            counts = {'daily_records': 0 if attach_legacy_day else 1, 'vision_photo_candidates': 1,
                      'files': (3 if attach_legacy_day else 4) + len(payload.artifacts),
                      'task_events': 1, 'task_observations': 0}
            plan = {'execute': execute, 'replayed': False, 'daily_record_id': str(daily_id),
                'candidate_id': str(candidate_id), 'observation_date': observation_date.isoformat(),
                'captured_at': captured.isoformat(), 'generated_utc': raw['generated_utc'],
                'attach_legacy_day': str(attach_legacy_day) if attach_legacy_day else None,
                'required_surface': required_surface,
                'request_digest': request_digest, 'would_create': counts, 'observations_created': 0}
            if existing or audit:
                if (not existing or not day or not audit or existing['request_digest'] != request_digest or
                        existing['site_id'] != site['id'] or existing['daily_record_id'] != daily_id or
                        day['id'] != daily_id or day['selection_state'] != 'finalized' or
                        day['selected_candidate_id'] != candidate_id or day['schedule_id'] != schedule_id or
                        day['photo_file_id'] != photo_id or existing['photo_file_id'] != photo_id or
                        day['result_file_id'] != existing['result_file_id'] or
                        existing['source_sha256'] != source_sha256 or existing['mapping_id'] != mapping_id or
                        existing['status'] != 'succeeded' or existing['artifact_state'] != 'selected' or
                        existing['quality_summary'].get('raw_result_sha256') != payload.raw_result_sha256 or
                        _instant(existing['captured_at'].replace(tzinfo=timezone.utc) if
                                 existing['captured_at'].tzinfo is None else existing['captured_at']) != captured or
                        audit['site_id'] != site['id'] or audit['schedule_id'] != schedule_id or
                        audit['details'].get('request_digest') != request_digest):
                    fail(409, 'Existing candidate/day/audit conflicts; no legacy record may be replaced.')
                expected_ids = {str(photo_id), str(existing['result_file_id']), str(day['selection_file_id']),
                    existing['quality_summary'].get('raw_result_file_id'),
                    *(a['file_id'] for a in existing['quality_summary'].get('artifact_files', []))}
                if {f['id'] for f in audit['details'].get('registered_files', [])} != expected_ids:
                    fail(409, 'Saved historical file manifest is incomplete.')
                for expected in audit['details']['registered_files']:
                    stored = c.execute(select(files).where(files.c.id == UUID(expected['id']))).mappings().first()
                    if (stored is None or stored['site_id'] != site['id'] or
                            any(stored[key] != expected[key] for key in ('sha256', 'size_bytes', 'relative_path'))):
                        fail(409, 'Saved historical file registry differs.')
                    if ((stored['id'] == existing['result_file_id'] and stored['sha256'] != existing['manifest_sha256']) or
                            (str(stored['id']) == existing['quality_summary']['raw_result_file_id'] and
                             stored['sha256'] != payload.raw_result_sha256)):
                        fail(409, 'Saved historical candidate manifest differs from its registered result.')
                    service.verify_bytes(stored)
                return {**plan, 'replayed': True, 'selection_state': 'finalized',
                        'selected_candidate_id': str(candidate_id), 'would_create': dict.fromkeys(counts, 0)}
            legacy_before = None
            if day:
                empty_fields = ('model_version_id', 'result_file_id', 'report_file_id', 'changes_file_id',
                    'selection_file_id', 'selected_candidate_id', 'selection_policy_version',
                    'finalize_request_id', 'selection_digest', 'finalized_at')
                observations = service.table('task_observations')
                if (not attach_legacy_day or day.get('selection_state') != 'legacy' or
                        day.get('status') != 'pending' or day.get('selection_version') != 0 or
                        any(day.get(key) is not None for key in empty_fields) or
                        c.execute(select(candidate_table.c.id).where(candidate_table.c.daily_record_id == daily_id)).first() or
                        c.execute(select(observations.c.id).where(observations.c.daily_record_id == daily_id)).first() or
                        daily_review_state(service, c, site['id'], daily_id)):
                    fail(409, 'Only an explicitly selected untouched legacy raw-photo day may be analyzed.')
                legacy_before = jsonable_encoder(day)
            if not attach_legacy_day and c.execute(select(files.c.id).where(files.c.id == photo_id)).first():
                fail(409, 'Historical photo file ID already exists outside this replay.')
            # A preview must reject orphaned/colliding paths before any writes too.
            storage_dirs = [f'sites/{site_code}/vision/historical/{candidate_id}',
                f'sites/{site_code}/vision/temp/{observation_date}/{mapping["location_id"]}/{candidate_id}',
                f'sites/{site_code}/vision/daily/{observation_date}/{mapping["location_id"]}/v1']
            for relative in storage_dirs:
                cursor = service.root
                for part in relative.split('/'):
                    cursor = cursor / part
                    if cursor.is_symlink() or (cursor.exists() and not cursor.is_dir()):
                        fail(409, 'Historical storage path is occupied or uses a symlink.')
                if cursor.exists() and any(p.is_file() or p.is_symlink() for p in cursor.rglob('*')):
                    fail(409, 'Historical storage contains unregistered files; inspection is required.')
            if not execute:
                return plan
            check_configuration()
            if attach_legacy_day:
                daily = day
            else:
                photo_key = f'sites/{site_code}/vision/historical/{candidate_id}/{source_sha256}.{suffix}'
                write_file(service, photo_key, photo)
                c.execute(insert(files).values(id=photo_id, site_id=site['id'], relative_path=photo_key,
                    kind='photo', size_bytes=len(photo), sha256=source_sha256, status='ready', visibility='site',
                    uploaded_by=None, created_at=now))
                daily = dict(id=daily_id, site_id=site['id'], location_id=mapping['location_id'],
                    observation_date=observation_date, captured_at=captured, photo_file_id=photo_id,
                    schedule_id=schedule_id, status='pending', selection_state='collecting', selection_version=0,
                    created_at=now, updated_at=now)
                c.execute(insert(daily_table).values(**daily))
            candidate = dict(id=candidate_id, site_id=site['id'], daily_record_id=daily_id,
                photo_file_id=photo_id, captured_at=captured,
                capture_slot=captured_local.replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc),
                view_key=mapping['view_key'], mapping_id=mapping_id, model_version_id=mapping['model_version_id'],
                mapping_version=mapping['mapping_version'], model_fingerprint=model_sha256,
                roi_fingerprint=mapping['roi_fingerprint'], quality_policy_version=mapping['quality_policy_version'],
                source_sha256=source_sha256, request_id=candidate_id, request_digest=request_digest,
                input_fingerprint=digest(inputs), status='queued', attempt_count=0, artifact_state='none', created_at=now)
            c.execute(insert(candidate_table).values(**candidate))
            result_id, key, manifest_sha, saved_quality = persist_surface_result(service, c, ctx, daily,
                candidate, payload, write_file, [], late=False)
            check_configuration()
            candidate.update(status='succeeded', result_file_id=result_id, manifest_sha256=manifest_sha,
                quality_summary=saved_quality, result_digest=digest(payload.model_dump(mode='json')),
                artifact_state='temp', temp_key=key, finished_at=now)
            c.execute(update(candidate_table).where(candidate_table.c.id == candidate_id).values(**candidate))
            candidates_digest = _candidate_set_digest([candidate])
            final_payload = DailyFinalize(id=final_id, expected_selection_version=0, candidates_digest=candidates_digest)
            check_configuration()
            result = finalize_surface(service, c, ctx, daily, mapping, [candidate], final_payload,
                                      candidates_digest, now, write_file)
            if result['selection_state'] != 'finalized' or result['observations_created'] != 0:
                fail(409, 'Historical surface selection did not meet the existing finalization policy.')
            if attach_legacy_day:
                c.execute(update(daily_table).where(daily_table.c.id == daily_id).values(updated_at=now))
            file_ids = [photo_id, result_id, UUID(saved_quality['raw_result_file_id']),
                UUID(result['selection_file_id']), *(UUID(a['file_id']) for a in saved_quality['artifact_files'])]
            registered = [dict(id=str(row['id']), sha256=row['sha256'], size_bytes=row['size_bytes'],
                relative_path=row['relative_path']) for row in c.execute(select(files).where(files.c.id.in_(file_ids))).mappings()]
            check_configuration()
            c.execute(insert(events).values(id=event_id, site_id=site['id'], schedule_id=schedule_id,
                task_id=None, actor_id=None, event_type='workflow_state', occurred_at=now, body=reason.strip(),
                details={'kind': 'vision_historical_surface_replay', 'historical_replay': True,
                    'reason': reason.strip(), 'request_digest': request_digest, **inputs,
                    'daily_record_id': str(daily_id), 'generated_utc': raw['generated_utc'],
                    'registered_at': now.isoformat(), 'registered_files': registered,
                    'legacy_daily_before': legacy_before,
                    'is_task_progress': False, 'observations_created': 0}))
            check_configuration()
            return {**plan, **result}
    except BaseException:
        # Rollback may only remove new generated copies, never supplied originals.
        for path, sha in reversed(created_paths):
            if path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
                path.unlink()
        raise


def _become_storage_user():
    account = pwd.getpwnam('alo-api')
    os.initgroups('alo-api', account.pw_gid)
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    os.umask(0o027)


def main(argv=None):
    if not hasattr(os, 'geteuid') or os.geteuid() != 0:
        raise SystemExit('Run only through the owner administrative SSH session as root.')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('site-code', 'schedule-id', 'mapping-id', 'candidate-id', 'captured-at',
                 'source-sha256', 'model-sha256', 'reason', 'photo-path', 'surface-result-path'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--historical-replay', action='store_true', required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--attach-legacy-day', type=UUID)
    parser.add_argument('--required-surface', choices=('all', 'wall'), default='all')
    args = vars(parser.parse_args(argv))
    # Owner authorizes the command; the actual writer owns every new file/dir.
    password = Path('/etc/alo-backend/db_password').read_text().strip()
    _become_storage_user()
    payload_path = Path(args.pop('surface_result_path'))
    if payload_path.stat().st_size > 32 * 1024 * 1024:
        raise SystemExit('Surface payload exceeds 32 MiB.')
    args['surface_result'] = json.loads(payload_path.read_text(encoding='utf8'))
    # The existing local DB password stays in memory; no tokens or secret env vars.
    engine = create_engine(URL.create('postgresql+psycopg', username='alo_app', password=password,
        host='127.0.0.1', port=5432, database='alo_db'), pool_pre_ping=True)
    try:
        metadata = MetaData()
        metadata.reflect(bind=engine)
        service = ProjectService(engine, metadata.tables, [], '/home/ubuntu/alo-data')
        print(json.dumps(replay_surface(service, **args), ensure_ascii=False))
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
