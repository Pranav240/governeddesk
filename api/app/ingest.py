"""Ingestion: file -> text -> chunks -> embeddings -> document_chunks rows."""

from functools import lru_cache
from io import BytesIO

from docx import Document
from fastembed import TextEmbedding
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from .config import BUCKET
from .supa import admin_client

EMBED_MODEL = "BAAI/bge-small-en-v1.5"  # 384 dims, matches vector(384)
# bge v1.5 recommends this prefix on queries (not on passages) for retrieval.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
CHUNK_SIZE = 1000  # characters, about 250 tokens; bge-small reads up to 512 tokens
CHUNK_OVERLAP = 150

_splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    return TextEmbedding(EMBED_MODEL)


def embed_passages(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _model().embed(texts, batch_size=32)]


def embed_query(question: str) -> list[float]:
    return next(iter(_model().embed([QUERY_PREFIX + question]))).tolist()


def extract_pages(data: bytes, filename: str) -> list[tuple[int | None, str]]:
    """Return (page number or None, text) pairs."""
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        reader = PdfReader(BytesIO(data))
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    if ext == "docx":
        doc = Document(BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return [(None, "\n".join(parts))]
    if ext in ("txt", "md"):
        return [(None, data.decode("utf-8", errors="replace"))]
    raise ValueError(f"Unsupported file type: .{ext}")


def chunk_pages(pages: list[tuple[int | None, str]]) -> list[dict]:
    chunks = []
    for page, text in pages:
        for piece in _splitter.split_text(text):
            if piece.strip():
                chunks.append({"content": piece.strip(), "page": page})
    return chunks


def ingest_document(document_id: str) -> dict:
    """Process one document. The caller must already have checked the user may do this."""
    admin = admin_client()
    doc = (
        admin.table("documents")
        .select("id, company_id, title, storage_path")
        .eq("id", document_id)
        .single()
        .execute()
        .data
    )
    admin.table("documents").update({"status": "processing"}).eq("id", document_id).execute()
    try:
        data = admin.storage.from_(BUCKET).download(doc["storage_path"])
        chunks = chunk_pages(extract_pages(data, doc["storage_path"]))
        if not chunks:
            raise ValueError("No text found in the file (a scanned PDF has no text layer).")
        vectors = embed_passages([c["content"] for c in chunks])
        rows = [
            {
                "company_id": doc["company_id"],
                "document_id": doc["id"],
                "chunk_index": i,
                "content": c["content"],
                "metadata": {"title": doc["title"], "page": c["page"]},
                "embedding": vec,
            }
            for i, (c, vec) in enumerate(zip(chunks, vectors))
        ]
        # Re-ingesting replaces old chunks.
        admin.table("document_chunks").delete().eq("document_id", document_id).execute()
        for start in range(0, len(rows), 100):
            admin.table("document_chunks").insert(rows[start : start + 100]).execute()
        admin.table("documents").update({"status": "ready"}).eq("id", document_id).execute()
        return {"document_id": document_id, "chunks": len(rows), "status": "ready"}
    except Exception:
        admin.table("documents").update({"status": "failed"}).eq("id", document_id).execute()
        raise
