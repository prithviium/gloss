"""HTTP API and web pages. Run: uvicorn api.main:app --no-access-log"""

import logging
import statistics
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.limits import RateLimiter
from api.stub import StubEngine

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
RESULTS = ROOT / "eval" / "results"
MAX_CHARS, MAX_WORDS = 512, 50
CSP = ("default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; frame-ancestors 'none'")
log = logging.getLogger("uvicorn.error")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": code, "message": message}, status)


def _check_query(q: str) -> None:
    if not q.strip():
        raise ApiError(400, "empty", "Type a word or phrase to search.")
    if len(q.split()) > MAX_WORDS:
        raise ApiError(400, "too_long",
                       "Queries are limited to 50 words. Shorten it and search again.")
    if len(q) > MAX_CHARS:
        raise ApiError(400, "too_long",
                       "Queries are limited to 512 characters. Shorten it and search again.")


def create_app(engine=None, limiter: RateLimiter | None = None) -> FastAPI:
    engine = engine or StubEngine()
    limiter = limiter or RateLimiter()
    latencies: deque[float] = deque(maxlen=1000)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def limit(request: Request) -> None:
        # Behind a proxy, run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>.
        if not limiter.allow(request.client.host if request.client else "unknown"):
            raise ApiError(429, "rate_limited", "Too many searches from this connection. "
                           "Wait a minute, then search again.")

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
    def search(request: Request, q: str = "", k: int = Query(10, ge=1, le=100),
               mode: Literal["or", "and"] = "or", page: int = Query(1, ge=1, le=10)):
        _check_query(q)
        start = time.perf_counter()
        response = engine.search(q, k=k, mode=mode, page=page)
        latencies.append((time.perf_counter() - start) * 1000)
        request.state.results = len(response["results"])
        return response

    @app.get("/api/doc/{doc_id}", dependencies=[Depends(limit)])
    def document(doc_id: int, q: str = ""):
        if q:
            _check_query(q)
        doc = engine.doc(doc_id) if 0 <= doc_id < engine.num_docs else None
        if doc is None:
            raise ApiError(404, "not_found", "There is no article with that number.")
        return {"doc_id": doc.doc_id, "title": doc.title, "url": doc.url, "body": doc.body,
                "body_html": engine.highlight(doc.body, q)}

    @app.get("/api/health")
    def health():
        return {"status": "ok", "index_version": engine.version, "doc_count": engine.num_docs}

    @app.get("/api/stats")
    def stats():
        cuts = statistics.quantiles(latencies, n=20, method="inclusive") \
            if len(latencies) > 1 else None
        only = latencies[0] if latencies else None
        return {
            "index_bytes": engine.index_bytes, "searches": len(latencies),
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
