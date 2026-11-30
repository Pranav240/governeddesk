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
SETS = {"week2": HERE, "week3": HERE / "week3"}
THRESHOLD_MARGIN = 0.03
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


def expected_rank(q, titles):
    """1-based rank of the first chunk from the expected document, or None if not in the list."""
    if not q["answerable"]:
        return None
    return next((i for i, t in enumerate(titles, 1) if t == q.get("expected_doc")), None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default="week2", choices=sorted(SETS))
    args = parser.parse_args()
    set_dir = SETS[args.set]

    from app.answer import search
    from app.config import BUCKET, get_settings

    s = get_settings()
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    qfile = json.loads((set_dir / "questions.json").read_text(encoding="utf-8"))
    questions = qfile["questions"]
    for q in questions:
        q.setdefault("split", "all")
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    report = {
        "set": args.set, "run": run, "model": s.answer_model, "top_k": s.top_k,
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

        # ---- phase 1: retrieval only (no model calls), top CANDIDATES chunks ----
        retrieval = {}
        for q in questions:
            rows = search(a["token"], co_a, q["question"], CANDIDATES)
            titles = [(r.get("metadata") or {}).get("title") for r in rows]
            rank = expected_rank(q, titles)
            retrieval[q["id"]] = {
                "top_similarity": rows[0]["similarity"] if rows else None,
                "expected_rank": rank,
                "top_titles": titles[:3],
                "leaked_other_company": any(r["document_id"] in docs_b for r in rows),
            }
        dev = [q for q in questions if q["split"] in ("dev", "all")]
        dev_answerable_tops = [retrieval[q["id"]]["top_similarity"] for q in dev if q["answerable"]]
        dev_unanswerable_tops = [retrieval[q["id"]]["top_similarity"] for q in dev if not q["answerable"]]
        threshold = round(min(dev_answerable_tops) - THRESHOLD_MARGIN, 4)
        report["threshold"] = {
            "chosen_on": "dev" if any(q["split"] == "dev" for q in questions) else "all",
            "refuse_below": threshold,
            "min_answerable_top": round(min(dev_answerable_tops), 4),
            "max_unanswerable_top": round(max(dev_unanswerable_tops), 4),
        }

        # ---- phase 2: full answers through /ask with the chosen threshold ----
        os.environ["REFUSE_BELOW"] = str(threshold)
        get_settings.cache_clear()
        for q in questions:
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
                "refused": r["refused"], "reason": r["reason"], "answer": r["answer"],
                "citations": r["citations"], **g,
                "latency_ms": r["latency_ms"], "usage": r["usage"],
            })
    finally:
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    write_report(report)


def ratio(n, d):
    return f"{n}/{d}"


def metrics(qs):
    ans = [q for q in qs if q["answerable"]]
    unans = [q for q in qs if not q["answerable"]]
    answered_ans = [q for q in ans if not q["refused"]]
    ranks = [q["expected_rank"] for q in ans]
    costs = [q["usage"]["cost_usd"] for q in qs if q["usage"]]
    lat = [q["latency_ms"] for q in qs]
    return {
        "questions": len(qs),
        "retrieval_hit_at_1": ratio(sum(r == 1 for r in ranks), len(ans)),
        "retrieval_hit_at_5": ratio(sum(r is not None and r <= 5 for r in ranks), len(ans)),
        f"retrieval_hit_at_{CANDIDATES}": ratio(sum(r is not None for r in ranks), len(ans)),
        "retrieval_mrr": round(statistics.mean(1 / r if r else 0 for r in ranks), 3) if ranks else None,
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


def write_report(report):
    qs = report["questions"]
    splits = sorted({q["split"] for q in qs}, key=lambda x: {"test": 0, "dev": 1}.get(x, 2))
    by_split = {sp: metrics([q for q in qs if q["split"] == sp]) for sp in splits}
    report["metrics"] = by_split

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{report['set']}-{report['run']}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    names = list(by_split)
    lines = [
        f"# Eval `{report['set']}`: cited answers (SYNTHETIC data)",
        "",
        f"Run {dt.datetime.fromtimestamp(report['run']).isoformat(timespec='seconds')}, model `{report['model']}`, "
        f"top_k {report['top_k']} sent to the model, {CANDIDATES} chunks ranked for retrieval metrics.",
        f"Company A has {report['ingest']['company_a_chunks']} chunks. {report['note']}",
        "",
        "Retrieval metrics are per document: rank of the first chunk from the expected document.",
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
        f"- Chosen on: {report['threshold']['chosen_on']} questions only",
        f"- refuse_below = {report['threshold']['refuse_below']} (lowest answerable top similarity "
        f"{report['threshold']['min_answerable_top']} minus {THRESHOLD_MARGIN})",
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
        "| id | split | kind | answerable | top sim | expected rank | refused (reason) | correct | cites expected doc |",
        "|---|---|---|---|---|---|---|---|---|",
        *[
            f"| {q['id']} | {q['split']} | {q['kind'] or '-'} | {q['answerable']} | {q['top_similarity']:.3f} | "
            f"{q['expected_rank'] if q['expected_rank'] is not None else '-'} | {q['refused']} ({q['reason'] or '-'}) | "
            f"{q['correct']} | {q['cites_expected_doc'] if q['cites_expected_doc'] is not None else '-'} |"
            for q in qs
        ],
    ]
    (REPO / "docs" / f"eval-{report['set']}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"metrics": by_split, "threshold": report["threshold"], "checks": report["checks"]}, indent=2))


if __name__ == "__main__":
    main()
