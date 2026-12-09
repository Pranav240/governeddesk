"""Week 13: Ask also sends documents that retrieved chunks cite ("see POL-002"), offline."""

import pytest

from app import answer
from app.config import get_settings


class Query:
    def __init__(self, rows, log):
        self.rows, self.log, self.filters = rows, log, {}

    def select(self, *_):
        return self

    def eq(self, col, val):
        self.filters[col] = val
        return self

    def like(self, col, pattern):
        self.filters[col] = pattern
        return self

    def execute(self):
        self.log.append(dict(self.filters))
        prefix = self.filters["metadata->>title"].rstrip("%")
        hit = [r for r in self.rows if r["company_id"] == self.filters["company_id"]
               and r["metadata"]["title"].startswith(prefix)]
        return type("R", (), {"data": [dict(r) for r in hit]})()


def chunk(cid, title, content, emb, company="c1"):
    return {"id": cid, "document_id": f"d-{title[:7]}", "chunk_index": 0, "content": content,
            "metadata": {"title": title}, "embedding": emb, "company_id": company}


TABLE = [
    chunk(2, "POL-002 Return windows", "Electronics: 15 days.", [1.0, 0.0]),
    chunk(3, "POL-002 Return windows", "Gift cards: none.", [0.0, 1.0]),
    chunk(5, "POL-0021 Something else", "not POL-002", [1.0, 0.0]),
    chunk(7, "POL-007 Lost packages", "Lost in transit.", [1.0, 0.0]),
    chunk(8, "POL-008 Approval", "Over $500.", [1.0, 0.0]),
    chunk(9, "POL-002 Return windows", "Other company.", [1.0, 0.0], company="c2"),
]


@pytest.fixture
def db(monkeypatch):
    for k, v in {"SUPABASE_URL": "http://x", "SUPABASE_PUBLISHABLE_KEY": "p", "SUPABASE_SECRET_KEY": "s"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    log, tokens = [], []
    monkeypatch.setattr(answer, "user_client",
                        lambda token: tokens.append(token) or type("C", (), {"table": lambda s, n: Query(TABLE, log)})())
    monkeypatch.setattr(answer, "embed_query", lambda q: [1.0, 0.0])
    yield log, tokens, monkeypatch
    get_settings.cache_clear()


def top(content, title="POL-001 Refund overview"):
    return [{"id": 1, "document_id": "d1", "content": content, "metadata": {"title": title}, "similarity": 0.8}]


def test_a_cited_document_is_added_with_its_best_chunk(db):
    log, tokens, _ = db
    rows = answer.with_references("tok", "c1", "refund days?", top("Within the return window (see POL-002)."))
    assert [r["id"] for r in rows] == [1, 2]  # chunk 2 matches the question better than chunk 3
    assert rows[1]["via_reference"] and rows[1]["similarity"] == pytest.approx(1.0) and "embedding" not in rows[1]
    assert tokens == ["tok"] and log[0]["company_id"] == "c1"  # as the user, in this company only (RLS too)


def test_at_most_two_new_documents_in_text_order_skipping_ones_already_found(db):
    rows = top("See POL-002, POL-007 and POL-008.") + top("x", title="POL-002 Return windows")
    rows = answer.with_references("t", "c1", "q", rows)
    assert [r["metadata"]["title"] for r in rows[2:]] == ["POL-007 Lost packages", "POL-008 Approval"]


def test_unknown_ids_and_prefix_lookalikes_add_nothing(db):
    rows = answer.with_references("t", "c1", "q", top("Order ORD-1042, see POL-021."))
    assert len(rows) == 1


def test_off_or_no_references_makes_no_lookup(db):
    log, tokens, mp = db
    assert len(answer.with_references("t", "c1", "q", top("No references here."))) == 1
    mp.setenv("FOLLOW_REFERENCES", "0")
    get_settings.cache_clear()
    assert len(answer.with_references("t", "c1", "q", top("see POL-002"))) == 1
    assert tokens == [] and log == []
