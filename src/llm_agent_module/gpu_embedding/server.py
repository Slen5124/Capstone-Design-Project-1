#!/usr/bin/env python3
"""Dedicated Slurm CPU embedding process with an idle timeout, separate from Qwen."""
import json,os,socket,subprocess,time,urllib.request
from pathlib import Path
ROOT=Path.home()/'.aloha-bge-search'
c=json.loads((ROOT/'config.json').read_text())
job=os.environ['SLURM_JOB_ID']
sock=socket.socket();sock.bind(('0.0.0.0',0));port=sock.getsockname()[1];sock.close()
def mark(phase):
    p=ROOT/'state.json';t=p.with_suffix('.new')
    t.write_text(json.dumps({'state':phase,'job_id':job,'node':socket.gethostname(),'port':port}))
    os.chmod(t,0o600);os.replace(t,p)
env=dict(os.environ,LD_LIBRARY_PATH=c['library_path'],CUDA_VISIBLE_DEVICES='')
mark('starting')
command=[c['llama_server'],'-m',str(ROOT/'bge-m3.gguf'),'--embedding','--pooling','cls',
    '-ngl','0','-t','2','-c','8192','-b','8192','-ub','8192','-np','1','--host','0.0.0.0',
    '--port',str(port),'--api-key-file',str(ROOT/'api_key'),'--log-disable']
try:
    with (ROOT/'server.log').open('ab') as log:
        os.chmod(ROOT/'server.log',0o600)
        process=subprocess.Popen(command,stdout=log,stderr=log,env=env)
        for _ in range(60):
            if process.poll() is not None:raise RuntimeError('Embedding server stopped')
            try:
                urllib.request.urlopen('http://127.0.0.1:'+str(port)+'/health',timeout=1)
                mark('ready');break
            except OSError:time.sleep(1)
        else:raise RuntimeError('Embedding startup timeout')
        (ROOT/'last_activity').touch()
        while process.poll() is None:
            if time.time()-(ROOT/'last_activity').stat().st_mtime>600:break
            mark('ready')
            time.sleep(5)
finally:
    if 'process' in locals() and process.poll() is None:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill()
    mark('stopped')
