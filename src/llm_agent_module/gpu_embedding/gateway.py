#!/usr/bin/env python3
"""Fixed-protocol, on-demand BGE service. No user supplied commands or URLs."""
import fcntl,json,os,re,shlex,subprocess,sys,time,urllib.request
from pathlib import Path
ROOT=Path.home()/'.aloha-bge-search'

def state():
    try: return json.loads((ROOT/'state.json').read_text())
    except (OSError,ValueError): return {}

def running(s):
    job=str(s.get('job_id',''))
    if not re.fullmatch(r'\d{1,16}',job):return False
    r=subprocess.run(['squeue','-h','-j',job,'-o','%T'],capture_output=True,text=True,timeout=5)
    return r.returncode==0 and bool(r.stdout.strip())

def reply(value):
    print(json.dumps(value,separators=(',',':')));raise SystemExit(0)

def main():
    if os.getenv('SSH_ORIGINAL_COMMAND','').strip()!='aloha-bge-gateway': reply({'state':'denied'})
    request=json.loads(sys.stdin.buffer.read(96000))
    action=request.get('action')
    if action not in {'status','embed'}:reply({'state':'denied'})
    value=request.get('input')
    if action=='embed' and (not isinstance(value,str) or not 1<=len(value)<=6000):reply({'state':'denied'})
    c=json.loads((ROOT/'config.json').read_text())
    with (ROOT/'gateway.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        s=state()
        if not running(s):
            if action=='status':reply({'state':'stopped'})
            cmd=['sbatch','--parsable','--partition='+c['partition'],'--cpus-per-task=2','--mem=6G',
                 '--time=00:30:00','--job-name=aloha-bge-search','--output='+str(ROOT/'slurm-%j.log'),
                 '--wrap','python3 '+shlex.quote(str(ROOT/'server.py'))]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
            job=result.stdout.strip().split(';')[0]
            if result.returncode or not re.fullmatch(r'\d{1,16}',job):reply({'state':'unavailable'})
            # Avoid overwriting a server that starts unusually quickly.
            if str(state().get('job_id',''))!=job:
                p=ROOT/'state.json';t=p.with_suffix('.gateway-new')
                t.write_text(json.dumps({'state':'starting','job_id':job}))
                os.chmod(t,0o600);os.replace(t,p)
            (ROOT/'last_activity').touch()
            reply({'state':'starting'})
        if action=='status':reply({'state':s.get('state','starting')})
        if s.get('state')!='ready':reply({'state':'starting'})
        node=s.get('node','');port=s.get('port',0)
        if not re.fullmatch(r'[A-Za-z0-9.-]{1,253}',node) or not isinstance(port,int) or not 1<=port<=65535:reply({'state':'unavailable'})
        body=json.dumps({'model':'bge-m3','input':value,'encoding_format':'float'}).encode()
        token=(ROOT/'api_key').read_text().strip()
        call=urllib.request.Request('http://'+node+':'+str(port)+'/v1/embeddings',data=body,
            headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
        (ROOT/'last_activity').touch()
        with urllib.request.urlopen(call,timeout=8) as response:data=json.load(response)
        vector=data['data'][0]['embedding']
        if not isinstance(vector,list) or len(vector)!=1024:reply({'state':'unavailable'})
        reply({'state':'ready','embeddings':[vector]})

if __name__=='__main__':
    try:main()
    except Exception:reply({'state':'unavailable'})
