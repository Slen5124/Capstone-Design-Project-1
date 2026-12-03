"""Optional pgvector index. Original archives remain the only source of chat text."""
import json
import logging
import math
import os
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

from sqlalchemy import Uuid, bindparam, text
from sqlalchemy.exc import SQLAlchemyError

LOGGER = logging.getLogger(__name__)
DIMENSIONS = 1024


class Unavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    url: str
    version: str
    timeout: float = 2.0
    max_distance: float = 0.5
    provider: str = 'http'


def config():
    if os.getenv('ALO_COPILOT_SEMANTIC_SEARCH') != '1':
        return None
    provider = os.getenv('ALO_COPILOT_EMBED_PROVIDER', 'http')
    if provider not in {'http', 'gpu'}:
        raise Unavailable('Invalid embedding provider')
    url = os.getenv('ALO_COPILOT_EMBED_URL', 'http://127.0.0.1:11434/api/embed')
    parts = urlsplit(url)
    if (parts.scheme not in {'http', 'https'} or not parts.hostname or parts.username or
            parts.password or parts.query or parts.fragment or
            (parts.scheme == 'http' and parts.hostname not in {'localhost', '127.0.0.1', '::1'})):
        raise Unavailable('Invalid embedding endpoint')
    # Change the version when model weights or text preparation change. Never mix spaces.
    version = os.getenv('ALO_COPILOT_EMBED_VERSION', '').strip()
    if not version or len(version) > 128:
        raise Unavailable('A versioned embedding space is required')
    try:
        timeout = float(os.getenv('ALO_COPILOT_EMBED_TIMEOUT', '2'))
        distance = float(os.getenv('ALO_COPILOT_EMBED_MAX_DISTANCE', '0.5'))
    except ValueError as exc:
        raise Unavailable('Invalid semantic search settings') from exc
    if not 0.1 <= timeout <= 10 or not 0 <= distance <= 1:
        raise Unavailable('Invalid semantic search settings')
    return Config(url, version, timeout, distance, provider)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_vector(value):
    if not isinstance(value, list) or len(value) != DIMENSIONS:
        raise Unavailable('Invalid embedding dimensions')
    try:
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in value):
            raise Unavailable('Invalid embedding values')
        norm = sum(v * v for v in value)
    except OverflowError as exc:
        raise Unavailable('Invalid embedding values') from exc
    if not math.isfinite(norm) or norm <= 0:
        raise Unavailable('Invalid embedding norm')
    return value


def embed(value, settings):
    if settings.provider == 'gpu':
        from gpu_embedding import request_embedding, EmbeddingUnavailable
        try:
            return validate_vector(request_embedding(value, settings.timeout))
        except EmbeddingUnavailable as exc:
            raise Unavailable('Embedding gateway unavailable') from exc
    request = Request(settings.url, data=json.dumps({
        'model': 'bge-m3', 'input': value[:6000], 'truncate': False, 'keep_alive': '5m',
    }).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
    try:
        # No proxy or redirect may forward private dialogue to an unexpected endpoint.
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=settings.timeout) as response:
            raw = response.read(131073)
        if len(raw) > 131072:
            raise Unavailable('Embedding response too large')
        vectors = json.loads(raw)['embeddings']
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise Unavailable('Invalid embedding response')
        return validate_vector(vectors[0])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Unavailable('Embedding service unavailable') from exc


def document_text(document):
    # Search history as history, not as evidence of current project status.
    return document['question'][:1500] + '\n' + document['answer'][:4500]


def scoped_connection(service):
    if service.engine.dialect.name != 'postgresql':
        raise Unavailable('Semantic index requires PostgreSQL')
    return service.engine.begin()


def db_limits(c):
    c.execute(text("SET LOCAL statement_timeout = '1500ms'"))
    c.execute(text("SET LOCAL lock_timeout = '300ms'"))


def candidates(service, scope, question, recent_ids):
    """Return IDs only; caller must check permissions, versions, and original files."""
    try:
        settings = config()
        if settings is None:
            return []
        # Probe before embedding so a missing migration doesn't wake/load a model.
        with scoped_connection(service) as c:
            db_limits(c)
            c.execute(text('SELECT 1 FROM copilot_search.turn_embeddings LIMIT 0'))
        vector = embed(question, settings)
        stmt = text('''SELECT turn_id, file_id, week_start
            FROM copilot_search.turn_embeddings
            WHERE scope = :scope AND embedding_version = :version
              AND turn_id NOT IN :recent
              AND embedding OPERATOR(public.<=>) CAST(:vector AS public.vector) <= :distance
            ORDER BY embedding OPERATOR(public.<=>) CAST(:vector AS public.vector), turn_id
            LIMIT 12''').bindparams(bindparam('recent', expanding=True, type_=Uuid()))
        with scoped_connection(service) as c:
            db_limits(c)
            rows = c.execute(stmt, {'scope': scope, 'version': settings.version,
                'recent': [UUID(str(value)) for value in recent_ids],
                'vector': json.dumps(vector), 'distance': settings.max_distance}).all()
        return [(str(row[0]), str(row[1]), str(row[2]) if row[2] else '') for row in rows]
    except (Unavailable, SQLAlchemyError, OSError, ValueError) as exc:
        # No credentials, dialogue, URLs or raw SQL exceptions in operational logs.
        LOGGER.warning('Semantic history search unavailable; using text search (%s)', type(exc).__name__)
        return []


def store(service, scope, document, file_id, settings):
    """Only the explicit indexing worker calls this; no embedding on chat save."""
    vector = embed(document_text(document), settings)
    with scoped_connection(service) as c:
        db_limits(c)
        c.execute(text('''INSERT INTO copilot_search.turn_embeddings
            (scope, turn_id, file_id, week_start, embedding_version, embedding)
            VALUES (:scope, :turn, :file, :week, :version, CAST(:vector AS public.vector))
            ON CONFLICT (scope, turn_id, embedding_version) DO UPDATE SET
              file_id = EXCLUDED.file_id, week_start = EXCLUDED.week_start,
              embedding = EXCLUDED.embedding, indexed_at = CURRENT_TIMESTAMP'''), {
                'scope': scope, 'turn': document['request_id'], 'file': str(file_id),
                'week': document['week_start'], 'version': settings.version, 'vector': json.dumps(vector)})
