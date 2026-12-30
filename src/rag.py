"""Runbook retrieval backed by an in-memory ChromaDB collection."""

from __future__ import annotations

import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import TypedDict

import chromadb
from chromadb.config import Settings

RUNBOOK_DIR = Path(__file__).resolve().parent.parent / "data" / "runbooks"
COLLECTION_NAME = "runbooks"
_index_lock = threading.Lock()


class RunbookMatch(TypedDict):
    source: str
    title: str
    matched_section: str
    distance: float
    content: str


def _split_sections(markdown: str) -> tuple[str, list[tuple[str, str]]]:
    """Return the document title and its (heading, body) level-two sections."""
    header, *parts = markdown.split("\n## ")
    title = header.strip().removeprefix("# ").strip()
    sections = []
    for part in parts:
        heading, _, body = part.partition("\n")
        sections.append((heading.strip(), body.strip()))
    return title, sections


@lru_cache(maxsize=1)
def _get_collection() -> chromadb.Collection:
    """Index every runbook, one chunk per section, using the default ONNX embeddings."""
    ids, documents, metadatas = [], [], []
    for path in sorted(RUNBOOK_DIR.glob("*.md")):
        title, sections = _split_sections(path.read_text(encoding="utf-8"))
        for heading, body in sections:
            ids.append(f"{path.stem}:{heading}")
            # Repeat the title so each chunk keeps its context when embedded.
            documents.append(f"{title} - {heading}\n{body}")
            metadatas.append({"source": path.name, "title": title, "section": heading})
    if not ids:
        raise FileNotFoundError(f"No runbooks found in {RUNBOOK_DIR}")

    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    collection = client.get_or_create_collection(
        COLLECTION_NAME, configuration={"hnsw": {"space": "cosine"}}
    )
    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return collection


def query_runbooks(query: str, top_k: int = 2) -> list[RunbookMatch]:
    """Return the `top_k` most relevant runbooks, best match first.

    Sections are searched individually, but each result carries the whole runbook so that
    a match on symptoms also returns the remediation steps.
    """
    if not query.strip():
        raise ValueError("query must not be empty")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    with _index_lock:  # concurrent first calls must not build the index twice
        collection = _get_collection()
    # Rank every chunk (the corpus is tiny) so that top_k counts distinct runbooks.
    result = collection.query(
        query_texts=[query],
        n_results=collection.count(),
        include=["metadatas", "distances"],
    )

    matches: dict[str, RunbookMatch] = {}
    for metadata, distance in zip(result["metadatas"][0], result["distances"][0]):
        source = str(metadata["source"])
        if source in matches:
            continue
        matches[source] = RunbookMatch(
            source=source,
            title=str(metadata["title"]),
            matched_section=str(metadata["section"]),
            distance=round(float(distance), 4),
            content=(RUNBOOK_DIR / source).read_text(encoding="utf-8"),
        )
        if len(matches) == top_k:
            break
    return list(matches.values())


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "redis rejecting writes out of memory"
    for match in query_runbooks(question):
        print(f"{match['distance']:.4f}  {match['source']}  ({match['matched_section']})")
