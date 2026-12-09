"""Ask eval on the Brightcart policies: one run of a question file through /ask, graded on facts and citations.

Creates a throwaway user and company, uploads the policies with "<id> <title>" titles (as setup_demo.py
does), ingests them, asks every question (optionally one split), and deletes everything it created. No
reranker (the cloud API has none). Week 13: item-to-category questions (`week13/categories.json`).
Writes docs/eval-week13-<label>.md and api/eval/results/week13-<label>-<run>.json.

    cd api; uv run --env-file .env python -m eval.kb_ask_eval --kb D:/ops_automation_agent/retrieval/kb         --questions week13/categories.json --split dev --label categories-dev-before
"""

import argparse
import json
import os
import re
import time
import uuid
from pathlib import Path

from supabase import create_client

from eval.run_eval import OPTS, REPO, make_user
from eval.setup_demo import doc_title

HERE = Path(__file__).parent


def grade(q: dict, r: dict) -> dict:
    # "15-day window" states the same fact as "15 days" (the first run graded it wrong; both settings alike)
    text = re.sub(r"(\d+)-day\b", r"\1 days", (r.get("answer") or "").lower())
    cited = [s["title"] or "" for s in r.get("sources", []) if s["n"] in (r.get("citations") or [])]
    facts = all(f.lower() in text for f in q.get("all_of", [])) and (
        not q.get("any_of") or any(f.lower() in text for f in q["any_of"]))
    cites = any(t.startswith(q["expected"] + " ") for t in cited)
    sent = any((s["title"] or "").startswith(q["expected"] + " ") for s in r.get("sources", []))
    correct = (not r["refused"]) and facts and cites
    if q["kind"] == "refuse":  # no category plainly fits: it must not hand out a window
        correct = r["refused"] or not any(f.lower() in text for f in q["forbidden"])
    return {"refused": r["refused"], "reason": r.get("reason"), "facts_ok": facts, "cites_expected": cites,
            "expected_sent": sent, "n_sources": len(r.get("sources", [])),
            "correct": correct, "cost_usd": (r.get("usage") or {}).get("cost_usd") or 0.0, "answer": r.get("answer")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--kb", required=True, help="the Ops repo's retrieval/kb folder (POL-*.md)")
    p.add_argument("--questions", required=True, help="question file under api/eval")
    p.add_argument("--split", default="all", help="dev, test or all")
    p.add_argument("--label", required=True)
    args = p.parse_args()
    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    from fastapi.testclient import TestClient

    from app.config import BUCKET, get_settings
    from app.main import app

    get_settings.cache_clear()
    s = get_settings()
    questions = [q for q in json.loads((HERE / args.questions).read_text(encoding="utf-8"))["questions"]
                 if args.split == "all" or q.get("split") == args.split]
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    out = {"run": run, "model": s.answer_model, "label": args.label, "results": {}}
    try:
        u = make_user(admin, s, "refs", run, created)
        co = u["client"].rpc("create_company", {"company_name": f"Brightcart refs eval {run}"}).execute().data
        created["companies"].append(co)
        api = TestClient(app)
        auth = {"Authorization": f"Bearer {u['token']}"}
        for f in sorted(Path(args.kb).glob("POL-*.md")):
            path = f"{co}/{uuid.uuid4()}-{f.name}"
            u["client"].storage.from_(BUCKET).upload(path, f.read_bytes(), {"content-type": "text/markdown"})
            created["files"].append(path)
            doc = u["client"].table("documents").insert(
                {"company_id": co, "title": doc_title(f), "storage_path": path}).execute().data[0]
            res = api.post(f"/ingest/{doc['id']}", headers=auth)
            assert res.status_code == 200, f"ingest {f.name}: {res.status_code} {res.text}"
        rows = {}
        for q in questions:
            res = api.post("/ask", json={"company_id": co, "question": q["question"]}, headers=auth)
            assert res.status_code == 200, f"ask {q['id']}: {res.status_code} {res.text}"
            rows[q["id"]] = grade(q, res.json())
            print(q["id"], "ok" if rows[q["id"]]["correct"] else "WRONG", flush=True)
        out["results"] = rows
    finally:
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"week13-{args.label}-{run}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    write_report(out, questions)


def write_report(out: dict, questions: list[dict]):
    res = out["results"]
    kinds = sorted({q["kind"] for q in questions})
    lines = [
        f"# Week 13 Ask eval: {out['label']}",
        "",
        f"Run {out['run']}, model `{out['model']}`, vector search, no reranker (as in the cloud), Brightcart "
        "policies. Correct = answered, key facts present, expected document cited; for kind=refuse, correct = "
        "refused or no forbidden fact stated.",
        "",
        "| kind | correct |",
        "|---|---|",
        *[f"| {k} | {sum(res[q['id']]['correct'] for q in questions if q['kind'] == k)}/"
          f"{sum(q['kind'] == k for q in questions)} |" for k in kinds],
        f"| cost | ${sum(r['cost_usd'] for r in res.values()):.4f} |",
        "",
        "| id | split | kind | result | answer |",
        "|---|---|---|---|---|",
    ]
    for q in questions:
        r = res[q["id"]]
        verdict = "ok" if r["correct"] else "WRONG (" + (r["reason"] if r["refused"] else
                  f"facts {r['facts_ok']}, cited {r['cites_expected']}") + ")"
        answer = (r["answer"] or "").replace("|", "/").replace("\n", " ")[:120]
        lines.append(f"| {q['id']} | {q.get('split', '')} | {q['kind']} | {verdict} | {answer} |")
    (REPO / "docs" / f"eval-week13-{out['label']}.md").write_text("\n".join(lines) + "\n", encoding="utf-8",
                                                                  newline="\n")
    print("\n".join(lines[4:5 + len(kinds) + 2]))


if __name__ == "__main__":
    main()
