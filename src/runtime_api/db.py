import os
from sqlalchemy import create_engine

# 개인별 비밀 저장소에서 개발용 연결 값을 제공한다.
engine = create_engine(os.environ["ALO_DATABASE_URL"], pool_pre_ping=True)

from sqlalchemy import MetaData, Table
metadata=MetaData()

def load_tables(connection):
    # Reuse the installed schema; this never creates or alters tables.
    for name in ("files", "sites", "locations", "schedules", "schedule_sources", "schedule_tasks",
                 "schedule_task_locations", "gt_datasets", "model_versions", "daily_records", "weekly_reports",
                 "question_archives"):
        Table(name, metadata, autoload_with=connection, resolve_fks=False)
    return metadata.tables
