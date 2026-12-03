"""Isolated AWS project API, reusing the existing DB connection and file store."""
import json, os, sys
from pathlib import Path

BASE = Path(os.environ.get('ALO_BACKEND_HOME', '/home/ubuntu/alo-backend'))
PRIVATE = BASE / 'project-api' / 'private.json'
config = json.loads(PRIVATE.read_text())
os.environ['DB_PASSWORD'] = Path('/etc/alo-backend/db_password').read_text().strip()
os.environ['ALO_API_IDENTITIES'] = json.dumps(config['identities'])
os.environ['ALO_STORAGE_ROOT'] = '/home/ubuntu/alo-data'
os.environ['ALO_PORTAL_REGISTRATION_ENABLED'] = '1'
os.environ['ALO_SCHEDULE_INTAKE_ENABLED'] = '1'
# Qwen credentials remain in the root-readable private configuration and are
# passed to the API process only at startup. They are never returned by an API.
qwen = config.get('qwen') or {}
for config_key, environment_key in (
    ('api_key', 'ALO_QWEN_API_KEY'),
    ('base_url', 'ALO_QWEN_BASE_URL'),
    ('model', 'ALO_QWEN_MODEL'),
):
    value = qwen.get(config_key)
    if isinstance(value, str) and value.strip():
        os.environ[environment_key] = value.strip()
gpu_qwen = config.get('qwen_gpu') or {}
for config_key, environment_key in (
    ('host', 'ALO_QWEN_GPU_HOST'),
    ('port', 'ALO_QWEN_GPU_PORT'),
    ('user', 'ALO_QWEN_GPU_USER'),
    ('key_path', 'ALO_QWEN_GPU_KEY_PATH'),
    ('known_hosts', 'ALO_QWEN_GPU_KNOWN_HOSTS'),
    ('remote_command', 'ALO_QWEN_GPU_REMOTE_COMMAND'),
):
    value = gpu_qwen.get(config_key)
    if isinstance(value, (str, int)) and str(value).strip():
        os.environ[environment_key] = str(value).strip()
if gpu_qwen:
    os.environ['ALO_COPILOT_PROVIDER'] = 'gpu'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime_api'))
from db import engine
# Backend modules are in the sibling backend directory in this checkout.
from project_app import create_app
app = create_app(engine=engine)
