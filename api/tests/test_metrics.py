"""Prometheus metrics (app/metrics.py), offline. The label tests run against the real app, loaded a second
time with METRICS_ENABLED set, so the shared app.main that other test files use is not changed."""

import importlib.util
import sys
import time

import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app import main as shared_main
from app import metrics

COUNT = "gd_http_requests_total"
LATENCY = "gd_http_request_duration_seconds"


def load_main(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("METRICS_ENABLED", raising=False)
    else:
        monkeypatch.setenv("METRICS_ENABLED", value)
    spec = importlib.util.spec_from_file_location("app.main_for_metrics_test", shared_main.__file__)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def api(monkeypatch):
    return TestClient(load_main(monkeypatch, "1").app, raise_server_exceptions=False)


def small_app(monkeypatch):
    monkeypatch.setenv("METRICS_ENABLED", "yes")
    app = FastAPI()
    return app, metrics.install(app)


def samples(registry, name):
    """{(labels without le): value} for one sample name."""
    return {tuple(sorted(s.labels.items())): s.value
            for m in registry.collect() for s in m.samples if s.name == name}


def key(**labels):
    return tuple(sorted(labels.items()))


@pytest.mark.parametrize("value", [None, "", "0", "false", "no", "on"])
def test_off_by_default_and_for_other_values(monkeypatch, value):
    app = load_main(monkeypatch, value).app
    assert TestClient(app).get("/metrics").status_code == 404
    assert metrics.MetricsMiddleware not in [m.cls for m in app.user_middleware]


@pytest.mark.parametrize("value", ["1", "true", "YES", " True "])
def test_on_values(monkeypatch, value):
    res = TestClient(load_main(monkeypatch, value).app).get("/metrics")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/plain")


def test_template_label_never_the_raw_path(api):
    for rid in ("11111111-aaaa", "22222222-bbbb"):
        assert api.post(f"/requests/{rid}/decision?company=acme", json={}).status_code in (401, 422)
    text = api.get("/metrics").text
    assert f'{COUNT}{{method="POST",route="/requests/{{request_id}}/decision",status_class="4xx"}} 2.0' in text
    for secret in ("11111111", "22222222", "acme"):
        assert secret not in text


def test_only_the_allowed_labels(api):
    api.get("/health")
    api.post("/ask", json={"company_id": "acme-id", "question": "secret question?"},
             headers={"Authorization": "Bearer x"})
    text = api.get("/metrics").text
    names = {part.split("=")[0] for line in text.splitlines() if "{" in line
             for part in line[line.index("{") + 1:line.rindex("}")].split('",')}
    assert names == {"route", "method", "status_class", "le"}
    assert "acme" not in text and "secret question" not in text


def test_unmatched_paths_share_one_label(api):
    for path in ("/wp-login.php", "/requests/abc/nope", "/metrics/x"):
        assert api.get(path).status_code == 404
    text = api.get("/metrics").text
    assert f'{COUNT}{{method="GET",route="unmatched",status_class="4xx"}} 3.0' in text
    assert "wp-login" not in text


def test_metrics_itself_is_not_counted(api):
    for _ in range(3):
        body = api.get("/metrics").text
    assert 'route="/metrics"' not in body and f"{COUNT}{{" not in body


def test_cors_preflight_is_not_counted(api):
    res = api.options("/ask", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"})
    assert res.status_code == 200
    assert f"{COUNT}{{" not in api.get("/metrics").text


def test_status_classes_wrong_and_unknown_methods(monkeypatch):
    app, registry = small_app(monkeypatch)

    @app.get("/ok")
    def ok():
        return {}

    @app.get("/boom")
    def boom():
        raise RuntimeError("unhandled")

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/ok").status_code == 200
    assert client.get("/nope").status_code == 404
    assert client.get("/boom").status_code == 500
    assert client.delete("/ok").status_code == 405
    assert client.request("MADEUP", "/nope").status_code == 404
    assert samples(registry, COUNT) == {
        key(route="/ok", method="GET", status_class="2xx"): 1,
        key(route="unmatched", method="GET", status_class="4xx"): 1,
        key(route="/boom", method="GET", status_class="5xx"): 1,
        key(route="/ok", method="DELETE", status_class="4xx"): 1,
        key(route="unmatched", method="OTHER", status_class="4xx"): 1,
    }


def test_latency_covers_the_stream_but_not_background_work(monkeypatch):
    app, registry = small_app(monkeypatch)

    def chunks():
        for _ in range(3):
            time.sleep(0.05)
            yield b"x"

    @app.get("/stream/{item}")
    def stream(item: str, background: BackgroundTasks):
        background.add_task(time.sleep, 0.6)
        return StreamingResponse(chunks(), background=background)

    assert TestClient(app).get("/stream/abc").content == b"xxx"
    labels = key(route="/stream/{item}", method="GET")
    assert samples(registry, f"{LATENCY}_count") == {labels: 1}
    assert 0.15 <= samples(registry, f"{LATENCY}_sum")[labels] < 0.6


def test_a_stream_that_breaks_counts_as_5xx(monkeypatch):
    app, registry = small_app(monkeypatch)

    def broken():
        yield b"x"
        raise RuntimeError("model died")

    @app.get("/stream")
    def stream():
        return StreamingResponse(broken())

    TestClient(app, raise_server_exceptions=False).get("/stream")
    assert samples(registry, COUNT) == {key(route="/stream", method="GET", status_class="5xx"): 1}


def test_buckets_from_10_ms_to_60_s():
    assert metrics.BUCKETS[0] == 0.01 and metrics.BUCKETS[-1] == 60
