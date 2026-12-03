import hashlib
from io import BytesIO
from uuid import uuid4

from PIL import Image
from test_operating_project_api import api, headers


def _upload_photo(client, color='linen'):
    output = BytesIO()
    Image.new('RGB', (1448, 1086), color).save(output, format='JPEG')
    data = output.getvalue()
    file_id = str(uuid4())
    response = client.post('/api/v1/sites/brea/files',
                           params={'file_id': file_id, 'filename': 'parallel.jpg'},
                           headers={**headers(), 'X-Content-SHA256': hashlib.sha256(data).hexdigest()},
                           content=data)
    assert response.status_code == 201
    return file_id, data


def _concurrent_database(api):
    # StaticPool shares one SQLite connection; real concurrent requests need
    # independent connections, as they have with PostgreSQL in production.
    from sqlalchemy import create_engine
    client, _, original, _, root = api
    engine = create_engine('sqlite:///' + (root / 'concurrent.sqlite').as_posix(),
                           connect_args={'check_same_thread': False}, pool_size=8, max_overflow=40)
    source, target = original.raw_connection(), engine.raw_connection()
    try:
        source.driver_connection.backup(target.driver_connection)
    finally:
        source.close()
        target.close()
    client.app.state.project_service.engine = engine
    return engine


def test_scoped_preview_preserves_original_and_checks_bytes_even_after_cache_hit(api):
    client, _, _, _, root = api
    image = Image.new('RGB', (1448, 1086), 'linen')
    out = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = 'private camera note'
    image.save(out, format='JPEG', exif=exif)
    original = out.getvalue()
    file_id = str(uuid4())
    path = '/api/v1/sites/brea/files'
    response = client.post(path, params={'file_id': file_id, 'filename': 'photo.jpg'},
                           headers={**headers(), 'X-Content-SHA256': hashlib.sha256(original).hexdigest()},
                           content=original)
    assert response.status_code == 201
    path += '/' + file_id
    for _ in range(2):
        preview = client.get(path, params={'preview': True}, headers=headers())
        assert preview.status_code == 200
        assert preview.headers['content-type'] == 'image/jpeg'
        assert preview.headers['cache-control'] == 'no-store'
        with Image.open(BytesIO(preview.content)) as small:
            assert small.size == (480, 640) and not small.getexif()
    assert client.get(path, headers=headers()).content == original
    assert client.get(path + '?preview=true').status_code == 401
    assert client.get(path.replace('/brea/', '/other/') + '?preview=true', headers=headers()).status_code == 403
    next(root.rglob(file_id + '_photo.jpg')).write_bytes(b'x' * len(original))
    assert client.get(path + '?preview=true', headers=headers()).status_code == 409


def test_simultaneous_same_photo_is_encoded_once(tmp_path, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    import project_files

    path = tmp_path / 'same.jpg'
    Image.new('RGB', (1448, 1086), 'linen').save(path)
    original_open = Image.open
    calls = []
    barrier = threading.Barrier(12)

    def slow_open(*args, **kwargs):
        if args[0] == path:
            calls.append(1)
            time.sleep(.1)
        return original_open(*args, **kwargs)

    monkeypatch.setattr(Image, 'open', slow_open)

    def request(_):
        barrier.wait(timeout=5)
        return project_files._photo_preview(path, 'same-photo-test')

    with ThreadPoolExecutor(max_workers=12) as pool:
        replies = list(pool.map(request, range(12)))
    assert len(calls) == 1
    assert all(reply == replies[0] for reply in replies)


def test_different_previews_can_be_generated_concurrently(api, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    client, _, _, _, _ = api
    first, _ = _upload_photo(client, 'linen')
    second, _ = _upload_photo(client, 'navy')
    engine = _concurrent_database(api)
    rendezvous = threading.Barrier(2)
    original_open = Image.open
    overlapped = []

    def coordinated_open(*args, **kwargs):
        if str(args[0]).endswith('_parallel.jpg'):
            try:
                rendezvous.wait(timeout=2)
                overlapped.append(1)
            except threading.BrokenBarrierError:
                pass
        return original_open(*args, **kwargs)

    monkeypatch.setattr(Image, 'open', coordinated_open)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda fid: client.get(
            f'/api/v1/sites/brea/files/{fid}?preview=true', headers=headers()), [first, second]))
    assert all(response.status_code == 200 for response in responses)
    engine.dispose()
    assert len(overlapped) == 2


def test_queued_photos_do_not_exhaust_general_api_threads(api, monkeypatch):
    import asyncio
    import threading
    import httpx

    client, _, _, _, _ = api
    file_id, _ = _upload_photo(client)
    engine = _concurrent_database(api)
    service = client.app.state.project_service
    original_verify = service.verify_bytes
    release = threading.Event()
    entered = threading.Event()

    def delayed_verify(row):
        entered.set()
        assert release.wait(timeout=10)
        return original_verify(row)

    monkeypatch.setattr(service, 'verify_bytes', delayed_verify)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),
                                     base_url='http://test') as parallel:
            photos = [asyncio.create_task(parallel.get(
                f'/api/v1/sites/brea/files/{file_id}?preview=true', headers=headers()))
                for _ in range(40)]
            try:
                assert await asyncio.to_thread(entered.wait, 2)
                await asyncio.sleep(.3)
                try:
                    sites = await asyncio.wait_for(parallel.get('/api/v1/sites', headers=headers()), 1)
                    responsive = sites.status_code == 200
                except asyncio.TimeoutError:
                    responsive = False
            finally:
                release.set()
                responses = await asyncio.gather(*photos)
            assert all(response.status_code == 200 for response in responses)
            assert responsive, 'Photo work exhausted the thread capacity for ordinary API reads'

    asyncio.run(scenario())
    engine.dispose()


def test_two_decode_limit_does_not_block_an_already_cached_photo(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import project_files

    paths = []
    for index in range(9):
        path = tmp_path / f'preview-{index}.jpg'
        Image.new('RGB', (1280, 960), 'linen').save(path)
        paths.append(path)
    warm = project_files._photo_preview(paths[0], 'warm')
    release, two_started = threading.Event(), threading.Event()
    lock = threading.Lock()
    active = 0
    peak = 0
    original_render = project_files._render_photo_preview

    def slow_render(path):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            if active == 2:
                two_started.set()
        try:
            assert release.wait(timeout=5)
            return original_render(path)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(project_files, '_render_photo_preview', slow_render)
    with ThreadPoolExecutor(max_workers=10) as pool:
        cold = [pool.submit(project_files._photo_preview, path, str(index))
                for index, path in enumerate(paths[1:])]
        try:
            assert two_started.wait(timeout=2)
            assert pool.submit(project_files._photo_preview, paths[0], 'warm').result(timeout=1) == warm
        finally:
            release.set()
            for result in cold:
                result.result(timeout=5)
    assert peak == 2
    assert not project_files._preview_pending
