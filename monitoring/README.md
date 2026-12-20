# Local monitoring: Prometheus and Grafana

Graphs of the API's traffic, errors and latency, on the laptop only. Nothing here is deployed, and
Cloud Run does not set `METRICS_ENABLED`, so production has no `/metrics`.

Needs Docker Desktop running. Use two PowerShell windows.

**1. Start the API on port 8010 with metrics on** (from the repo root)

```powershell
$env:METRICS_ENABLED = "1"
uv run --project api --env-file api/.env uvicorn app.main:app --app-dir api --host 127.0.0.1 --port 8010
```

Check: http://127.0.0.1:8010/metrics shows text.

**2. Start Prometheus and Grafana** (second window, repo root). Choose your own password:

```powershell
$env:GRAFANA_ADMIN_PASSWORD = "<your password>"
docker compose -f monitoring/docker-compose.yml up -d
```

- Grafana: http://127.0.0.1:3300, user `admin`, then Dashboards -> "GovernedDesk API (local)".
- Prometheus: http://127.0.0.1:9090/targets, where `governeddesk-api` must say UP.
- Use the app for a minute. Graphs need at least two scrapes (30 s) after a route's first request.

**3. Stop**

```powershell
docker compose -f monitoring/docker-compose.yml down
```

Add `-v` to also delete the stored metrics and the Grafana password. Grafana saves the password on its
first start, so changing the variable later does nothing until you do that.

## What is recorded

| Metric | Labels |
|---|---|
| `gd_http_requests_total` | route, method, status_class (2xx, 4xx, 5xx) |
| `gd_http_request_duration_seconds` | route, method (buckets 10 ms to 60 s) |

- `route` is the template (`/requests/{request_id}/decision`), never the real path. Paths that match no route
  are `unmatched`. No user, company or question text.
- p50 and p95 are estimated from the buckets. Under 10 ms the graph cannot tell 1 ms from 9 ms.
- `/metrics` and browser CORS preflight requests are not counted.
- A stream that breaks after it started counts as 5xx, although the browser saw a 200.

## If the graphs are empty

- Target DOWN: the API is not running on 8010, or it was started without `METRICS_ENABLED`.
- The counters live in memory: restarting the API sets them back to zero (the graphs handle that).
- One API process only. With several workers, each would keep its own counters.
