"""One-off operator job: use the API to import only the five user-approved ZIPs."""
import json
import hashlib
import shutil
import time
import urllib.request

BASE = "http://127.0.0.1:8000"
EXPECTED_IDS_SHA256 = "33dabecafd37525565cb8ed24430a3715d6e53e0ae55d78bb3b51c33b897b2ed"


def api(path, method="GET"):
    request = urllib.request.Request(BASE + path, data=b"" if method == "POST" else None, method=method)
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)


sources = api("/drive/sources")
source_ids_hash = hashlib.sha256("\n".join(sorted(row["id"] for row in sources)).encode()).hexdigest()
if len(sources) != 5 or source_ids_hash != EXPECTED_IDS_SHA256:
    raise SystemExit("Source allowlist differs from the five approved files")
if api("/drive/connection")["verified_sources"] != 5:
    raise SystemExit("Drive connection verification failed")
rows = api("/drive/transfers")
if any(row["status"] == "pending" for row in rows):
    raise SystemExit("Another transfer is already running")
ready = {row["relative_path"] for row in rows if row["status"] == "ready"}
remaining = sum(row["size_bytes"] for row in sources if row["relative_path"] not in ready)
if shutil.disk_usage("/home/ubuntu/alo-data").free < remaining + 5 * 1024**3:
    raise SystemExit("Insufficient storage for all remaining ZIPs plus reserve")
for number, source in enumerate(sources, 1):
    result = api("/drive/transfers/" + source["id"], "POST")
    file_id = result["file_id"]
    print(f"Transfer {number}/5 accepted: {result['state']}", flush=True)
    deadline = time.monotonic() + 4 * 3600
    while True:
        row = next((r for r in api("/drive/transfers") if r["id"] == file_id), None)
        if row is None or row["status"] == "failed":
            raise SystemExit(f"Transfer {number}/5 failed; remaining transfers not started")
        if row["status"] == "ready":
            if row["size_bytes"] != source["size_bytes"] or not row["sha256"]:
                raise SystemExit("Ready file metadata does not match expected size/checksum")
            print(f"Transfer {number}/5 verified ready", flush=True)
            break
        if time.monotonic() >= deadline:
            raise SystemExit("Transfer polling deadline exceeded; check the API before retrying")
        time.sleep(30)
print("All five ZIPs verified ready; archives remain compressed", flush=True)
