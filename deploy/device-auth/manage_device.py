"""Root-only enrollment/revocation of approved public client certificates."""
import argparse,json,os,re,subprocess,tempfile,fcntl
from datetime import datetime,timezone
from pathlib import Path
from device_auth_config import inspect_certificate,render_gate

ROOT=Path('/etc/alo-device-auth')
GATE=Path('/etc/nginx/snippets/alo-device-gate.conf')

def atomic(path,data):
    descriptor,name=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(descriptor,'wb') as stream:stream.write(data)
        os.chmod(name,0o600);os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def main():
    if os.geteuid()!=0:raise SystemExit('Run with sudo; this tool accepts only administrator-approved public certificates.')
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    registration=sub.add_parser('register');registration.add_argument('--certificate',required=True);registration.add_argument('--label',required=True)
    revocation=sub.add_parser('disable');revocation.add_argument('--sha256',required=True)
    args=parser.parse_args()
    assert ROOT.is_dir() and not ROOT.is_symlink() and ROOT.stat().st_uid==0
    with (ROOT/'.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        update_registry(args)

def update_registry(args):
    registry_path=ROOT/'registry.json';before=registry_path.read_bytes();registry=json.loads(before)
    if args.action=='register':
        if not re.fullmatch('[A-Za-z0-9_-]{1,40}',args.label):raise SystemExit('Invalid device label')
        source=Path(args.certificate)
        if source.is_symlink() or not source.is_file() or source.stat().st_size>16384:raise SystemExit('Expected a bounded public certificate file')
        item=inspect_certificate(source.read_bytes());item.update(label=args.label,registered_at=datetime.now(timezone.utc).isoformat())
        old=next((r for r in registry['devices'] if r['sha256']==item['sha256']),None)
        if old:raise SystemExit('Already registered; disabled identities are not silently re-enabled.')
        registry['devices'].append(item)
    else:
        if not re.fullmatch('[a-f0-9]{64}',args.sha256):raise SystemExit('Expected complete SHA256 fingerprint')
        item=next((r for r in registry['devices'] if r['sha256']==args.sha256),None)
        if item is None:raise SystemExit('Unknown registered identity')
        item['enabled']=False;item['disabled_at']=datetime.now(timezone.utc).isoformat()
    gate=render_gate(registry['devices']).encode();bundle=''.join(row['pem'] for row in registry['devices']).encode('ascii')
    if not bundle:raise SystemExit('Retain disabled public certificates so the TLS verifier remains configured.')
    paths=[registry_path,ROOT/'trust.pem',GATE];saved={p:p.read_bytes() for p in paths}
    backup=Path('/var/backups/alo-device-auth')/datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True,mode=0o700)
    for p,data in saved.items():(backup/(p.name+'.before')).write_bytes(data)
    try:
        if registry_path.read_bytes()!=before:raise RuntimeError('Registry changed concurrently')
        atomic(ROOT/'trust.pem',bundle);atomic(GATE,gate);atomic(registry_path,json.dumps(registry,indent=2).encode())
        check=subprocess.run(['nginx','-t'],capture_output=True,text=True)
        if check.returncode:raise RuntimeError('nginx rejected updated device configuration')
        subprocess.run(['systemctl','reload','nginx'],check=True)
    except BaseException:
        for p,data in saved.items():atomic(p,data)
        subprocess.run(['nginx','-t'],capture_output=True,check=True)
        subprocess.run(['systemctl','reload','nginx'],check=True)
        raise
    print(json.dumps({'action':args.action,'label':item['label'],'sha256':item['sha256'],'enabled':item['enabled'],'backup':str(backup)}))

if __name__=='__main__':main()
