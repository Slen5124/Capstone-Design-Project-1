"""Always-on queue consumer. Idle queues do not call an external model."""
import os,sys,time,signal
from pathlib import Path
from sqlalchemy import MetaData,Table

def main():
    base=Path('/home/ubuntu/alo-backend')
    os.environ['DB_PASSWORD']=Path('/etc/alo-backend/db_password').read_text().strip()
    os.environ['ALO_STORAGE_ROOT']='/home/ubuntu/alo-data'
    # The release may contain a compatibility db.py; use the same base engine as live_entry.
    sys.path.insert(0,str(base))
    from db import engine
    sys.path.pop(0)
    from project_service import ProjectService
    from schedule_jobs import run_one
    m=MetaData()
    names=['sites','users','organizations','site_memberships','files','schedules','schedule_sources','schedule_tasks']
    tables={n:Table(n,m,autoload_with=engine,resolve_fks=False) for n in names}
    s=ProjectService(engine,tables,[],os.environ['ALO_STORAGE_ROOT']);running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    while running:
        for p in s.root.glob('sites/*/schedule-inbox/*/job.json'):
            if not running:break
            try:run_one(s,tables,p.parent)
            except Exception as e:print('Schedule queue error:',type(e).__name__,flush=True)
        for _ in range(20):
            if not running:break
            time.sleep(.25)
    engine.dispose()
if __name__=='__main__':main()
