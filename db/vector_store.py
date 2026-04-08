"""
db/vector_store.py
------------------
WHY THIS FILE EXISTS:
  Regular databases are great for exact lookups: "find task with id=5".
  But what if you want to search notes by meaning, not exact words?
  e.g. searching "project delay" should find a note that says "launch postponed".

  ChromaDB is a vector database. It converts text into a list of numbers
  (called an "embedding") that captures the meaning. Two texts with similar
  meanings get similar numbers. Searching = finding the closest numbers.

HOW IT WORKS:
  1. You save a note → we store the text in ChromaDB
  2. ChromaDB converts it to an embedding automatically
  3. You search "project delay" → ChromaDB converts that to numbers too
  4. It finds notes whose numbers are closest → those are semantically similar
"""

import chromadb
import os

# Where ChromaDB persists its data on disk.
CHROMA_PATH = os.getenv("CHROMA_PATH", "./chroma_data")

# Create a persistent ChromaDB client.
# "persistent" means data survives restarts (unlike in-memory).
_client = chromadb.PersistentClient(path=CHROMA_PATH)

# A "collection" is like a table in ChromaDB — it holds a group of embeddings.
# get_or_create_collection is safe to call multiple times.
notes_collection = _client.get_or_create_collection(
    name="notes",
    metadata={"hnsw:space": "cosine"},   # cosine similarity = best for text
)


def add_note_to_vector_store(note_id: int, title: str, content: str, tags: list[str]) -> None:
    """
    Store a note in ChromaDB so it's searchable by meaning.
    Called every time a new note is saved.

    Args:
        note_id: The SQLite row id (links ChromaDB back to the real note)
        title:   Note title
        content: Full note text
        tags:    List of tag strings
    """
    # We combine title + content + tags into one string for better search coverage
    full_text = f"{title}\n{content}\nTags: {', '.join(tags)}"

    notes_collection.upsert(
        ids=[str(note_id)],         # must be a string, unique per document
        documents=[full_text],       # the text ChromaDB will embed
        metadatas=[{                 # extra data we can filter on
            "note_id": note_id,
            "title": title,
            "tags": ",".join(tags),
        }],
    )


def search_notes(query: str, n_results: int = 5) -> list[dict]:
    """
    Find notes semantically similar to the query string.

    Returns a list of dicts with: note_id, title, distance
    (distance close to 0 = very similar, close to 1 = not similar)
    """
    results = notes_collection.query(
        query_texts=[query],
        n_results=min(n_results, notes_collection.count() or 1),
    )

    hits = []
    if results and results["ids"] and results["ids"][0]:
        for i, doc_id in enumerate(results["ids"][0]):
            hits.append({
                "note_id": int(doc_id),
                "title": results["metadatas"][0][i].get("title", ""),
                "distance": round(results["distances"][0][i], 3),
            })
    return hits


def delete_note_from_vector_store(note_id: int) -> None:
    """Remove a note from ChromaDB (called when a note is deleted from SQLite)."""
    notes_collection.delete(ids=[str(note_id)])
