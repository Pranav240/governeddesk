"""Prometheus metrics for local monitoring (monitoring/README.md). Off unless METRICS_ENABLED is 1, true or yes.

When off, there is no middleware and no /metrics route (404), so production does not expose it.
/metrics has no login: turn it on only where the port is private.

Labels are route templates, methods and status classes only. Never a raw path, user, company or
question: those would leak tenant data and create a new time series for every value.
"""

import os
import time

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest

PATH = "/metrics"
UNMATCHED = "unmatched"
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}  # a client can send any word as a method
BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60)


def enabled() -> bool:
    return os.environ.get("METRICS_ENABLED", "").strip().lower() in ("1", "true", "yes")


class MetricsMiddleware:
    """Plain ASGI, so streamed answers pass through unbuffered. Latency ends when the last byte of the
    response is sent: it covers a whole streamed answer, but not background tasks that run after it."""

    def __init__(self, app, requests: Counter, latency: Histogram):
        self.app, self.requests, self.latency = app, requests, latency

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == PATH:
            return await self.app(scope, receive, send)
        started = time.perf_counter()
        status = 500  # an exception before any response becomes a 500 in Starlette's outer handler
        recorded = False

        def record():
            nonlocal recorded
            if recorded:
                return
            recorded = True
            # The router puts the matched route in the scope; its path is the template.
            route = getattr(scope.get("route"), "path", UNMATCHED)
            method = scope["method"] if scope["method"] in METHODS else "OTHER"
            self.requests.labels(route, method, f"{status // 100}xx").inc()
            self.latency.labels(route, method).observe(time.perf_counter() - started)

        async def watched_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                record()

        try:
            await self.app(scope, receive, watched_send)
        except Exception:
            status = 500  # also when a stream breaks after its 200 was sent
            raise
        finally:
            record()


def install(app: FastAPI) -> CollectorRegistry | None:
    """Add the middleware and /metrics if METRICS_ENABLED says so. Call it before CORS is added: CORS then
    wraps it and answers browser preflight requests itself, so those are not counted."""
    if not enabled():
        return None
    registry = CollectorRegistry()  # its own: nothing from other libraries' default registry is exposed
    requests = Counter("gd_http_requests_total", "HTTP requests.", ["route", "method", "status_class"],
                       registry=registry)
    latency = Histogram("gd_http_request_duration_seconds", "Time until the last byte of the response.",
                        ["route", "method"], buckets=BUCKETS, registry=registry)
    app.add_middleware(MetricsMiddleware, requests=requests, latency=latency)

    @app.get(PATH, include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    return registry
