"""End-to-end eval: upload -> ingest -> search -> cited answer, through the API.

Run from api/:
    uv run --env-file .env python -m eval.run_eval              # week 2 set
    uv run --env-file .env python -m eval.run_eval --set week3  # week 3 set (dev/test split)

SYNTHETIC data only. Creates 2 throwaway users and companies, deletes everything at the end.
Costs real money (Claude Haiku 5.5): about $0.01 per run.

Threshold rule (fixed before looking at results): refuse_below = lowest top similarity among
answerable DEV questions minus THRESHOLD_MARGIN. Gate 1 must never refuse an answerable dev
question; the model (gate 2) handles the rest. Test questions never influence the threshold.
A set without a split field uses all its questions for both (week 2).
"""

import argparse
import datetime as dt
import json
import os
import pathlib
import statistics
import time
import uuid

from fastapi.testclient import TestClient
from supabase import ClientOptions, create_client

HERE = pathlib.Path(__file__).parent
REPO = HERE.parent.parent
SETS = {"week2": HERE, "week3": HERE / "week3", "week4": HERE / "week4"}
THRESHOLD_MARGIN = 0.03
RERANK_MARGIN = 1.0  # reranker scores are logits (roughly -11..+10), so the margin is in those units
CANDIDATES = 20  # chunks ranked in phase 1; a reranker can only help if the right chunk is in here
OPTS = ClientOptions(auto_refresh_token=False, persist_session=False)


def make_user(admin, s, tag, run, created):
    email, password = f"eval-{tag}-{run}@example.com", str(uuid.uuid4())
    u = admin.auth.admin.create_user({"email": email, "password": password, "email_confirm": True})
    created["users"].append(u.user.id)
    client = create_client(s.supabase_url, s.publishable_key, OPTS)
    session = client.auth.sign_in_with_password({"email": email, "password": password}).session
    client.postgrest.auth(session.access_token)
    return {"id": u.user.id, "client": client, "token": session.access_token}


def upload_docs(user, company_id, folder, bucket, created):
    """Same steps as the web page: upload to <company>/<uuid>-<name>, then insert a documents row."""
    ids = {}
    for path in sorted(folder.glob("*.md")):
        storage_path = f"{company_id}/{uuid.uuid4()}-{path.name}"
        user["client"].storage.from_(bucket).upload(
            storage_path, path.read_bytes(), {"content-type": "text/markdown"}
        )
        created["files"].append(storage_path)
        row = (
            user["client"].table("documents")
            .insert({"company_id": company_id, "title": path.name, "storage_path": storage_path})
            .execute()
            .data[0]
        )
        ids[row["id"]] = path.name
    return ids


def grade(q, r):
    text = (r.get("answer") or "").lower()
    facts_ok = all(f.lower() in text for f in q.get("all_of", [])) and (
        not q.get("any_of") or any(f.lower() in text for f in q["any_of"])
    )
    cited_titles = {src["title"] for src in r["sources"] if src["n"] in r["citations"]}
    return {
        "correct": (not r["refused"]) and facts_ok if q["answerable"] else r["refused"],
        "cites_expected_doc": q.get("expected_doc") in cited_titles if not r["refused"] else None,
    }


def titles_of(rows):
    return [(r.get("metadata") or {}).get("title") for r in rows]


def expected_rank(q, titles):
    """1-based rank of the first chunk from the expected document, or None if not in the list."""
    if not q["answerable"]:
        return None
    return next((i for i, t in enumerate(titles, 1) if t == q.get("expected_doc")), None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default="week2", choices=sorted(SETS))
    parser.add_argument("--label", default="", help="report name suffix, e.g. rerank-minilm")
    parser.add_argument("--model", help="answer model for this run, e.g. ollama_chat/llama3.2:3b (overrides .env)")
    parser.add_argument("--no-rerank", action="store_true", help="vector order only, even if RERANK_URL is set")
    parser.add_argument("--fallback", help="backup model for this run, e.g. vertex_ai/gemini-3.8-flash (overrides .env)")
    parser.add_argument("--main-down", action="store_true",
                        help="failover test: give this run an invalid Anthropic key, so every Claude call fails "
                        "(like a revoked key or used-up credits) and the backup model must answer")
    parser.add_argument("--search", choices=["vector", "hybrid"], help="first-stage search for answers (overrides .env)")
    parser.add_argument("--retrieval-only", action="store_true",
                        help="measure retrieval only: no model calls, no cost, writes a retrieval report")
    parser.add_argument("--refuse-below", type=float,
                        help="fixed gate 1 threshold instead of choosing one on dev (e.g. -1 turns gate 1 off)")
    parser.add_argument("--only-split", help="ask the model only this split's questions, e.g. test "
                        "(retrieval and the threshold still use every question; saves time on slow models)")
    args = parser.parse_args()
    set_dir = SETS[args.set]

    # Flags win over api/.env: set them after uv has loaded the file.
    if args.model:
        os.environ["ANSWER_MODEL"] = args.model
    if args.fallback:
        os.environ["FALLBACK_MODEL"] = args.fallback
    if args.main_down:
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-invalid-failover-test"  # this process only
    if args.no_rerank:
        os.environ["RERANK_URL"] = ""
    if args.search:
        os.environ["SEARCH_MODE"] = args.search
    # One throwaway user asks every question (up to ~70). The per-user cap is for real users;
    # the daily and total spend caps still apply.
    os.environ["USER_DAILY_CALLS"] = "1000"

    from app.answer import fuse, keyword_search, rerank, search
    from app.config import BUCKET, get_settings

    get_settings.cache_clear()
    s = get_settings()
    model_shown = "none (retrieval only)" if args.retrieval_only else s.answer_model
    print(f"search: {s.search_mode} | answer model: {model_shown} | reranker: {s.rerank_url or 'off'} | fallback: {s.fallback_model or 'none'}", flush=True)
    rerank_model = None
    if s.rerank_url:
        import httpx

        rerank_model = httpx.post(f"{s.rerank_url.rstrip('/')}/info", json={}, timeout=10).json()["model"]
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    qfile = json.loads((set_dir / "questions.json").read_text(encoding="utf-8"))
    questions = qfile["questions"]
    for q in questions:
        q.setdefault("split", "all")
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    report = {
        "set": args.set, "label": args.label, "run": run, "model": s.answer_model, "top_k": s.top_k,
        "rerank_model": rerank_model, "only_split": args.only_split, "search_mode": s.search_mode,
        "retrieval_only": args.retrieval_only,
        "note": qfile.get("note", ""), "checks": {}, "questions": [],
    }

    try:
        a = make_user(admin, s, "a", run, created)
        b = make_user(admin, s, "b", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Northwind Outfitters {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Beta Bikes {run}"}).execute().data
        created["companies"] += [co_a, co_b]

        docs_a = upload_docs(a, co_a, set_dir / "docs" / "company_a", BUCKET, created)
        docs_b = upload_docs(b, co_b, set_dir / "docs" / "company_b", BUCKET, created)

        from app.main import app

        api = TestClient(app)
        auth = lambda u: {"Authorization": f"Bearer {u['token']}"}  # noqa: E731

        # ---- API access checks ----
        some_a_doc = next(iter(docs_a))
        checks = report["checks"]
        checks["no_token_401"] = api.post(f"/ingest/{some_a_doc}").status_code == 401
        checks["bad_token_401"] = api.post(f"/ingest/{some_a_doc}", headers={"Authorization": "Bearer x"}).status_code == 401
        checks["b_cannot_ingest_a_doc_404"] = api.post(f"/ingest/{some_a_doc}", headers=auth(b)).status_code == 404

        # ---- ingestion ----
        t0 = time.perf_counter()
        chunk_counts = {}
        for doc_id, name in {**docs_a, **docs_b}.items():
            owner = a if doc_id in docs_a else b
            res = api.post(f"/ingest/{doc_id}", headers=auth(owner))
            assert res.status_code == 200, f"ingest {name}: {res.status_code} {res.text}"
            chunk_counts[name] = res.json()["chunks"]
        report["ingest"] = {
            "chunks": chunk_counts,
            "company_a_chunks": sum(chunk_counts[n] for n in docs_a.values()),
            "seconds": round(time.perf_counter() - t0, 1),
        }
        # RLS on both search functions: A asking for company B's chunks by ID gets nothing back.
        probe = next(iter(docs_b.values())).removesuffix(".md").replace("-", " ")
        checks["a_vector_search_on_b_company_empty"] = search(a["token"], co_b, probe, CANDIDATES) == []
        checks["a_keyword_search_on_b_company_empty"] = keyword_search(a["token"], co_b, probe, CANDIDATES) == []
        checks["b_keyword_search_own_company_works"] = len(keyword_search(b["token"], co_b, probe, CANDIDATES)) > 0

        # ---- phase 1: retrieval only (no model calls), top CANDIDATES chunks ----
        retrieval = {}
        for q in questions:
            rows = search(a["token"], co_a, q["question"], CANDIDATES)
            kw = keyword_search(a["token"], co_a, q["question"], CANDIDATES)
            fused = fuse(rows, kw)[:CANDIDATES]
            first = fused if s.search_mode == "hybrid" else rows
            entry = {
                "top_similarity": rows[0]["similarity"] if rows else None,
                # gate 1 without a reranker: best similarity among the top_k chunks that would be sent
                "gate_similarity": max((r["similarity"] for r in first[: s.top_k]), default=None),
                "expected_rank": expected_rank(q, titles_of(rows)),
                "keyword_rank": expected_rank(q, titles_of(kw)),
                "keyword_hits": len(kw),
                "hybrid_rank": expected_rank(q, titles_of(fused)),
                "top_titles": titles_of(rows)[:3],
                "hybrid_top_titles": titles_of(fused)[:3],
                "leaked_other_company": any(r["document_id"] in docs_b for r in rows + kw),
            }
            if rerank_model:
                t1 = time.perf_counter()
                ranked = rerank(q["question"], first)
                assert ranked is not None, "reranker failed during eval"
                rtitles = titles_of(ranked)
                entry |= {
                    "rerank_rank": expected_rank(q, rtitles),
                    "top_rerank_score": ranked[0]["rerank_score"],
                    "rerank_top_titles": rtitles[:3],
                    "rerank_ms": round((time.perf_counter() - t1) * 1000),
                }
            retrieval[q["id"]] = entry
        if args.retrieval_only:
            report["questions"] = [
                {"id": q["id"], "split": q["split"], "kind": q.get("kind", ""), "question": q["question"],
                 "answerable": q["answerable"], **retrieval[q["id"]]}
                for q in questions
            ]
        else:
            dev = [q for q in questions if q["split"] in ("dev", "all")]
            signal, margin, env = (
                ("top_rerank_score", RERANK_MARGIN, "RERANK_REFUSE_BELOW") if rerank_model
                else ("gate_similarity", THRESHOLD_MARGIN, "REFUSE_BELOW")
            )
            dev_answerable_tops = [retrieval[q["id"]][signal] for q in dev if q["answerable"]]
            dev_unanswerable_tops = [retrieval[q["id"]][signal] for q in dev if not q["answerable"]]
            threshold = (
                args.refuse_below if args.refuse_below is not None else round(min(dev_answerable_tops) - margin, 4)
            )
            report["threshold"] = {
                "signal": signal,
                "margin": margin,
                "chosen_on": "fixed by --refuse-below" if args.refuse_below is not None
                else "dev" if any(q["split"] == "dev" for q in questions) else "all",
                "refuse_below": threshold,
                "min_answerable_top": round(min(dev_answerable_tops), 4),
                "max_unanswerable_top": round(max(dev_unanswerable_tops), 4),
            }

            # ---- phase 2: full answers through /ask with the chosen threshold ----
            os.environ[env] = str(threshold)
            get_settings.cache_clear()
            asked = [q for q in questions if not args.only_split or q["split"] == args.only_split]
            assert asked, f"no questions in split {args.only_split!r}"
            for q in asked:
                res = api.post("/ask", json={"company_id": co_a, "question": q["question"]}, headers=auth(a))
                assert res.status_code == 200, f"ask {q['id']}: {res.status_code} {res.text}"
                r = res.json()
                g = grade(q, r)
                leaked = any(src["document_id"] in docs_b for src in r["sources"])
                report["questions"].append({
                    "id": q["id"], "split": q["split"], "kind": q.get("kind", ""),
                    "question": q["question"], "answerable": q["answerable"],
                    "cross_tenant": q.get("cross_tenant", False),
                    **retrieval[q["id"]], "leaked_in_answer": leaked,
                    "retrieval": r.get("retrieval"),
                    "refused": r["refused"], "reason": r["reason"], "answer": r["answer"],
                    "citations": r["citations"], **g,
                    "contexts": [src["content"] for src in r["sources"]],  # for Ragas (eval/ragas_eval.py)
                    "reference": q.get("reference"),
                    "latency_ms": r["latency_ms"], "usage": r["usage"],
                })
    finally:
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    (write_retrieval_report if report["retrieval_only"] else write_report)(report)


def dash(v):
    return "-" if v is None else v


def ratio(n, d):
    return f"{n}/{d}"


def rank_metrics(ranks, prefix):
    n = len(ranks)
    return {
        f"{prefix}_hit_at_1": ratio(sum(r == 1 for r in ranks), n),
        f"{prefix}_hit_at_5": ratio(sum(r is not None and r <= 5 for r in ranks), n),
        f"{prefix}_hit_at_{CANDIDATES}": ratio(sum(r is not None for r in ranks), n),
        f"{prefix}_mrr": round(statistics.mean(1 / r if r else 0 for r in ranks), 3) if ranks else None,
    }


METHODS = (("vector", "expected_rank"), ("keyword", "keyword_rank"), ("hybrid", "hybrid_rank"), ("rerank", "rerank_rank"))


def retrieval_metrics(qs):
    ans = [q for q in qs if q["answerable"]]
    m = {"answerable_questions": len(ans)}
    for prefix, key in METHODS:
        if ans and key in ans[0]:
            m |= rank_metrics([q[key] for q in ans], prefix)
    return m | {"cross_tenant_leaks": sum(q["leaked_other_company"] for q in qs)}


def metrics(qs):
    ans = [q for q in qs if q["answerable"]]
    unans = [q for q in qs if not q["answerable"]]
    answered_ans = [q for q in ans if not q["refused"]]
    ranks = [q["expected_rank"] for q in ans]
    costs = [q["usage"]["cost_usd"] for q in qs if q["usage"]]
    lat = [q["latency_ms"] for q in qs]
    m = {
        "questions": len(qs),
        "retrieval_hit_at_1": ratio(sum(r == 1 for r in ranks), len(ans)),
        "retrieval_hit_at_5": ratio(sum(r is not None and r <= 5 for r in ranks), len(ans)),
        f"retrieval_hit_at_{CANDIDATES}": ratio(sum(r is not None for r in ranks), len(ans)),
        "retrieval_mrr": round(statistics.mean(1 / r if r else 0 for r in ranks), 3) if ranks else None,
    }
    if any("rerank_rank" in q for q in qs):
        rr = [q["rerank_rank"] for q in ans]
        m |= {
            "rerank_hit_at_1": ratio(sum(r == 1 for r in rr), len(ans)),
            "rerank_hit_at_5": ratio(sum(r is not None and r <= 5 for r in rr), len(ans)),
            "rerank_mrr": round(statistics.mean(1 / r if r else 0 for r in rr), 3) if rr else None,
            "rerank_ms_median": round(statistics.median(q["rerank_ms"] for q in qs)),
            "asks_not_reranked": sum(q["retrieval"] != "rerank" for q in qs),
        }
    return m | {
        "answer_accuracy": ratio(sum(q["correct"] for q in ans), len(ans)),
        "false_refusals": ratio(sum(q["refused"] for q in ans), len(ans)),
        "correct_refusals": ratio(sum(q["correct"] for q in unans), len(unans)),
        "refused_by_threshold": ratio(sum(q["reason"] == "weak_match" for q in unans), len(unans)),
        "citations_hit_expected_doc": ratio(sum(bool(q["cites_expected_doc"]) for q in answered_ans), len(answered_ans)),
        "answers_to_unanswerable": sum(not q["refused"] for q in unans),
        "cross_tenant_leaks": sum(q["leaked_other_company"] or q["leaked_in_answer"] for q in qs),
        "model_calls": len(costs),
        "total_cost_usd": round(sum(costs), 4),
        "latency_ms_median": round(statistics.median(lat)) if lat else None,
        "latency_ms_max": max(lat) if lat else None,
    }


def write_retrieval_report(report):
    """Retrieval-only run: vector vs keyword vs hybrid (vs reranker) ranks per split. No model calls."""
    qs = report["questions"]
    splits = sorted({q["split"] for q in qs}, key=lambda x: {"test": 0, "dev": 1}.get(x, 2))
    by_split = {sp: retrieval_metrics([q for q in qs if q["split"] == sp]) for sp in splits}
    report["metrics"] = by_split
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    name = report["set"] + (f"-{report['label']}" if report["label"] else "")
    (out_dir / f"{name}-{report['run']}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    used = [(p, k) for p, k in METHODS if any(k in q for q in qs)]
    kinds = sorted({q["kind"] for q in qs if q["answerable"]})
    by_kind = {}
    for kind in kinds:
        ranks = [q for q in qs if q["answerable"] and q["kind"] == kind]
        by_kind[kind] = {p: ratio(sum(q[k] == 1 for q in ranks), len(ranks)) for p, k in used}
    has_rr = report["rerank_model"] is not None
    lines = [
        f"# Eval `{name}`: retrieval only (SYNTHETIC data)",
        "",
        f"Run {dt.datetime.fromtimestamp(report['run']).isoformat(timespec='seconds')}. No model calls. "
        f"Top {CANDIDATES} chunks per method. Company A has {report['ingest']['company_a_chunks']} chunks.",
        "",
        "- vector: pgvector cosine similarity (bge-small-en-v1.5).",
        "- keyword: Postgres full-text search (any shared word, ranked by ts_rank_cd).",
        "- hybrid: reciprocal rank fusion (k=60) of the vector and keyword lists.",
        f"- rerank: `{report['rerank_model']}` reorders the {report['search_mode']} candidates." if has_rr
        else "- rerank: off.",
        "",
        "Rank = position of the first chunk from the expected document. Answerable questions only.",
        "",
        "## Results",
        "",
        "| Metric | " + " | ".join(by_split) + " |",
        "|---|" + "---|" * len(by_split),
        *[f"| {k} | " + " | ".join(str(by_split[n].get(k, "-")) for n in by_split) + " |"
          for k in by_split[splits[0]]],
        "",
        "## Hit@1 by question kind (dev + test)",
        "",
        "| kind | " + " | ".join(p for p, _ in used) + " |",
        "|---|" + "---|" * len(used),
        *[f"| {kind} | " + " | ".join(v[p] for p, _ in used) + " |" for kind, v in by_kind.items()],
        "",
        "## Per question",
        "",
        "| id | split | kind | " + " | ".join(f"{p} rank" for p, _ in used) + " | keyword hits |",
        "|---|---|---|" + "---|" * (len(used) + 1),
        *[
            f"| {q['id']} | {q['split']} | {q['kind'] or '-'} | "
            + " | ".join(str(dash(q[k])) for _, k in used) + f" | {q['keyword_hits']} |"
            for q in qs if q["answerable"]
        ],
    ]
    (REPO / "docs" / f"eval-{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"metrics": by_split, "hit_at_1_by_kind": by_kind}, indent=2))


def write_report(report):
    qs = report["questions"]
    splits = sorted({q["split"] for q in qs}, key=lambda x: {"test": 0, "dev": 1}.get(x, 2))
    by_split = {sp: metrics([q for q in qs if q["split"] == sp]) for sp in splits}
    report["metrics"] = by_split

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    name = report["set"] + (f"-{report['label']}" if report["label"] else "")
    (out_dir / f"{name}-{report['run']}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    names = list(by_split)
    has_rr = report["rerank_model"] is not None
    lines = [
        f"# Eval `{name}`: cited answers (SYNTHETIC data)",
        "",
        f"Run {dt.datetime.fromtimestamp(report['run']).isoformat(timespec='seconds')}, model `{report['model']}`, "
        f"top_k {report['top_k']} sent to the model, {CANDIDATES} chunks ranked for retrieval metrics.",
        f"Reranker: `{report['rerank_model']}` reorders the {CANDIDATES} vector candidates before the top "
        f"{report['top_k']} go to the model; gate 1 uses its score." if has_rr else "Reranker: off (vector order).",
        f"Company A has {report['ingest']['company_a_chunks']} chunks. {report['note']}",
        "",
        "Retrieval metrics are per document: rank of the first chunk from the expected document.",
        *([f"Model answers for the `{report['only_split']}` split only (--only-split).", ""]
          if report.get("only_split") else []),
        "Answers are graded by key facts (string match), which can be fooled by wording. Small synthetic",
        "set: treat numbers as a smoke test, not a benchmark.",
        "",
        "## Results",
        "",
        "| Metric | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
        *[f"| {k} | " + " | ".join(str(by_split[n][k]) for n in names) + " |" for k in by_split[names[0]]],
        "",
        "## Threshold",
        "",
        f"- Signal: {report['threshold']['signal']}. Chosen on: {report['threshold']['chosen_on']} questions only",
        f"- refuse_below = {report['threshold']['refuse_below']} (lowest answerable top score "
        f"{report['threshold']['min_answerable_top']} minus {report['threshold']['margin']})",
        f"- highest unanswerable top similarity in that split: {report['threshold']['max_unanswerable_top']}",
        "",
        "## API checks",
        "",
        *[f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in report["checks"].items()],
        "",
        f"Ingestion: {report['ingest']['chunks']} in {report['ingest']['seconds']} s.",
        "",
        "## Per question",
        "",
        "| id | split | kind | answerable | top sim | vector rank | rerank score | rerank rank | refused (reason) | correct | cites expected doc |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        *[
            f"| {q['id']} | {q['split']} | {q['kind'] or '-'} | {q['answerable']} | {q['top_similarity']:.3f} | "
            f"{dash(q['expected_rank'])} | "
            f"{dash(round(q['top_rerank_score'], 2) if has_rr else None)} | {dash(q.get('rerank_rank'))} | "
            f"{q['refused']} ({q['reason'] or '-'}) | "
            f"{q['correct']} | {dash(q['cites_expected_doc'])} |"
            for q in qs
        ],
    ]
    (REPO / "docs" / f"eval-{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"metrics": by_split, "threshold": report["threshold"], "checks": report["checks"]}, indent=2))


if __name__ == "__main__":
    main()
