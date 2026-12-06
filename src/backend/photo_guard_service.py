"""Private Unix-socket photo guard; never accepts client-supplied paths."""
import asyncio
import base64
import os
from pathlib import Path
import sys
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException, Request

from photo_guard import MAX_BYTES, GuardUnavailable, PhotoRejected, run_child

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_slots = BoundedSemaphore(2)


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.post('/inspect')
async def inspect(request: Request, expected_format: str = '', normalize: bool = False, mode: str = 'inspect'):
    if expected_format not in {'', 'JPEG', 'PNG', 'WEBP'} or mode not in {'inspect', 'normalize', 'preview', 'quality'}:
        raise HTTPException(422, 'Unsupported photo options.')
    if normalize:
        mode = 'normalize'
    if sys.platform != 'linux' and os.environ.get('ALO_PHOTO_GUARD_DEV_CHILD') != '1':
        raise HTTPException(503, 'Photo sandbox is unavailable.')
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, 'Photo inspection is busy.')
    try:
        async def read_body():
            source = bytearray()
            async for chunk in request.stream():
                if len(source) + len(chunk) > MAX_BYTES:
                    raise HTTPException(422, 'Photo exceeds 20 MiB.')
                source.extend(chunk)
            if not source:
                raise HTTPException(422, 'Empty photo.')
            return bytes(source)
        source = await asyncio.wait_for(read_body(), timeout=10)
        root = os.environ.get('ALO_PHOTO_GUARD_JOBS')
        if root:
            Path(root).mkdir(parents=True, exist_ok=True, mode=0o700)
        job = asyncio.create_task(asyncio.to_thread(run_child, source, expected_format or None, mode, root))
        try:
            result = await asyncio.shield(job)
        except asyncio.CancelledError:
            # Keep the slot until its bounded child exits, even if the caller leaves.
            await job
            raise
        if 'jpeg_bytes' in result:
            result['jpeg_base64'] = base64.b64encode(result.pop('jpeg_bytes')).decode('ascii')
        return result
    except PhotoRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    except (GuardUnavailable, asyncio.TimeoutError, OSError) as exc:
        raise HTTPException(503, 'Photo inspection unavailable.') from exc
    finally:
        _slots.release()
