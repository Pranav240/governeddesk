"""Week 2 eval: upload -> ingest -> search -> cited answer, end to end through the API.

Run from api/:   uv run --env-file .env python -m eval.run_eval
SYNTHETIC data only. Creates 2 throwaway users and companies, deletes everything at the end.
Costs real money (Claude Haiku 5.5): about $0.01 per run.

Threshold rule (fixed before looking at results): refuse_below = lowest top similarity among
answerable questions minus THRESHOLD_MARGIN. Gate 1 must never refuse an answerable question;
the model (gate 2) handles the rest.
"""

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
THRESHOLD_MARGIN = 0.03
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


def main():
    from app.answer import search
    from app.config import BUCKET, get_settings

    s = get_settings()
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))["questions"]
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    report = {"run": run, "model": s.answer_model, "top_k": s.top_k, "checks": {}, "questions": []}

    try:
        a = make_user(admin, s, "a", run, created)
        b = make_user(admin, s, "b", run, created)
        co_a = a["client"].rpc("create_company", {"company_name": f"Northwind Outfitters {run}"}).execute().data
        co_b = b["client"].rpc("create_company", {"company_name": f"Beta Bikes {run}"}).execute().data
        created["companies"] += [co_a, co_b]

        docs_a = upload_docs(a, co_a, HERE / "docs" / "company_a", BUCKET, created)
        docs_b = upload_docs(b, co_b, HERE / "docs" / "company_b", BUCKET, created)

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
        report["ingest"] = {"chunks": chunk_counts, "seconds": round(time.perf_counter() - t0, 1)}

        # ---- phase 1: retrieval only (no model calls) ----
        retrieval = {}
        for q in questions:
            rows = search(a["token"], co_a, q["question"], s.top_k)
            titles = [(r.get("metadata") or {}).get("title") for r in rows]
            retrieval[q["id"]] = {
                "top_similarity": rows[0]["similarity"] if rows else None,
                "hit": q.get("expected_doc") in titles if q["answerable"] else None,
                "hit_at_1": (titles[:1] == [q.get("expected_doc")]) if q["answerable"] else None,
                "leaked_other_company": any(r["document_id"] in docs_b for r in rows),
            }
        answerable_tops = [retrieval[q["id"]]["top_similarity"] for q in questions if q["answerable"]]
        unanswerable_tops = [retrieval[q["id"]]["top_similarity"] for q in questions if not q["answerable"]]
        threshold = round(min(answerable_tops) - THRESHOLD_MARGIN, 4)
        report["threshold"] = {
            "refuse_below": threshold,
            "min_answerable_top": round(min(answerable_tops), 4),
            "max_unanswerable_top": round(max(unanswerable_tops), 4),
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
                "id": q["id"], "question": q["question"], "answerable": q["answerable"],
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


def write_report(report):
    qs = report["questions"]
    ans = [q for q in qs if q["answerable"]]
    unans = [q for q in qs if not q["answerable"]]
    answered = [q for q in qs if not q["refused"]]
    costs = [q["usage"]["cost_usd"] for q in qs if q["usage"]]
    lat = [q["latency_ms"] for q in qs]
    m = {
        "retrieval_hit_at_1": f'{sum(q["hit_at_1"] for q in ans)}/{len(ans)}',
        "retrieval_hit_at_k": f'{sum(q["hit"] for q in ans)}/{len(ans)}',
        "answer_accuracy": f'{sum(q["correct"] for q in ans)}/{len(ans)}',
        "false_refusals": f'{sum(q["refused"] for q in ans)}/{len(ans)}',
        "correct_refusals": f'{sum(q["correct"] for q in unans)}/{len(unans)}',
        "refused_by_threshold": f'{sum(q["reason"] == "weak_match" for q in unans)}/{len(unans)}',
        "citations_hit_expected_doc": f'{sum(bool(q["cites_expected_doc"]) for q in answered if q["answerable"])}/{sum(1 for q in answered if q["answerable"])}',
        "answers_to_unanswerable": sum(not q["refused"] for q in unans),
        "cross_tenant_leaks": sum(q["leaked_other_company"] or q["leaked_in_answer"] for q in qs),
        "model_calls": len(costs),
        "total_cost_usd": round(sum(costs), 4),
        "avg_cost_per_model_call_usd": round(statistics.mean(costs), 6) if costs else 0,
        "latency_ms_median": round(statistics.median(lat)),
        "latency_ms_max": max(lat),
    }
    report["metrics"] = m

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"week2-{report['run']}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = [
        "# Week 2 eval: cited answers (SYNTHETIC data)",
        "",
        f"Run {dt.datetime.fromtimestamp(report['run']).isoformat(timespec='seconds')}, model `{report['model']}`, top_k {report['top_k']}.",
        "20 questions asked as company A: 14 answerable, 4 not in any document, 2 only answerable from company B's document.",
        "Graded by key facts in the answer (string match). Small synthetic set: treat numbers as a smoke test, not a benchmark.",
        "",
        "Known limits of this run:",
        "- Each test document is one chunk, so company A has only a handful of chunks and hit@k is close to",
        "  automatic. hit@1 (right document ranked first) is the more useful retrieval number here.",
        "- The threshold is set and measured on the same 20 questions, so it is optimistic.",
        "  Week 4 adds a larger corpus and a held-out question set.",
        "",
        "## Results",
        "",
        "| Metric | Value |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in m.items()],
        "",
        "## Threshold",
        "",
        f"- refuse_below = {report['threshold']['refuse_below']} (lowest answerable top similarity "
        f"{report['threshold']['min_answerable_top']} minus {THRESHOLD_MARGIN})",
        f"- highest unanswerable top similarity: {report['threshold']['max_unanswerable_top']}",
        "",
        "## API checks",
        "",
        *[f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in report["checks"].items()],
        "",
        f"Ingestion: {report['ingest']['chunks']} in {report['ingest']['seconds']} s.",
        "",
        "## Per question",
        "",
        "| id | answerable | top sim | refused (reason) | correct | cites expected doc | cost $ |",
        "|---|---|---|---|---|---|---|",
        *[
            f"| {q['id']} | {q['answerable']} | {q['top_similarity']:.3f} | {q['refused']} ({q['reason'] or '-'}) | "
            f"{q['correct']} | {q['cites_expected_doc'] if q['cites_expected_doc'] is not None else '-'} | "
            f"{q['usage']['cost_usd'] if q['usage'] else 0} |"
            for q in qs
        ],
    ]
    (REPO / "docs" / "eval-week2.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"metrics": m, "threshold": report["threshold"], "checks": report["checks"]}, indent=2))


if __name__ == "__main__":
    main()
