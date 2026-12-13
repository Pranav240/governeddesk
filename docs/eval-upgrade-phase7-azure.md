# Upgrade phase 7: the same API image on Azure Container Apps vs Cloud Run

Numbers from `results/phase7_azure.json` (`scripts/azure-compare.mjs`, 3 runs, 2026-12-13/14) and
`results/phase7_azure_events.json` (Azure system events). Measured from the laptop (home
broadband), model-free routes only. Spend $0 (Azure free account credit, see below).

## Setup

| | Cloud Run (live) | Azure Container Apps (test) |
|---|---|---|
| Region | asia-south1 (Mumbai) | Central India (Pune) |
| Image | Artifact Registry, same Dockerfile | GHCR `governeddesk-api:phase7` (`.github/workflows/ghcr-api.yml`) |
| Size | 1 vCPU, 1 GiB | 1 vCPU, 2 GiB (Consumption pairs 1 vCPU with 2 GiB) |
| Replicas | min 0, max 1, concurrency 8 | min 0, max 1, scale to 0 after 300 s idle |
| Secrets | full API | Supabase URL + publishable key only: no secret key, no model key |

Supabase is in ap-south-1 (Mumbai) for both.

## Results (3 runs; 30 warm samples per route per platform per run)

| | Azure | Cloud Run |
|---|---|---|
| First request after 21 min idle | **56.7 / 54.8 / 50.4 s** (true cold start) | 0.18 / 0.16 / 0.14 s (**not cold**, see below) |
| First `/search` (embedding model loads) | 1.56 / 1.23 / 1.46 s | 0.54 / 0.68 / 0.76 s |
| Warm `/health` p50 / p95 (ms) | 43/51, 41/55, 38/46 | 48/64, 47/64, 49/60 |
| Warm `/search` p50 / p95 (ms) | 255/381, 251/354, 250/534 | 432/561, 410/506, 400/518 |
| Isolation: user B searching company A | 0 chunks (3/3 runs) | 0 chunks (3/3 runs) |
| Checks | 6/6 per run, 18/18 | |

## What this shows

- **Azure cold start is about 50-57 s, and most of it is the image pull.** Azure's events show the 566 MB
  image pulled again on every cold start: 32.4 s (first start), 44.9, 41.9 and 38.0 s (the 3 runs).
  Then about 4 s until the app answers. Consumption replicas do not keep the image between scale-to-zero.
- **Cloud Run's cold start was not measured here.** The week 8 uptime check calls `/health` every 5 min
  from 3 regions, which keeps its one instance warm (that is why the first request took 0.14-0.18 s).
  Week 8 measured 17-26 s for a new Cloud Run instance (deploy rollouts, 3 samples; a different method).
  Turning off the uptime check on the live service just to measure it was not worth it.
- **Warm `/search` was faster on Azure** (p50 about 250 ms vs about 410 ms). Cause not proven: the Azure
  replica had 2 GiB, and was idle apart from this test, while Cloud Run also serves the uptime check.
  `/health` (no work) is about the same on both, so the network path is not the difference.
- **In practice Cloud Run wins for this app** because it is kept warm at no cost; on Azure, keeping one
  replica warm (min 1) is billed all day.

## Cost and clean-up

- Azure free account: $200 credit for 30 days, never upgraded. A $1 budget (alerts at 50% and 100%
  actual, 100% forecast) was set on the subscription before anything was created.
- Container Apps environment without Log Analytics (`--logs-destination none`), so no log charges.
- Resource group `gd-phase7` deleted after the runs. The GHCR image stays (public, free).

## Weak points

- 3 cold samples only, one region pair, laptop network.
- Different memory (2 GiB vs 1 GiB) and the Cloud Run instance also served uptime checks.
- No Cloud Run cold number from this script (see above).
