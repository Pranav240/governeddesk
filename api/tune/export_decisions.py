"""Week 7: turn one company's approver decisions into preference data.

    uv run --env-file .env python -m tune.export_decisions --company <company uuid>

- edit: a pair. chosen = the reply the approver approved, rejected = the Ops agent's draft.
- approve / reject: no pair (one reply only). Kept as single examples marked good or bad, which
  methods such as KTO can use; DPO needs pairs.
One company per file: tuning on several companies' replies would mix their data, which
GovernedDesk promises never to do. Writes tuning/data/real-<company>.jsonl (git-ignored: real
customer text). The order facts live in the Ops agent, so these prompts are shorter than the
synthetic ones; that difference is noted in decision 19.
"""

import argparse
import json
from pathlib import Path

from app.supa import admin_client
from tune.build_data import REPLY_SYSTEM

OUT = Path(__file__).parent.parent.parent / "tuning" / "data"


def prompt(req: dict, action: dict) -> list[dict]:
    act = "None." if not action.get("action") else json.dumps({"action": action["action"],
                                                                "args": action.get("args")})
    return [{"role": "system", "content": REPLY_SYSTEM},
            {"role": "user", "content": f"Customer message:\n{req['text']}\n\nAction taken: {act}\n"
                                        "(Order facts are kept by the Ops agent and are not shown here.)"}]


def rows_for(decisions: list[dict], requests: dict[str, dict]) -> list[dict]:
    rows = []
    for d in decisions:
        req = requests.get(d["request_id"])
        draft = (d.get("proposed_action") or {}).get("reply")
        if not req or not draft or not d.get("sent"):  # only decisions the Ops agent accepted
            continue
        base = {"id": d["id"], "synthetic": False, "source": "real decision", "decision": d["decision"],
                "prompt": prompt(req, d["proposed_action"])}
        # An edit that changed only the arguments keeps the draft reply: chosen == rejected would be a
        # pair with nothing to learn, so it counts as the approver accepting that reply (week 13).
        if d["decision"] == "edit" and d.get("edited_reply") and d["edited_reply"].strip() != draft.strip():
            rows.append({**base, "chosen": d["edited_reply"], "rejected": draft,
                         "edited_args": d.get("edited_args")})
        else:
            rows.append({**base, "completion": draft, "label": d["decision"] in ("approve", "edit")})
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--company", required=True)
    args = parser.parse_args()
    db = admin_client()
    decisions = db.table("decisions").select("*").eq("company_id", args.company).execute().data
    requests = {r["id"]: r for r in db.table("assist_requests").select("id,text")
                .eq("company_id", args.company).execute().data}
    rows = rows_for(decisions, requests)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"real-{args.company}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    pairs = sum("chosen" in r for r in rows)
    print(f"{len(decisions)} decisions -> {pairs} pairs, {len(rows) - pairs} single examples -> {path}")


if __name__ == "__main__":
    main()
