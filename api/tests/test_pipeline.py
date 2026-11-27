"""Offline tests: no network, no model calls."""

from app.ingest import chunk_pages, extract_pages


def test_extract_markdown_and_text():
    assert extract_pages(b"# Title\nHello", "x/1-a.md") == [(None, "# Title\nHello")]
    assert extract_pages("Café".encode(), "x/1-a.TXT") == [(None, "Café")]


def test_extract_rejects_other_types():
    try:
        extract_pages(b"MZ", "x/1-tool.exe")
    except ValueError as e:
        assert ".exe" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_chunking_keeps_page_and_overlaps():
    text = " ".join(f"word{i}" for i in range(600))  # about 4,000 characters
    chunks = chunk_pages([(3, text), (4, "   ")])
    assert len(chunks) >= 4
    assert all(c["page"] == 3 for c in chunks)  # blank page 4 adds nothing
    assert all(len(c["content"]) <= 1000 for c in chunks)
    first_tail = chunks[0]["content"].split()[-1]
    assert first_tail in chunks[1]["content"]  # overlap carries context across chunks
