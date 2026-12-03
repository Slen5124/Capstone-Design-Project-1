"""Read-only inspection of expired archives; never authorizes deletion."""
import argparse
import json
import sys
import runpy

from sqlalchemy import MetaData

from project_service import ProjectService
from project_vision_retention import purge_expired_archives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    sys.path.insert(0, '/home/ubuntu/alo-backend')
    engine = runpy.run_path('/home/ubuntu/alo-backend/project-api/current/live_entry.py')['engine']
    if engine.url.database != 'alo_db':
        raise ValueError('Unexpected archive database')
    metadata = MetaData()
    metadata.reflect(bind=engine)
    service = ProjectService(engine, metadata.tables, [], '/home/ubuntu/alo-data')
    for site in ['brea', 'las-vegas']:
        preview = purge_expired_archives(service, site, dry_run=True)
        print(json.dumps({'site_code':site,'execute':False,
            'eligible':len(preview['purged']),'purged':0,
            'skipped':len(preview['skipped'])}))


if __name__ == '__main__':
    main()
