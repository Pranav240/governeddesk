"""Week 13: does following references ("see POL-002") help /ask? Same questions, references off then on.

Creates a throwaway user and company, uploads the Brightcart policies with "<id> <title>" titles (as
setup_demo.py does), ingests them, asks every question in eval/week13/references.json through /ask
with FOLLOW_REFERENCES=0 and then 2, and deletes everything it created. No reranker (the cloud API has
none). Writes docs/eval-week13-references.md and api/eval/results/week13-references-<run>.json.

    cd api; uv run --env-file .env python -m eval.refs_eval --kb D:/ops_automation_agent/retrieval/kb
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
SETTINGS = {"off": "0", "on": "2"}


def grade(q: dict, r: dict) -> dict:
    # "15-day window" states the same fact as "15 days" (the first run graded it wrong; both settings alike)
    text = re.sub(r"(\d+)-day\b", r"\1 days", (r.get("answer") or "").lower())
    cited = [s["title"] or "" for s in r.get("sources", []) if s["n"] in (r.get("citations") or [])]
    facts = all(f.lower() in text for f in q.get("all_of", [])) and (
        not q.get("any_of") or any(f.lower() in text for f in q["any_of"]))
    cites = any(t.startswith(q["expected"] + " ") for t in cited)
    sent = any((s["title"] or "").startswith(q["expected"] + " ") for s in r.get("sources", []))
    return {"refused": r["refused"], "reason": r.get("reason"), "facts_ok": facts, "cites_expected": cites,
            "expected_sent": sent, "n_sources": len(r.get("sources", [])),
            "correct": (not r["refused"]) and facts and cites, "cost_usd": r.get("cost_usd") or 0.0,
            "answer": r.get("answer")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--kb", required=True, help="the Ops repo's retrieval/kb folder (POL-*.md)")
    args = p.parse_args()
    os.environ["RERANK_URL"] = ""
    os.environ["USER_DAILY_CALLS"] = "1000"
    from fastapi.testclient import TestClient

    from app.config import BUCKET, get_settings
    from app.main import app

    get_settings.cache_clear()
    s = get_settings()
    questions = json.loads((HERE / "week13" / "references.json").read_text(encoding="utf-8"))["questions"]
    admin = create_client(s.supabase_url, s.secret_key, OPTS)
    created = {"users": [], "companies": [], "files": []}
    run = int(time.time())
    out = {"run": run, "model": s.answer_model, "results": {}}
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
        for name, value in SETTINGS.items():
            os.environ["FOLLOW_REFERENCES"] = value
            get_settings.cache_clear()
            rows = {}
            for q in questions:
                res = api.post("/ask", json={"company_id": co, "question": q["question"]}, headers=auth)
                assert res.status_code == 200, f"ask {q['id']}: {res.status_code} {res.text}"
                rows[q["id"]] = grade(q, res.json())
                print(name, q["id"], "ok" if rows[q["id"]]["correct"] else "WRONG", flush=True)
            out["results"][name] = rows
    finally:
        if created["files"]:
            admin.storage.from_(BUCKET).remove(created["files"])
        if created["companies"]:
            admin.table("companies").delete().in_("id", created["companies"]).execute()
        for uid in created["users"]:
            admin.auth.admin.delete_user(uid)

    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"week13-references-{run}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    write_report(out, questions)


def write_report(out: dict, questions: list[dict]):
    res = out["results"]

    def score(name, kind):
        qs = [q for q in questions if q["kind"] == kind]
        return f"{sum(res[name][q['id']]['correct'] for q in qs)}/{len(qs)}"

    lines = [
        "# Week 13: following document references in /ask",
        "",
        f"Run {out['run']}, model `{out['model']}`, vector search, no reranker (as in the cloud), "
        "Brightcart demo policies. Questions: `api/eval/week13/references.json` (synthetic, written fresh).",
        "Correct = answered, key facts present, and the expected document cited.",
        "",
        "| | references off | references on |",
        "|---|---|---|",
        *[f"| {k} | {score('off', k)} | {score('on', k)} |" for k in ("reference", "direct", "seen")],
        "| sources sent (mean) | "
        + " | ".join(f"{sum(r['n_sources'] for r in res[n].values()) / len(res[n]):.1f}" for n in ("off", "on"))
        + " |",
        "| cost | " + " | ".join(f"${sum(r['cost_usd'] for r in res[n].values()):.4f}" for n in ("off", "on")) + " |",
        "",
        "| id | kind | expected | off | on |",
        "|---|---|---|---|---|",
    ]
    for q in questions:
        cells = []
        for n in ("off", "on"):
            r = res[n][q["id"]]
            cells.append("ok" if r["correct"] else "WRONG (" + (r["reason"] if r["refused"] else
                         f"facts {r['facts_ok']}, cited {r['cites_expected']}, sent {r['expected_sent']}") + ")")
        lines.append(f"| {q['id']} | {q['kind']} | {q['expected']} | {cells[0]} | {cells[1]} |")
    (REPO / "docs" / "eval-week13-references.md").write_text("\n".join(lines) + "\n", encoding="utf-8",
                                                              newline="\n")
    print("\n".join(lines[6:11]))


if __name__ == "__main__":
    main()
