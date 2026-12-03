"""Secure, idempotent inbox-to-API intake for daily Vision photos."""
from __future__ import annotations

import argparse
import errno
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from surface_hourly_sampling import PhotoSample, select_latest_stable_by_hour

from project_daily_worker import APIClient, APIError, SITE_CODE_RE, _read_token


LOG=logging.getLogger('alo.vision.ingress')
MAX_PHOTO_BYTES=20*1024*1024
MIN_SPOOL_FREE_BYTES=1024**3
PROFILE_CHECK_INTERVAL_SECONDS=300
SUPPORTED_SUFFIXES={'.jpg':'.jpg','.jpeg':'.jpg','.png':'.png','.webp':'.webp'}
VIEW_KEY_RE=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$')


class ProfileBlocked(ValueError):
    pass


class PermanentInputError(ValueError):
    def __init__(self,error_code):
        super().__init__(error_code)
        self.error_code=error_code


def parse_captured_at(filename,profile):
    match=re.search(profile['capture_pattern'],filename)
    if match is None or 'captured_at' not in match.groupdict():
        raise ValueError('capture_timestamp_missing')
    try:
        captured=datetime.strptime(match.group('captured_at'),profile['capture_format'])
    except ValueError:
        raise ValueError('capture_timestamp_invalid') from None
    zone=ZoneInfo(profile['timezone'])
    if captured.utcoffset() is not None:
        if captured.utcoffset()!=captured.astimezone(zone).utcoffset():
            raise ValueError('capture_offset_mismatch')
        return captured.isoformat()
    valid=[]
    for fold in (0,1):
        candidate=captured.replace(tzinfo=zone,fold=fold)
        round_trip=candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if round_trip==captured:
            valid.append(candidate)
    offsets={candidate.utcoffset() for candidate in valid}
    if not valid:
        raise ValueError('nonexistent_local_time')
    if len(offsets)>1:
        raise ValueError('ambiguous_local_time')
    return valid[0].isoformat()


def _validate_profiles(profiles):
    if not isinstance(profiles,list) or len(profiles)>5:
        raise ProfileBlocked('profiles_must_be_a_list_of_at_most_five')
    validated=[]
    active_sites=set()
    for profile in profiles:
        if not isinstance(profile,dict):
            raise ProfileBlocked('profile_must_be_an_object')
        required=('site_code','location_id','schedule_id','view_key','view_confirmed',
                  'mapping_version','timezone','capture_pattern','capture_format',
                  'enabled','time_source_confirmed')
        if any(key not in profile for key in required):
            raise ProfileBlocked('profile_missing_required_field')
        if not SITE_CODE_RE.fullmatch(str(profile['site_code'])):
            raise ProfileBlocked('invalid_site_code')
        if not VIEW_KEY_RE.fullmatch(str(profile['view_key'])):
            raise ProfileBlocked('invalid_view_key')
        if not re.fullmatch(r'[A-Za-z0-9._-]{1,64}',str(profile['mapping_version'])):
            raise ProfileBlocked('invalid_mapping_version')
        for key in ('location_id','schedule_id'):
            try:
                if str(UUID(str(profile[key])))!=str(profile[key]):
                    raise ValueError
            except (ValueError,TypeError,AttributeError):
                raise ProfileBlocked(f'invalid_{key}') from None
        if (not isinstance(profile['enabled'],bool) or
                not isinstance(profile['time_source_confirmed'],bool) or
                not isinstance(profile['view_confirmed'],bool)):
            raise ProfileBlocked('profile_switches_must_be_boolean')
        if 'hourly_sampling' in profile and not isinstance(profile['hourly_sampling'],bool):
            raise ProfileBlocked('hourly_sampling_must_be_boolean')
        if 'stable_seconds' in profile:
            try:
                stable_seconds=int(profile['stable_seconds'])
            except (TypeError,ValueError):
                raise ProfileBlocked('stable_seconds_invalid') from None
            if stable_seconds<0 or stable_seconds>3600:
                raise ProfileBlocked('stable_seconds_invalid')
        try:
            ZoneInfo(profile['timezone'])
            pattern=profile['capture_pattern']
            compiled=re.compile(pattern)
            if (len(pattern)>256 or 'captured_at' not in compiled.groupindex or
                    not isinstance(profile['capture_format'],str) or
                    len(profile['capture_format'])>64):
                raise ValueError
        except (KeyError,TypeError,ValueError):
            raise ProfileBlocked('invalid_capture_time_configuration') from None
        if profile['enabled']:
            if not profile['time_source_confirmed']:
                raise ProfileBlocked('time_source_unconfirmed')
            if not profile['view_confirmed']:
                raise ProfileBlocked('camera_view_unconfirmed')
            if profile['site_code'] in active_sites:
                raise ProfileBlocked('multiple_active_profiles_for_site')
            active_sites.add(profile['site_code'])
        validated.append(dict(profile))
    return validated


def load_config(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():
        raise ProfileBlocked('config_file_missing_or_symlink')
    info=path.stat()
    if info.st_size>64*1024:
        raise ProfileBlocked('config_file_too_large')
    if os.name!='nt' and (info.st_mode & 0o022 or info.st_uid!=0):
        raise ProfileBlocked('config_file_must_be_root_owned_and_not_group_or_world_writable')
    try:
        document=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,UnicodeError,json.JSONDecodeError):
        raise ProfileBlocked('config_file_invalid') from None
    if not isinstance(document,dict) or document.get('schema_version')!=1:
        raise ProfileBlocked('config_schema_version_invalid')
    return _validate_profiles(document.get('profiles'))


def _signature(info):
    return (int(info.st_size),int(getattr(info,'st_mtime_ns',info.st_mtime*1_000_000_000)))


def _source_is_inside(source,inbox_root,expected_folder):
    if source.is_symlink():
        return False
    try:
        resolved=source.resolve(strict=True)
        return (resolved.is_relative_to(inbox_root.resolve(strict=True)) and
                resolved.parent==expected_folder.resolve(strict=True))
    except (OSError,ValueError):
        return False


def route_flat_inbox(inbox_root,profiles,*,now=None,logger=LOG):
    """Move stable flat-drop photos into exactly one enabled profile folder."""
    root=Path(inbox_root)
    result={'routed':0,'skipped':0,'conflicts':0}
    if root.is_symlink() or not root.is_dir():
        return result
    current=now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current=current.replace(tzinfo=timezone.utc)
    recovery_blocked=set()
    try:
        claims=sorted(root.iterdir())
    except OSError:
        return result
    for claim in claims:
        if not claim.name.startswith('.route-claim-') or '--' not in claim.name:
            continue
        _,separator,original_name=claim.name.partition('--')
        try:
            original_name_bytes=len(original_name.encode('utf-8'))
        except UnicodeError:
            logger.warning('flat_input_claim_deferred claim=%s reason=invalid_leaf',claim.name)
            continue
        if (not separator or not original_name or original_name.startswith('.') or
                '/' in original_name or '\\' in original_name or
                Path(original_name).name!=original_name or
                Path(original_name).suffix.lower() not in SUPPORTED_SUFFIXES or
                original_name_bytes>180):
            logger.warning('flat_input_claim_deferred claim=%s reason=invalid_leaf',claim.name)
            continue
        matches=[]
        for profile in profiles:
            if not profile.get('enabled'):
                continue
            try:
                parse_captured_at(original_name,profile)
            except (KeyError,TypeError,ValueError):
                continue
            matches.append(profile)
        if len(matches)!=1:
            logger.warning('flat_input_claim_deferred claim=%s reason=profile_ambiguity',claim.name)
            continue
        try:
            claim_info=claim.stat(follow_symlinks=False)
            if claim.is_symlink() or not stat.S_ISREG(claim_info.st_mode):
                logger.warning('flat_input_claim_deferred claim=%s reason=unsafe_claim',claim.name)
                continue
        except OSError:
            continue
        source=root/original_name
        if claim_info.st_size==0:
            try:
                source_info=source.stat(follow_symlinks=False)
                if (not source.is_symlink() and stat.S_ISREG(source_info.st_mode)):
                    claim.unlink()
                else:
                    logger.warning('flat_input_claim_deferred claim=%s reason=empty_claim',claim.name)
            except FileNotFoundError:
                logger.warning('flat_input_claim_deferred claim=%s reason=empty_claim',claim.name)
            except OSError:
                logger.warning('flat_input_claim_deferred claim=%s reason=empty_claim',claim.name)
            continue
        if source.is_symlink():
            recovery_blocked.add(original_name)
            result['skipped']+=1
            logger.error('flat_input_claim_preserved source=%s claim=%s',source,claim)
            continue
        try:
            source_info=source.stat(follow_symlinks=False)
        except FileNotFoundError:
            try:
                os.link(claim,source,follow_symlinks=False)
                claim.unlink()
            except (FileExistsError,OSError,ValueError):
                recovery_blocked.add(original_name)
                result['skipped']+=1
                logger.error('flat_input_claim_preserved source=%s claim=%s',source,claim)
            continue
        except OSError:
            recovery_blocked.add(original_name)
            result['skipped']+=1
            logger.error('flat_input_claim_preserved source=%s claim=%s',source,claim)
            continue
        if (not stat.S_ISREG(source_info.st_mode) or
                source_info.st_dev!=claim_info.st_dev):
            recovery_blocked.add(original_name)
            result['skipped']+=1
            logger.error('flat_input_claim_preserved source=%s claim=%s',source,claim)
            continue
        if source_info.st_ino==claim_info.st_ino:
            try:
                claim.unlink()
            except OSError:
                logger.error('flat_input_claim_preserved source=%s claim=%s',source,claim)
        else:
            recovery_blocked.add(original_name)
            result['skipped']+=1
            logger.error('flat_input_claim_conflict source=%s claim=%s',source,claim)
    try:
        sources=sorted(root.iterdir())
    except OSError:
        return result
    for source in sources:
        if source.name in recovery_blocked:
            continue
        if (source.is_symlink() or not source.is_file() or source.name.startswith('.') or
                source.suffix.lower() not in SUPPORTED_SUFFIXES):
            continue
        try:
            info=source.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                result['skipped']+=1
                continue
        except OSError:
            result['skipped']+=1
            continue
        matches=[]
        for profile in profiles:
            if not profile.get('enabled'):
                continue
            try:
                captured=parse_captured_at(source.name,profile)
            except (KeyError,TypeError,ValueError):
                continue
            matches.append((profile,captured))
        if len(matches)!=1:
            result['skipped']+=1
            logger.warning('flat_input_unmatched source=%s matches=%s',source.name,len(matches))
            continue
        profile,_=matches[0]
        if current.timestamp()-info.st_mtime < int(profile.get('stable_seconds',300)):
            result['skipped']+=1
            continue
        try:
            if len(source.name.encode('utf-8'))>180:
                result['skipped']+=1
                logger.warning('flat_input_claim_deferred source=%s reason=filename_too_long',source.name)
                continue
        except UnicodeError:
            result['skipped']+=1
            continue
        site_code=str(profile.get('site_code',''))
        view_key=str(profile.get('view_key',''))
        if (not SITE_CODE_RE.fullmatch(site_code) or
                not VIEW_KEY_RE.fullmatch(view_key)):
            result['skipped']+=1
            continue
        site_folder=root/site_code
        destination_folder=site_folder/view_key
        try:
            if (site_folder.is_symlink() or destination_folder.is_symlink() or
                    (site_folder.exists() and not site_folder.is_dir()) or
                    (destination_folder.exists() and not destination_folder.is_dir())):
                result['skipped']+=1
                logger.warning('flat_input_path_blocked source=%s site=%s',source.name,site_code)
                continue
            site_folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            destination_folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            root_resolved=root.resolve(strict=True)
            if (site_folder.is_symlink() or destination_folder.is_symlink() or
                    site_folder.resolve(strict=True).parent!=root_resolved or
                    destination_folder.resolve(strict=True).parent!=site_folder.resolve(strict=True)):
                result['skipped']+=1
                continue
            destination=destination_folder/source.name
            if destination.is_symlink():
                result['skipped']+=1
                continue
            if destination.exists():
                result['conflicts']+=1
                logger.warning('flat_input_destination_conflict source=%s',source.name)
                continue
            if info.st_dev!=destination_folder.stat(follow_symlinks=False).st_dev:
                result['skipped']+=1
                continue
            claim=None
            claim_owned=False
            try:
                claim_fd,claim_name=tempfile.mkstemp(prefix='.route-claim-',
                                                     suffix='--'+source.name,dir=str(root))
                os.close(claim_fd)
                claim=Path(claim_name)
                os.replace(source,claim)
                claim_owned=True
                claimed=claim.stat(follow_symlinks=False)
                if (not stat.S_ISREG(claimed.st_mode) or
                        claimed.st_dev!=info.st_dev or claimed.st_ino!=info.st_ino or
                        _signature(claimed)!=_signature(info)):
                    raise OSError('flat input changed while claiming')
                os.link(claim,destination,follow_symlinks=False)
                claim.unlink()
                claim=None
                result['routed']+=1
            except FileExistsError:
                result['conflicts']+=1
            except (OSError,ValueError) as exc:
                result['skipped']+=1
                logger.warning('flat_input_claim_deferred source=%s claim=%s reason=%s',
                               source.name,claim,type(exc).__name__)
            finally:
                if claim is None or not claim.exists():
                    continue
                if not claim_owned:
                    try:
                        claim.unlink()
                    except OSError:
                        logger.error('flat_input_claim_preserved source=%s claim=%s',
                                     source,claim)
                    continue
                try:
                    source_present=source.exists() or source.is_symlink()
                except OSError:
                    source_present=True
                if source_present:
                    logger.error('flat_input_claim_preserved source=%s claim=%s',
                                 source,claim)
                    continue
                try:
                    os.link(claim,source,follow_symlinks=False)
                    claim.unlink()
                except (OSError,ValueError):
                    logger.error('flat_input_claim_preserved source=%s claim=%s',
                                 source,claim)
        except (OSError,ValueError):
            result['skipped']+=1
    return result


def _snapshot(source,destination,*,free_bytes,min_free_bytes):
    before=source.stat(follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode):
        raise PermanentInputError('not_a_regular_file')
    if before.st_size<=0:
        raise PermanentInputError('empty_photo')
    if before.st_size>MAX_PHOTO_BYTES:
        raise PermanentInputError('photo_too_large')
    if free_bytes<min_free_bytes:
        raise OSError(errno.ENOSPC,'Vision spool has less than 1 GiB free.')
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)
    descriptor=os.open(source,flags)
    temp=destination.with_name('.'+destination.name+'.part')
    try:
        opened=os.fstat(descriptor)
        if (not stat.S_ISREG(opened.st_mode) or _signature(opened)!=_signature(before) or
                getattr(opened,'st_ino',None)!=getattr(before,'st_ino',None)):
            raise OSError(errno.EAGAIN,'Photo changed before snapshot.')
        hasher=hashlib.sha256()
        written=0
        with os.fdopen(descriptor,'rb',closefd=False) as source_stream, open(temp,'xb') as output:
            os.chmod(temp,0o600)
            while True:
                chunk=source_stream.read(1024*1024)
                if not chunk:
                    break
                written+=len(chunk)
                if written>MAX_PHOTO_BYTES:
                    raise PermanentInputError('photo_too_large')
                hasher.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        after=os.fstat(descriptor)
        current=source.stat(follow_symlinks=False)
        if (_signature(opened)!=_signature(after) or _signature(after)!=_signature(current) or
                getattr(after,'st_ino',None)!=getattr(current,'st_ino',None) or written!=before.st_size):
            raise OSError(errno.EAGAIN,'Photo changed during snapshot.')
        os.replace(temp,destination)
        return hasher.hexdigest(),written
    finally:
        os.close(descriptor)
        temp.unlink(missing_ok=True)


def _source_sha256(source):
    """Hash a source without following a symlink, or return None if it raced."""
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)
    descriptor=os.open(source,flags)
    try:
        opened=os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            return None
        hasher=hashlib.sha256()
        with os.fdopen(descriptor,'rb',closefd=False) as stream:
            while True:
                chunk=stream.read(1024*1024)
                if not chunk:
                    break
                hasher.update(chunk)
        after=os.fstat(descriptor)
        current=source.stat(follow_symlinks=False)
        if (_signature(opened)!=_signature(after) or
                _signature(after)!=_signature(current) or
                getattr(after,'st_ino',None)!=getattr(current,'st_ino',None)):
            return None
        return hasher.hexdigest()
    finally:
        os.close(descriptor)


class PhotoIngress:
    def __init__(self,*,inbox_root,spool_root,ledger_path,profiles,client,
                 clock=lambda:datetime.now(timezone.utc),min_free_bytes=MIN_SPOOL_FREE_BYTES):
        self.inbox_root=Path(inbox_root)
        self.spool_root=Path(spool_root)
        self.ledger_path=Path(ledger_path)
        self.profiles=_validate_profiles(profiles)
        self.client=client
        self.clock=clock
        self.min_free_bytes=min_free_bytes
        self._profile_checks={}
        if self.spool_root.is_symlink():
            raise ProfileBlocked('archive_spool_symlink')
        for directory in (self.inbox_root,self.spool_root,self.ledger_path.parent):
            directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        os.chmod(self.spool_root,0o700)
        os.chmod(self.ledger_path.parent,0o700)
        self._init_ledger()

    @contextmanager
    def _connect(self):
        connection=sqlite3.connect(self.ledger_path,timeout=5)
        connection.row_factory=sqlite3.Row
        connection.execute('PRAGMA busy_timeout=5000')
        connection.execute('PRAGMA synchronous=FULL')
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_ledger(self):
        with self._connect() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('''CREATE TABLE IF NOT EXISTS receipts (
                receipt_id TEXT PRIMARY KEY, site_code TEXT NOT NULL, source_path TEXT NOT NULL,
                source_filename TEXT NOT NULL, captured_at TEXT, source_sha256 TEXT,
                file_id TEXT, request_id TEXT, canonical_filename TEXT, staged_path TEXT,
                file_uploaded INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0, next_attempt_at REAL,
                error_code TEXT, daily_record_id TEXT, candidate_id TEXT,
                source_size INTEGER NOT NULL, source_mtime_ns INTEGER NOT NULL,
                updated_at TEXT NOT NULL)''')
            c.execute('''CREATE TABLE IF NOT EXISTS sources (
                source_path TEXT NOT NULL, source_size INTEGER NOT NULL,
                source_mtime_ns INTEGER NOT NULL, receipt_id TEXT NOT NULL,
                PRIMARY KEY(source_path,source_size,source_mtime_ns))''')
        try:
            os.chmod(self.ledger_path,0o600)
        except OSError:
            pass

    def _now(self):
        value=self.clock()
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    def _ensure_profile_ready(self,profile):
        now=self._now()
        cached=self._profile_checks.get(profile['site_code'])
        if cached and now.timestamp()-cached[0]<PROFILE_CHECK_INTERVAL_SECONDS:
            if cached[1]=='ready':
                return
            raise APIError(cached[1],'Vision intake profile preflight is not ready.')
        query=urlencode({key:profile[key] for key in (
            'location_id','schedule_id','view_key','mapping_version')})
        path=(f'/api/v1/sites/{quote(profile["site_code"],safe="")}'
              f'/vision-intake-profile?{query}')
        try:
            receipt=self.client.get_json(path)
            expected={key:profile[key] for key in (
                'site_code','location_id','schedule_id','view_key','mapping_version')}
            if (any(receipt.get(key)!=value for key,value in expected.items()) or
                    receipt.get('mapping_status')!='approved' or
                    receipt.get('model_type')!='upernet'):
                raise APIError(409,'Vision intake profile does not match an approved mapping.')
        except APIError as exc:
            self._profile_checks[profile['site_code']]=(now.timestamp(),exc.status)
            raise
        except (ConnectionError,TimeoutError):
            self._profile_checks[profile['site_code']]=(now.timestamp(),503)
            raise
        self._profile_checks[profile['site_code']]=(now.timestamp(),'ready')

    def _source_receipt(self,path,size,mtime_ns):
        with self._connect() as c:
            row=c.execute('''SELECT r.* FROM sources s JOIN receipts r USING(receipt_id)
                WHERE s.source_path=? AND s.source_size=? AND s.source_mtime_ns=?''',
                (str(path),size,mtime_ns)).fetchone()
        return dict(row) if row else None

    def _link_source(self,path,size,mtime_ns,receipt_id):
        with self._connect() as c:
            c.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?,?)',
                      (str(path),size,mtime_ns,receipt_id))

    def _save_receipt(self,row):
        fields=('receipt_id','site_code','source_path','source_filename','captured_at',
                'source_sha256','file_id','request_id','canonical_filename','staged_path',
                'file_uploaded','status','attempt_count','next_attempt_at','error_code',
                'daily_record_id','candidate_id','source_size','source_mtime_ns','updated_at')
        with self._connect() as c:
            c.execute('''INSERT INTO receipts(receipt_id,site_code,source_path,source_filename,
                captured_at,source_sha256,file_id,request_id,canonical_filename,staged_path,
                file_uploaded,status,attempt_count,next_attempt_at,error_code,daily_record_id,
                candidate_id,source_size,source_mtime_ns,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(receipt_id) DO UPDATE SET
                captured_at=excluded.captured_at,source_sha256=excluded.source_sha256,
                file_id=excluded.file_id,request_id=excluded.request_id,
                canonical_filename=excluded.canonical_filename,staged_path=excluded.staged_path,
                source_size=excluded.source_size,source_mtime_ns=excluded.source_mtime_ns,
                updated_at=excluded.updated_at''',tuple(row.get(field) for field in fields))

    def _update(self,receipt_id,**values):
        values['updated_at']=self._now().isoformat()
        if not values:
            return
        assignments=','.join(f'{key}=?' for key in values)
        with self._connect() as c:
            c.execute(f'UPDATE receipts SET {assignments} WHERE receipt_id=?',
                      (*values.values(),receipt_id))

    def retry_blocked_receipt(self,receipt_id):
        try:
            canonical=str(UUID(receipt_id))
        except (TypeError,ValueError,AttributeError):
            raise ValueError('receipt ID must be a canonical UUID') from None
        with self._connect() as c:
            row=c.execute('SELECT * FROM receipts WHERE receipt_id=?',(canonical,)).fetchone()
        if row is None or row['status']!='blocked':
            raise ValueError('only an existing blocked receipt can be retried')
        status='uploaded' if row['file_uploaded'] else 'staged'
        self._update(canonical,status=status,attempt_count=0,next_attempt_at=None,error_code=None)

    def _reject(self,profile,source,signature,error_code):
        size,mtime_ns=signature
        relative=source.relative_to(self.inbox_root).as_posix()
        receipt_id=str(uuid5(NAMESPACE_URL,
            f'aloha-input-rejected:{profile["site_code"]}:{relative}:{size}:{mtime_ns}:{error_code}'))
        self._save_receipt({
            'receipt_id':receipt_id,'site_code':profile['site_code'],'source_path':str(source),
            'source_filename':source.name,'captured_at':None,'source_sha256':None,
            'file_id':None,'request_id':None,'canonical_filename':None,'staged_path':None,
            'file_uploaded':0,'status':'rejected','attempt_count':0,'next_attempt_at':None,
            'error_code':error_code,'daily_record_id':None,'candidate_id':None,
            'source_size':size,'source_mtime_ns':mtime_ns,'updated_at':self._now().isoformat(),
        })
        self._link_source(source,size,mtime_ns,receipt_id)
        return 'rejected'

    def _transient_failure(self,row,error_code):
        attempts=row['attempt_count']
        if attempts>=3:
            self._update(row['receipt_id'],status='blocked',attempt_count=attempts,
                         next_attempt_at=None,error_code='retry_exhausted_'+error_code)
            return 'blocked'
        delay=min(300,30*(2**(attempts-1)))
        self._update(row['receipt_id'],status='retry_wait',attempt_count=attempts,
                     next_attempt_at=self._now().timestamp()+delay,error_code=error_code)
        return 'retry_wait'

    def _handle_api_error(self,row,error):
        if error.status in {401,403}:
            self._update(row['receipt_id'],status='blocked',error_code=f'http_{error.status}',
                         next_attempt_at=None)
            return 'pause_site'
        if error.status==409:
            self._update(row['receipt_id'],status='blocked',error_code='http_409_conflict',
                         next_attempt_at=None)
            return 'blocked'
        if error.status in {413,422}:
            self._update(row['receipt_id'],status='rejected',error_code=f'http_{error.status}',
                         next_attempt_at=None)
            return 'rejected'
        if error.status==408 or error.status==429 or error.status>=500:
            return self._transient_failure(row,f'http_{error.status}')
        self._update(row['receipt_id'],status='blocked',error_code=f'http_{error.status}',
                     next_attempt_at=None)
        return 'blocked'

    def _process_file(self,profile,source):
        expected_folder=self.inbox_root/profile['site_code']/profile['view_key']
        if not _source_is_inside(source,self.inbox_root,expected_folder):
            return 'skipped'
        info=source.stat(follow_symlinks=False)
        signature=_signature(info)
        prior=self._source_receipt(source,*signature)
        if prior:
            if prior['source_sha256']:
                try:
                    current_sha=_source_sha256(source)
                except OSError:
                    self._update(prior['receipt_id'],status='blocked',
                                 error_code='source_unreadable',next_attempt_at=None)
                    return 'blocked'
                if current_sha!=prior['source_sha256']:
                    self._update(prior['receipt_id'],status='blocked',
                                 error_code='source_snapshot_mismatch',next_attempt_at=None)
                    return 'blocked'
            if prior['status'] in {'enqueued','blocked','rejected'}:
                if prior['status']=='enqueued' and prior['staged_path']:
                    Path(prior['staged_path']).unlink(missing_ok=True)
                    self._update(prior['receipt_id'],staged_path=None)
                return 'skipped'
            if (prior['status']=='retry_wait' and prior['next_attempt_at'] and
                    prior['next_attempt_at']>self._now().timestamp()):
                return 'retry_wait'
            staged=Path(prior['staged_path']) if prior['staged_path'] else None
            if prior['file_uploaded'] or (staged and staged.is_file()):
                row=prior
            else:
                row=None
        else:
            row=None
        if row is None:
            try:
                captured_at=parse_captured_at(source.name,profile)
            except ValueError as exc:
                return self._reject(profile,source,signature,str(exc))
            suffix=SUPPORTED_SUFFIXES.get(source.suffix.lower())
            if suffix is None:
                return self._reject(profile,source,signature,'unsupported_image_type')
            temp_dir=self.spool_root/'staging'
            temp_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
            os.chmod(temp_dir,0o700)
            temp_path=temp_dir/(str(uuid4())+'.snapshot')
            try:
                sha,size=_snapshot(source,temp_path,
                    free_bytes=shutil.disk_usage(self.spool_root).free,
                    min_free_bytes=self.min_free_bytes)
            except PermanentInputError as exc:
                return self._reject(profile,source,signature,exc.error_code)
            relative=source.relative_to(self.inbox_root).as_posix()
            receipt_id=str(uuid5(NAMESPACE_URL,
                f'aloha-photo-receipt:{profile["site_code"]}:{profile["location_id"]}:'
                f'{profile["schedule_id"]}:{profile["view_key"]}:{profile["mapping_version"]}:'
                f'{captured_at}:{sha}'))
            file_id=str(uuid5(NAMESPACE_URL,f'aloha-photo-file:{profile["site_code"]}:{sha}'))
            request_id=str(uuid5(NAMESPACE_URL,f'aloha-photo-intake:{receipt_id}'))
            canonical_filename=sha+suffix
            staged_dir=self.spool_root/'staged'
            staged_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
            os.chmod(staged_dir,0o700)
            staged_path=staged_dir/(receipt_id+suffix)
            if staged_path.exists():
                if hashlib.sha256(staged_path.read_bytes()).hexdigest()!=sha:
                    temp_path.unlink(missing_ok=True)
                    raise OSError(errno.EIO,'Existing spool snapshot has a different SHA-256.')
                temp_path.unlink(missing_ok=True)
            else:
                stage_temp=staged_dir/('.'+receipt_id+'.part')
                try:
                    stage_temp.unlink(missing_ok=True)
                    with open(temp_path,'rb') as source_stream, open(stage_temp,'xb') as output:
                        shutil.copyfileobj(source_stream,output,1024*1024)
                        output.flush()
                        os.fsync(output.fileno())
                    os.chmod(stage_temp,0o600)
                    if hashlib.sha256(stage_temp.read_bytes()).hexdigest()!=sha:
                        raise OSError(errno.EIO,'Copied spool snapshot has a different SHA-256.')
                    os.replace(stage_temp,staged_path)
                finally:
                    stage_temp.unlink(missing_ok=True)
                    temp_path.unlink(missing_ok=True)
            row={
                'receipt_id':receipt_id,'site_code':profile['site_code'],'source_path':str(source),
                'source_filename':source.name,'captured_at':captured_at,'source_sha256':sha,
                'file_id':file_id,'request_id':request_id,'canonical_filename':canonical_filename,
                'staged_path':str(staged_path),'file_uploaded':0,'status':'staged',
                'attempt_count':0,'next_attempt_at':None,'error_code':None,
                'daily_record_id':None,'candidate_id':None,'source_size':size,
                'source_mtime_ns':signature[1],'updated_at':self._now().isoformat(),
            }
            self._save_receipt(row)
            with self._connect() as c:
                existing=c.execute('SELECT * FROM receipts WHERE receipt_id=?',(receipt_id,)).fetchone()
            row=dict(existing)
            self._link_source(source,*signature,receipt_id)
            if row['status'] in {'enqueued','blocked','rejected'}:
                Path(row['staged_path']).unlink(missing_ok=True)
                return 'skipped'

        if row['status']=='retry_wait' and row['next_attempt_at'] and row['next_attempt_at']>self._now().timestamp():
            return 'retry_wait'
        staged_path=Path(row['staged_path']) if row['staged_path'] else None
        if not row['file_uploaded']:
            if staged_path is None or not staged_path.is_file():
                self._update(row['receipt_id'],status='blocked',error_code='spool_snapshot_missing')
                return 'blocked'
            data=staged_path.read_bytes()
            if (len(data)!=row['source_size'] or
                    hashlib.sha256(data).hexdigest()!=row['source_sha256']):
                self._update(row['receipt_id'],status='blocked',error_code='spool_sha256_mismatch')
                return 'blocked'
        row['attempt_count']+=1
        self._update(row['receipt_id'],attempt_count=row['attempt_count'])
        try:
            if not row['file_uploaded']:
                uploaded=self.client.upload_photo(profile['site_code'],row['file_id'],
                    row['canonical_filename'],data,row['source_sha256'])
                if (uploaded.get('id')!=row['file_id'] or
                        uploaded.get('kind')!='photo' or
                        uploaded.get('status')!='ready' or
                        type(uploaded.get('size_bytes')) is not int or
                        uploaded.get('size_bytes')!=row['source_size']):
                    self._update(row['receipt_id'],status='blocked',error_code='upload_receipt_mismatch')
                    return 'blocked'
                self._update(row['receipt_id'],file_uploaded=1,status='uploaded')
            payload={
                'id':row['request_id'],'location_id':profile['location_id'],
                'photo_file_id':row['file_id'],'captured_at':row['captured_at'],
                'schedule_id':profile['schedule_id'],'view_key':profile['view_key'],
                'mapping_version':profile['mapping_version'],
            }
            status,receipt=self.client.post_json(
                f'/api/v1/sites/{quote(profile["site_code"],safe="")}/daily-records',payload)
            if status not in {200,201} or receipt.get('candidate_id')!=row['request_id']:
                self._update(row['receipt_id'],status='blocked',error_code='intake_receipt_mismatch')
                return 'blocked'
            if staged_path:
                staged_path.unlink(missing_ok=True)
            self._update(row['receipt_id'],status='enqueued',next_attempt_at=None,error_code=None,
                         daily_record_id=receipt.get('daily_record_id'),
                         candidate_id=receipt.get('candidate_id'),staged_path=None)
            return 'enqueued'
        except APIError as exc:
            return self._handle_api_error(row,exc)
        except (ConnectionError,TimeoutError):
            return self._transient_failure(row,'network_error')

    def archive_photo(self, profile, source):
        """Archive a stable input independently of API intake; return its manifest or None."""
        if profile not in self.profiles or not profile.get('enabled'):
            raise ProfileBlocked('archive_profile_unconfirmed')
        source=Path(source)
        folder=self.inbox_root/profile['site_code']/profile['view_key']
        if (self.inbox_root.is_symlink() or folder.parent.is_symlink() or folder.is_symlink()
                or not _source_is_inside(source,self.inbox_root,folder)
                or source.suffix.lower() not in SUPPORTED_SUFFIXES or source.name.startswith('.')):
            raise PermanentInputError('unsafe_archive_source')
        captured=datetime.fromisoformat(parse_captured_at(source.name,profile))
        info=source.stat(follow_symlinks=False)
        if (self._now().timestamp()-info.st_mtime < int(profile.get('stable_seconds',300))
                or captured.astimezone(timezone.utc)>self._now().astimezone(timezone.utc)):
            return None
        if self.spool_root.is_symlink():
            raise OSError('archive spool symlink')
        archive=self.spool_root
        for part in ('daily-archive',profile['site_code'],profile['view_key'],captured.date().isoformat()):
            archive=archive/part
            if archive.is_symlink():
                raise OSError('archive path symlink')
            archive.mkdir(exist_ok=True,mode=0o700)
            if archive.is_symlink() or not archive.resolve().is_relative_to(self.spool_root.resolve()):
                raise OSError('unsafe archive path')
        lock_path=self.spool_root/'daily-archive.lock'
        if lock_path.is_symlink():
            raise OSError('archive lock symlink')
        lock=_acquire_process_lock(lock_path)
        temp=archive/('.snapshot-'+uuid4().hex)
        manifest=archive/'manifest.json'
        manifest_temp=archive/('.manifest-'+uuid4().hex)
        try:
            previous=None
            if manifest.is_symlink():
                raise OSError('archive manifest symlink')
            if manifest.exists():
                try:
                    previous=json.loads(manifest.read_text(encoding='utf-8'))
                    old_name=previous['filename']
                    old=archive/old_name
                    old_time=datetime.fromisoformat(previous['captured_at'])
                    if (not re.fullmatch(r'[0-9a-f]{64}\.(?:jpg|png|webp)',old_name)
                            or old.is_symlink() or not old.is_file() or old_time.utcoffset() is None
                            or previous['site_code']!=profile['site_code'] or previous['view_key']!=profile['view_key']
                            or previous['observation_date']!=captured.date().isoformat()
                            or old.stat().st_size!=previous['size_bytes']
                            or old_name.split('.')[0]!=previous['sha256']
                            or _source_sha256(old)!=previous['sha256']):
                        raise ValueError('invalid archive manifest')
                except (KeyError, TypeError, ValueError, UnicodeError) as exc:
                    raise OSError('invalid archive manifest') from exc
                if captured <= old_time:
                    for orphan in archive.iterdir():
                        if (orphan.name!=old_name and re.fullmatch(r'[0-9a-f]{64}\.(?:jpg|png|webp)',orphan.name)
                                and not orphan.is_symlink() and orphan.is_file()):
                            orphan.unlink(missing_ok=True)
                    return previous
            free=shutil.disk_usage(self.spool_root).free
            if free < self.min_free_bytes + info.st_size:
                raise OSError(errno.ENOSPC,'Insufficient space for daily archive.')
            sha,size=_snapshot(source,temp,free_bytes=free,min_free_bytes=self.min_free_bytes)
            filename=sha+SUPPORTED_SUFFIXES[source.suffix.lower()]
            final=archive/filename
            if final.is_symlink():
                raise OSError('archive photo symlink')
            os.replace(temp,final)
            result={'site_code':profile['site_code'],'view_key':profile['view_key'],
                    'observation_date':captured.date().isoformat(),'captured_at':captured.isoformat(),
                    'source_filename':source.name,'filename':filename,'sha256':sha,'size_bytes':size}
            with open(manifest_temp,'x',encoding='utf-8') as out:
                os.chmod(manifest_temp,0o600)
                json.dump(result,out,ensure_ascii=False,sort_keys=True)
                out.flush(); os.fsync(out.fileno())
            os.replace(manifest_temp,manifest)
            if os.name!='nt':
                fd=os.open(archive,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
                try: os.fsync(fd)
                finally: os.close(fd)
            for old in archive.iterdir():
                if (old.name!=filename and re.fullmatch(r'[0-9a-f]{64}\.(?:jpg|png|webp)',old.name)
                        and not old.is_symlink() and old.is_file()):
                    old.unlink(missing_ok=True)
            return result
        finally:
            temp.unlink(missing_ok=True)
            manifest_temp.unlink(missing_ok=True)
            lock.close()

    def run_once(self):
        summary={key:0 for key in ('enqueued','blocked','rejected','retry_wait','skipped','disk_full')}
        summary['archive_failures']=0
        routed=route_flat_inbox(self.inbox_root,self.profiles,now=self._now())
        summary.update(flat_routed=routed['routed'],flat_skipped=routed['skipped'],
                       flat_conflicts=routed['conflicts'])
        for profile in self.profiles:
            if not profile['enabled']:
                continue
            folder=self.inbox_root/profile['site_code']/profile['view_key']
            site_folder=self.inbox_root/profile['site_code']
            if self.inbox_root.is_symlink() or site_folder.is_symlink() or folder.is_symlink():
                LOG.error('ingress_profile_blocked site=%s reason=inbox_path_symlink',profile['site_code'])
                summary['blocked']+=1
                continue
            site_folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            folder.mkdir(parents=True,exist_ok=True,mode=0o700)
            sources=[source for source in sorted(folder.iterdir())
                     if not source.is_symlink() and source.is_file() and
                     not source.name.startswith('.') and not source.name.endswith('.part')]
            if not sources:
                continue
            archive_days={}
            now=self._now()
            for source in sources:
                try:
                    if source.suffix.lower() not in SUPPORTED_SUFFIXES:
                        continue
                    captured=datetime.fromisoformat(parse_captured_at(source.name,profile))
                    info=source.stat(follow_symlinks=False)
                    if (not stat.S_ISREG(info.st_mode) or
                            now.timestamp()-info.st_mtime<int(profile.get('stable_seconds',300)) or
                            captured.astimezone(timezone.utc)>now.astimezone(timezone.utc)):
                        continue
                    key=captured.date()
                    previous=archive_days.get(key)
                    if previous is None or (captured,source.name)>(previous[0],previous[1].name):
                        archive_days[key]=(captured,source)
                except ValueError:
                    # Leave malformed inputs to the normal intake path.
                    continue
                except OSError as exc:
                    summary['archive_failures']+=1
                    LOG.warning('daily_archive_deferred site=%s source=%s error=%s',
                                profile['site_code'],source.name,type(exc).__name__)
                    continue
            for _,source in (archive_days[key] for key in sorted(archive_days)):
                try:
                    self.archive_photo(profile,source)
                except (OSError, ValueError, RuntimeError) as exc:
                    summary['archive_failures']+=1
                    LOG.warning('daily_archive_deferred site=%s source=%s error=%s',
                                profile['site_code'],source.name,type(exc).__name__)
            if profile.get('hourly_sampling'):
                samples=[]
                unsampled=[]
                for source in sources:
                    try:
                        captured_at=datetime.fromisoformat(parse_captured_at(source.name,profile))
                    except ValueError:
                        # Preserve malformed filenames for the normal rejection path.
                        unsampled.append(source)
                        continue
                    samples.append(PhotoSample(source,captured_at,source.stat().st_mtime))
                selected=select_latest_stable_by_hour(
                    samples, now=self._now(),
                    stable_seconds=int(profile.get('stable_seconds',300)))
                selected_paths={sample.path for sample in selected}
                sources=unsampled+[source for source in sources if source in selected_paths]
                if not sources:
                    continue
            try:
                self._ensure_profile_ready(profile)
            except APIError as exc:
                if exc.status in {401,403,404,409,413,422}:
                    summary['blocked']+=1
                elif exc.status==429 or exc.status>=500:
                    summary['retry_wait']+=1
                else:
                    summary['blocked']+=1
                LOG.warning('ingress_profile_preflight site=%s status=%s',
                            profile['site_code'],exc.status)
                continue
            except (ConnectionError,TimeoutError):
                summary['retry_wait']+=1
                LOG.warning('ingress_profile_preflight site=%s reason=network_error',profile['site_code'])
                continue
            site_paused=False
            for source in sources:
                if site_paused:
                    summary['skipped']+=1
                    continue
                try:
                    outcome=self._process_file(profile,source)
                except sqlite3.OperationalError:
                    LOG.exception('ingress_ledger_error site=%s',profile['site_code'])
                    summary['disk_full']+=1
                    break
                except OSError as exc:
                    if exc.errno==errno.ENOSPC:
                        LOG.exception('ingress_disk_or_spool_error site=%s',profile['site_code'])
                        summary['disk_full']+=1
                        break
                    LOG.error('ingress_input_deferred site=%s error=%s',
                              profile['site_code'],type(exc).__name__)
                    summary['retry_wait']+=1
                    continue
                if outcome=='pause_site':
                    site_paused=True
                    summary['blocked']+=1
                elif outcome in summary:
                    summary[outcome]+=1
                else:
                    summary['skipped']+=1
        return summary


def _acquire_process_lock(path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    stream=open(path,'a+b')
    try:
        os.chmod(path,0o600)
    except OSError:
        pass
    if path.stat().st_size==0:
        stream.write(b'0')
        stream.flush()
    stream.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except (OSError,BlockingIOError):
        stream.close()
        raise RuntimeError('Vision photo ingress is already running.') from None
    return stream


def main():
    logging.basicConfig(level=os.environ.get('ALO_VISION_LOG_LEVEL','INFO').upper(),
                        format='%(asctime)s %(levelname)s %(name)s %(message)s')
    os.umask(0o077)
    state_root=Path(os.environ.get('ALO_VISION_INGRESS_STATE','/var/lib/alo-vision/ingress'))
    inbox_root=Path(os.environ.get('ALO_VISION_INBOX','/var/lib/alo-vision/inbox'))
    parser=argparse.ArgumentParser(description='Inbox-to-API Vision photo intake worker.')
    parser.add_argument('--once',action='store_true',help='process one scan cycle and exit')
    parser.add_argument('--retry-blocked-receipt',help='retry a reviewed blocked receipt UUID once')
    args=parser.parse_args()
    lock=_acquire_process_lock(state_root/'ingress.lock')
    try:
        config_path=os.environ.get('ALO_VISION_INGRESS_CONFIG','/etc/alo-vision/ingress.json')
        profiles=load_config(config_path)
        token=_read_token()
        client=APIClient(os.environ.get('ALO_VISION_API_BASE','http://127.0.0.1:8002'),token)
        ingress=PhotoIngress(inbox_root=inbox_root,spool_root=state_root/'spool',
            ledger_path=state_root/'receipts.sqlite3',profiles=profiles,client=client)
        staging=state_root/'spool'/'staging'
        staging.mkdir(parents=True,exist_ok=True,mode=0o700)
        for item in staging.iterdir():
            if not item.is_symlink() and item.is_file():
                item.unlink(missing_ok=True)
        interval=int(os.environ.get('ALO_VISION_INGRESS_POLL_SECONDS','10'))
        if not 5<=interval<=60:
            raise ValueError('ALO_VISION_INGRESS_POLL_SECONDS must be between 5 and 60.')
        if args.retry_blocked_receipt:
            ingress.retry_blocked_receipt(args.retry_blocked_receipt)
            print(json.dumps(ingress.run_once(),sort_keys=True))
            return
        if args.once:
            print(json.dumps(ingress.run_once(),sort_keys=True))
            return
        while True:
            summary=ingress.run_once()
            if any(summary.values()):
                LOG.info('ingress_cycle %s',json.dumps(summary,sort_keys=True))
            time.sleep(interval)
    finally:
        lock.close()


if __name__=='__main__':
    main()
