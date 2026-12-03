"""Run this directory separately: its contracts target the operating API snapshot."""
import os,sys
from pathlib import Path
os.environ.setdefault('ALO_DATABASE_URL','sqlite://')
os.environ.pop('ALO_ENABLE_COPILOT',None)
ROOT=Path(__file__).resolve().parents[2]
for folder in ['src/reporting','src/vision','src/portal','src/runtime_api']:
    sys.path.insert(0,str(ROOT/folder))
