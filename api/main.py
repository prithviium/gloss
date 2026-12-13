"""HTTP API and web pages. Run: uvicorn api.main:app --no-access-log"""

import asyncio
import html
import logging
import os
import statistics
import time
import unicodedata
from collections import deque
from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from analysis.analyser import analyse
from api.limits import RateLimiter
from api.sample import DOCUMENTS
from query.engine import MAX_CHARS, Engine
from query.memory_index import MemoryIndex

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
RESULTS = ROOT / "eval" / "results"
CSP = ("default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; frame-ancestors 'none'")
log = logging.getLogger("uvicorn.error")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status)


def highlight(text: str, q: str) -> str:
    """HTML-escaped full text with <mark> around words the query searched for."""
    terms = {t.term for t in analyse(q) if not t.stop}
    text = unicodedata.normalize("NFKC", text)  # token offsets refer to this form
    parts, cursor = [], 0
    for t in analyse(text):
        if not t.stop and t.term in terms:
            parts += [html.escape(text[cursor:t.start]),
                      f"<mark>{html.escape(text[t.start:t.end])}</mark>"]
            cursor = t.end
    return "".join(parts) + html.escape(text[cursor:])


def sample_engine() -> Engine:
    snippet = None
    if find_spec("query.snippets"):  # snippets are empty until that module is merged
        from query.snippets import snippet
    return Engine(MemoryIndex(DOCUMENTS), snippet=snippet)


def create_app(engine=None, limiter: RateLimiter | None = None,
               timeout: float = 2.0) -> FastAPI:
    engine = engine or sample_engine()
    # Raise GLOSS_RATE_LIMIT to run eval/latency.py against a local server.
    limiter = limiter or RateLimiter(limit=int(os.environ.get("GLOSS_RATE_LIMIT", 30)))
    latencies: deque[float] = deque(maxlen=1000)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def limit(request: Request) -> None:
        # Behind a proxy, run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>.
        if not limiter.allow(request.client.host if request.client else "unknown"):
            raise ApiError(429, "rate_limited", "Too many searches from this connection. "
                           "Wait a minute, then search again.")

    async def timed(work, *args, **kwargs):
        # shortcut: a thread can't be killed, so timed-out work still runs to the end; move
        # the engine to worker processes if slow queries ever pile up.
        try:
            return await asyncio.wait_for(asyncio.to_thread(work, *args, **kwargs), timeout)
        except TimeoutError:
            raise ApiError(503, "timeout", "Search took too long. Try again in a moment.")

    @app.exception_handler(ApiError)
    def api_error(request: Request, exc: ApiError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, exc: RequestValidationError):
        return _error(400, "bad_request", "That request isn't valid.")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        # Path only: the query string holds the query text, which is never logged.
        log.info("%s path=%r status=%d ms=%.1f results=%s",
                 datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000,
                 getattr(request.state, "results", "-"))
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/search", dependencies=[Depends(limit)])
    async def search(request: Request, q: str = "", k: int = Query(10, ge=1, le=100),
               mode: Literal["or", "and"] = "or", page: int = Query(1, ge=1, le=10)):
        if not q.strip():
            raise ApiError(400, "empty", "Type a word or phrase to search.")
        start = time.perf_counter()
        try:
            response = await timed(engine.search, q, k=k, mode=mode, page=page)
        except ValueError as error:  # the other parameters are validated above: length limits
            raise ApiError(400, "too_long", f"{error} Shorten it and search again.")
        finally:  # slow and failed searches count towards the latency figures too
            latencies.append((time.perf_counter() - start) * 1000)
        request.state.results = len(response["results"])
        return response

    @app.get("/api/doc/{doc_id}", dependencies=[Depends(limit)])
    async def document(doc_id: int, q: str = ""):
        if len(q) > MAX_CHARS:
            raise ApiError(400, "too_long", f"Queries are limited to {MAX_CHARS} characters. "
                           "Shorten it and search again.")
        if not 0 <= doc_id < engine.reader.num_docs:
            raise ApiError(404, "not_found", "There is no article with that number.")

        def load() -> dict:
            doc = engine.reader.doc(doc_id)
            return {"doc_id": doc.doc_id, "title": doc.title, "url": doc.url, "body": doc.body,
                    "body_html": highlight(doc.body, q)}

        return await timed(load)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "index_version": "sample", "doc_count": engine.reader.num_docs}

    @app.get("/api/stats")
    def stats():
        cuts = statistics.quantiles(latencies, n=20, method="inclusive") \
            if len(latencies) > 1 else None
        only = latencies[0] if latencies else None
        return {
            "index_bytes": None, "searches": len(latencies),
            "median_ms": statistics.median(latencies) if latencies else None,
            "p95_ms": cuts[-1] if cuts else only,
        }

    def page_file(name: str):
        return lambda: FileResponse(WEB / name)

    for path in ("/", "/search", "/doc/{doc_id}"):
        app.get(path)(page_file("index.html"))
    app.get("/how-it-was-measured")(page_file("eval.html"))
    app.mount("/static", StaticFiles(directory=WEB), name="static")
    if RESULTS.is_dir():
        app.mount("/results", StaticFiles(directory=RESULTS), name="results")
    return app


app = create_app()
