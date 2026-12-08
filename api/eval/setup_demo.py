"""Week 11: set up the shared demo company (migration 20261207000000_demo_company.sql).

Creates "Brightcart (demo)" (is_demo), links it to the Ops agent's tenant, and loads the Ops repo's
27 synthetic Brightcart policies as its documents, so the Answer route can cite them. Safe to run
again: it reuses the company, the link and any document with the same title.
Document titles are "<id> <title>" from each file's front matter (e.g. "POL-001 Refund policy overview"),
so the documents list and the answer citations say what a policy is about. A document still titled
with its file name (first version of this script) is renamed and processed again, because each chunk
keeps the title it was processed with.

    cd api; uv run --env-file .env python eval/setup_demo.py --kb D:/ops_automation_agent/retrieval/kb

Uses the secret key (owner setup), like the e2e script. The documents have no uploader.
"""

import argparse
import re
import uuid
from pathlib import Path

from app.ingest import BUCKET, ingest_document
from app.supa import admin_client

NAME = "Brightcart (demo)"


def doc_title(f: Path) -> str:
    """'POL-001 Refund policy overview' from the front matter; the file name if there is none."""
    head = f.read_text(encoding="utf-8").split("\n---", 1)[0]
    found = re.search(r"^title:\s*(.+?)\s*$", head, re.M)
    return f"{f.stem} {found.group(1).strip()}" if found else f.name


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--kb", required=True, help="the Ops repo's retrieval/kb folder (POL-*.md)")
    p.add_argument("--tenant", default="brightcart")
    args = p.parse_args()
    files = sorted(Path(args.kb).glob("POL-*.md"))
    if len(files) != 27:
        raise SystemExit(f"expected 27 POL-*.md files in {args.kb}, found {len(files)}")

    db = admin_client()
    demos = db.table("companies").select("id, name").eq("is_demo", True).order("created_at").execute().data
    mine = [c for c in demos if c["name"] == NAME]
    if mine:
        cid = mine[0]["id"]
        print(f"demo company exists: {cid}")
    else:
        if demos:
            raise SystemExit(f"another demo company exists ({demos[0]['name']}); not creating a second one")
        cid = db.table("companies").insert({"name": NAME, "is_demo": True}).execute().data[0]["id"]
        print(f"demo company created: {cid}")

    link = db.table("ops_links").select("company_id").eq("ops_tenant_id", args.tenant).execute().data
    if not link:
        db.table("ops_links").insert({"company_id": cid, "ops_tenant_id": args.tenant}).execute()
        print(f"linked to Ops tenant {args.tenant}")
    elif link[0]["company_id"] != cid:
        raise SystemExit(f"Ops tenant {args.tenant} is already linked to company {link[0]['company_id']}")
    else:
        print(f"already linked to Ops tenant {args.tenant}")

    have = {d["title"]: d for d in db.table("documents").select("id, title, status").eq("company_id", cid)
            .execute().data}
    for f in files:
        title = doc_title(f)
        doc = have.get(title)
        if not doc and f.name in have:  # old file-name title: rename, then process again for the chunks
            doc = have[f.name]
            db.table("documents").update({"title": title}).eq("id", doc["id"]).execute()
            doc["status"] = "renamed"
        if doc and doc["status"] == "ready":
            continue
        if not doc:
            path = f"{cid}/{uuid.uuid4()}-{f.name}"
            db.storage.from_(BUCKET).upload(path, f.read_bytes(), {"content-type": "text/markdown"})
            doc = db.table("documents").insert({"company_id": cid, "title": title, "storage_path": path,
                                                "uploaded_by": None}).execute().data[0]
        out = ingest_document(doc["id"])
        print(f"{title}: {out['chunks']} chunks")

    docs = db.table("documents").select("status").eq("company_id", cid).execute().data
    print(f"documents: {len(docs)}, ready: {sum(d['status'] == 'ready' for d in docs)}")


if __name__ == "__main__":
    main()
