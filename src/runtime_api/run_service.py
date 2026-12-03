import os
import sys
from pathlib import Path


password = Path(os.environ["CREDENTIALS_DIRECTORY"], "db_password").read_text(encoding="utf-8")
if not password or "\0" in password:
    raise SystemExit("Invalid database credential")
os.environ["DB_PASSWORD"] = password
os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "main:app",
                        "--host", "127.0.0.1", "--port", "8000"])
