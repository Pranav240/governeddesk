# Security scans

Workflow: `.github/workflows/security-scans.yml`. Runs on pull requests, on pushes to `feat/**` and
`week*`, and every Monday on `main`. No secrets, read-only token. First run: 2026-12-21.

| Job | What it scans | Fails on |
|---|---|---|
| pip-audit 2.10.1 (one per uv project) | every locked package, all groups | any known vulnerability not in `security/pip-audit-accepted.txt` |
| Bandit 1.9.4 | my tracked Python files, without tests | HIGH severity |
| Trivy 0.77.0 | npm and uv lockfiles (dev packages too), Dockerfiles | HIGH or CRITICAL with a fix; HIGH Dockerfile mistakes |

## pip-audit

| Project | Packages | Result |
|---|---|---|
| api | 172 | orjson 3.13.0 (4 advisories), diskcache 5.6.3 (1 advisory, listed twice) |
| tuning | 51 | none |
| reranker | 86 | none |
| agents_crewai | 123 | none |

Counts are from Windows. Linux installs a few other packages, which CI covers. PyTorch's CPU build
(`2.15.0+cpu`) is unknown to PyPI and would be skipped, so it is audited as `2.15.0`.

**orjson 3.13.0: real advisories, not reachable. Accepted.**

- PYSEC-2026-4403 (wrong key on a hash collision), 4404 and 4406 (memory corruption when writing
  lists), 4405 (read after free). 3.13.0 is the newest release, so there is no fix to install.
- It comes in through langsmith (`langchain-text-splitters` -> `langchain-core` -> `langsmith`). The
  eval group also gets it from Pinecone and langgraph-sdk.
- It *is* loaded in the live API: FastAPI imports it at start-up if it is installed. FastAPI only uses it
  for `ORJSONResponse`, which this API does not use, and LangSmith tracing is off (no LangSmith settings on
  Cloud Run).
- Stops being true if someone uses `ORJSONResponse` or turns on LangSmith tracing.

**diskcache 5.6.3: real advisory, not reachable. Accepted on 2026-12-21.**

- PYSEC-2026-2447 / CVE-2025-69872: it stores Python pickles, so someone who can write to the cache folder
  can run code when the cache is read.
- Only in the `eval` group, through Ragas. Not in the deployed image. `eval/ragas_eval.py` uses no cache.
- 5.6.4 came out on 2026-12-15. It is newer than the two-week rule allows, and the public commits show no
  change to the pickle behaviour, so upgrading may only silence the scanner.
- Stops being true if an eval starts using the Ragas disk cache.

## Bandit: 45 files, 39 findings, 0 HIGH

| Finding | Count | Verdict |
|---|---|---|
| B615 (medium) model downloaded without a fixed revision, `tuning/train.py` | 2 | **Real, low risk.** The base model could change on Hugging Face between runs. Runs only by hand on Kaggle. |
| B113 (medium) `requests.get` without timeout, `api/tune/export_decisions.py` | 1 | False positive: `requests` is a dict there, not the library. |
| B310 (medium) `urlopen` may open `file:` URLs, `ops/killswitch/main.py` | 2 | False positive: all URLs are fixed constants. |
| B602, B603, B607, B404 (low) subprocess use, eval scripts | 16 | False positive: fixed commands run by hand, no user input. |
| B101 (low) `assert`, eval scripts | 11 | Harmless: they stop an eval run and are not used in the API. |
| B311 (low) `random`, eval and tuning data | 3 | False positive: seeded on purpose so runs repeat. |
| B105, B106 (low) hardcoded password | 3 | False positive: an empty token cache, a Google metadata URL, and a deliberately wrong test secret. |
| B110 (low) `except: pass`, `api/app/llm.py` | 1 | Harmless: closing a stream that already failed. |

## Trivy

| Where | Finding | Verdict |
|---|---|---|
| `web/package-lock.json` | cross-spawn 7.0.6: CVE-2026-137199 (CRITICAL), CVE-2026-137197 and CVE-2026-137198 (HIGH) | **Real.** Command injection on Windows. Dev-only, through ESLint; not in the deployed site, and nothing here passes it untrusted input. **Fixed on 2026-12-21** by updating to 7.1.2 (released 2026-11-29), lockfile only. |
| `web/package-lock.json` | minimatch 11.0.9: CVE-2026-141514 (LOW) | Dev-only, through ESLint. Below the failing level. |
| `api/uv.lock` | diskcache (MEDIUM, no fix) | See above. |
| both Dockerfiles | no `HEALTHCHECK` (LOW) | Cloud Run does not use it. |

## Limits

- These tools find *known* problems. A clean scan does not prove the code is safe.
- Trivy did not report the orjson advisories that pip-audit found, so the two do not replace each other.
- The container images' system packages are not scanned, only the lockfiles and Dockerfiles.
- A new advisory can turn a pull request red without any change in it.
