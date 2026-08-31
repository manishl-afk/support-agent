"""Knowledge base: chunk KB docs, embed, store in ChromaDB, search semantically.

Same RAG pattern as Project 1, tuned for FAQ-style content: smaller chunks,
because support answers are short and precise rather than narrative."""
import uuid
from pathlib import Path

import chromadb
import ollama

KB_DIR = Path("kb")
CHUNK_SIZE = 500        # smaller than Project 1's 800 - FAQ answers are short
CHUNK_OVERLAP = 100
TOP_K = 5
MIN_CHUNK_CHARS = 120   # below this a chunk is a heading or stub, not an answer
EMBED_MODEL = "nomic-embed-text"

# Distance above this means retrieval found nothing genuinely relevant. Tuned by
# observation: on-target hits land ~200-360, brand-name-only matches ~240+ on
# junk chunks, and truly unrelated content sits well above 450.
WEAK_MATCH_DISTANCE = 430.0

chroma = chromadb.PersistentClient(path="data/chroma")
collection = chroma.get_or_create_collection(name="support_kb")


def _chunk(text: str, source: str) -> list[tuple[str, str]]:
    """Split on markdown headings first, then by size. Returns (chunk, section) pairs."""
    chunks: list[tuple[str, str]] = []
    current_section = source
    buffer: list[str] = []

    def flush():
        if not buffer:
            return
        body = "\n".join(buffer).strip()
        # Drop heading-only and stub chunks. A chunk that is just
        # "# Product and Features - Nimbus Notes" contains no answer, but it is
        # almost pure brand name, so it outranks real content whenever the
        # agent puts the company name in its search query.
        if len(body) < MIN_CHUNK_CHARS:
            return
        # Sub-split anything still too long
        start = 0
        while start < len(body):
            chunks.append((body[start:start + CHUNK_SIZE], current_section))
            start += CHUNK_SIZE - CHUNK_OVERLAP

    for line in text.splitlines():
        if line.startswith("## "):
            flush()
            buffer = []
            current_section = line[3:].strip()
        buffer.append(line)
    flush()
    return [(c.strip(), s) for c, s in chunks if c.strip()]


def _embed(texts: list[str]) -> list[list[float]]:
    return [ollama.embeddings(model=EMBED_MODEL, prompt=t)["embedding"] for t in texts]


def index_kb() -> dict:
    """(Re)build the whole index from files in kb/. Returns a summary."""
    files = sorted(KB_DIR.glob("*.md"))
    if not files:
        return {"files": 0, "chunks": 0, "error": f"No .md files found in {KB_DIR.resolve()}"}

    # Wipe and rebuild - KB updates should never leave stale chunks behind
    existing = collection.get()["ids"]
    if existing:
        collection.delete(ids=existing)

    total = 0
    for path in files:
        pairs = _chunk(path.read_text(encoding="utf-8"), path.stem)
        if not pairs:
            continue
        texts = [c for c, _ in pairs]
        # Embed "topic: section" alongside the body so a query like "refund policy"
        # matches the Refund policy section even when the body never repeats the
        # phrase. Store the raw text as the document so the agent reads clean prose.
        embed_inputs = [f"{path.stem} - {section}\n{c}" for c, section in pairs]
        collection.add(
            ids=[f"{path.stem}-{uuid.uuid4().hex[:8]}" for _ in pairs],
            documents=texts,
            embeddings=_embed(embed_inputs),
            metadatas=[{"source": path.name, "section": s} for _, s in pairs],
        )
        total += len(pairs)

    return {"files": len(files), "chunks": total}


def search(query: str, top_k: int = TOP_K) -> list[dict]:
    """Semantic search. Returns passages with source, section, and distance."""
    if collection.count() == 0:
        return []
    q_vec = _embed([query])[0]
    res = collection.query(
        query_embeddings=[q_vec],
        n_results=min(top_k, collection.count()),
    )
    return [
        {"text": d, "source": m["source"], "section": m["section"], "distance": dist}
        for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]


def kb_stats() -> dict:
    return {"chunks": collection.count()}


if __name__ == "__main__":
    # ponytail: self-check that indexing and retrieval both work
    summary = index_kb()
    print("Indexed:", summary)
    assert summary["chunks"] > 0, "nothing indexed"

    # Retrieval must land on the right SECTION. Checking for a literal keyword in
    # the top chunk is too brittle - a section is split across several chunks and
    # any of them is a legitimate top hit.
    cases = [
        ("can I get my money back", "Refund policy"),
        ("reset password", "Password reset"),
        ("Nimbus Notes refund policy", "Refund policy"),   # brand name must not derail it
    ]
    for query, expected_section in cases:
        hits = search(query)
        assert hits, f"search returned nothing for {query!r}"
        sections = [h["section"] for h in hits]
        assert expected_section in sections, (
            f"{query!r} -> expected {expected_section!r} in top {len(hits)}, got {sections}"
        )
        print(f"  OK  {query!r} -> {sections[0]!r}")
    print("knowledge_base.py self-check OK")
