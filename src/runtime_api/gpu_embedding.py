"""Purpose-limited pinned SSH transport for the independent BGE embedding service."""
import json, os, re, subprocess
from pathlib import Path

class EmbeddingUnavailable(RuntimeError):
    pass

def request_embedding(value, timeout):
    host=os.getenv('ALO_QWEN_GPU_HOST','').strip()
    user=os.getenv('ALO_QWEN_GPU_USER','').strip()
    key=os.getenv('ALO_BGE_GPU_KEY_PATH','').strip()
    known=os.getenv('ALO_QWEN_GPU_KNOWN_HOSTS','').strip()
    try: port=int(os.getenv('ALO_QWEN_GPU_PORT','10000'))
    except ValueError: raise EmbeddingUnavailable('Invalid embedding connection')
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}',host) or
        not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,63}',user) or not 1<=port<=65535 or
        not key or not known or not Path(key).is_file() or not Path(known).is_file()):
        raise EmbeddingUnavailable('Embedding connection is not configured')
    command=['ssh','-i',key,'-p',str(port),'-o','UserKnownHostsFile='+known,
        '-o','StrictHostKeyChecking=yes','-o','BatchMode=yes','-o','IdentitiesOnly=yes',
        '-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no',
        '-o','RequestTTY=no','-o','ConnectTimeout=2','-o','LogLevel=ERROR',
        user+'@'+host,'aloha-bge-gateway']
    try:
        result=subprocess.run(command,input=json.dumps({'action':'embed','input':value[:6000]}).encode(),
            capture_output=True,timeout=timeout,check=False)
        if result.returncode or len(result.stdout)>131072: raise EmbeddingUnavailable('Embedding gateway unavailable')
        reply=json.loads(result.stdout)
        if reply.get('state')!='ready': raise EmbeddingUnavailable('Embedding model is preparing')
        return reply['embeddings'][0]
    except (OSError,subprocess.TimeoutExpired,ValueError,KeyError,IndexError,TypeError) as exc:
        raise EmbeddingUnavailable('Embedding gateway unavailable') from exc
