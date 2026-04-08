"""
mcp/notes_tools.py
------------------
MCP tool definitions and executor for the Knowledge Agent.
Handles notes: saving to SQLite + ChromaDB, and semantic search.

KEY CONCEPT — Dual storage:
  Every note is saved in TWO places:
    1. SQLite  — for reliable storage, retrieval by ID, full content
    2. ChromaDB — for semantic search (find notes by meaning, not exact words)

  When you search, ChromaDB finds the relevant note IDs, then we fetch
  the full content from SQLite.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from db.models import Note
from db.vector_store import add_note_to_vector_store, search_notes, delete_note_from_vector_store


NOTES_TOOLS = [
    {
        "name": "save_note",
        "description": "Save a note with a title, content, and optional tags. Use this to log decisions, meeting notes, or any information to remember.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title":   {"type": "string", "description": "Short title for the note"},
                "content": {"type": "string", "description": "Full note content"},
                "tags":    {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of tags for categorisation, e.g. ['meeting', 'decision']",
                },
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "search_notes",
        "description": "Search notes by meaning (semantic search). Works even if the query doesn't exactly match the note's words.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query":     {"type": "string",  "description": "What to search for"},
                "n_results": {"type": "integer", "description": "Max number of results to return (default 5)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_note",
        "description": "Retrieve the full content of a specific note by ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "note_id": {"type": "integer", "description": "The note ID"},
            },
            "required": ["note_id"],
        },
    },
    {
        "name": "list_notes",
        "description": "List all saved notes (title, tags, date — not full content).",
        "input_schema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "delete_note",
        "description": "Delete a note by ID from both SQLite and the search index.",
        "input_schema": {
            "type": "object",
            "properties": {
                "note_id": {"type": "integer", "description": "The note ID to delete"},
            },
            "required": ["note_id"],
        },
    },
]


async def execute_notes_tool(tool_name: str, tool_input: dict, db: AsyncSession) -> str:
    """Run the actual operation for a notes tool call."""

    if tool_name == "save_note":
        tags = tool_input.get("tags", [])

        # Step 1: Save to SQLite (reliable storage)
        note = Note(
            title=tool_input["title"],
            content=tool_input["content"],
            tags=",".join(tags) if tags else None,
        )
        db.add(note)
        await db.commit()
        await db.refresh(note)

        # Step 2: Index in ChromaDB (searchable)
        # This is synchronous but fast — ChromaDB runs locally
        add_note_to_vector_store(note.id, note.title, note.content, tags)

        return (
            f"Note saved. ID: {note.id}, Title: '{note.title}'"
            + (f", Tags: {', '.join(tags)}" if tags else "")
        )

    elif tool_name == "search_notes":
        query = tool_input["query"]
        n = tool_input.get("n_results", 5)

        # Step 1: Find semantically similar notes in ChromaDB
        hits = search_notes(query, n_results=n)

        if not hits:
            return "No notes found matching your search."

        # Step 2: Fetch full content from SQLite for each hit
        lines = [f"Found {len(hits)} relevant note(s) for '{query}':"]
        for hit in hits:
            result = await db.execute(select(Note).where(Note.id == hit["note_id"]))
            note = result.scalar_one_or_none()
            if note:
                preview = note.content[:150] + "..." if len(note.content) > 150 else note.content
                lines.append(
                    f"\n  [{note.id}] {note.title} (similarity: {1-hit['distance']:.0%})\n"
                    f"  Preview: {preview}"
                )
        return "\n".join(lines)

    elif tool_name == "get_note":
        note_id = tool_input["note_id"]
        result = await db.execute(select(Note).where(Note.id == note_id))
        note = result.scalar_one_or_none()

        if not note:
            return f"Error: Note with ID {note_id} not found."

        tags_str = note.tags or "none"
        return (
            f"Note [{note.id}]: {note.title}\n"
            f"Tags: {tags_str}\n"
            f"Created: {note.created_at}\n\n"
            f"{note.content}"
        )

    elif tool_name == "list_notes":
        result = await db.execute(select(Note).order_by(Note.created_at.desc()))
        notes = result.scalars().all()

        if not notes:
            return "No notes saved yet."

        lines = [f"{len(notes)} note(s):"]
        for n in notes:
            tags_str = f" [{n.tags}]" if n.tags else ""
            lines.append(f"  [{n.id}] {n.title}{tags_str} — {str(n.created_at)[:10]}")
        return "\n".join(lines)

    elif tool_name == "delete_note":
        note_id = tool_input["note_id"]
        result = await db.execute(select(Note).where(Note.id == note_id))
        note = result.scalar_one_or_none()

        if not note:
            return f"Error: Note with ID {note_id} not found."

        # Remove from both stores
        await db.delete(note)
        await db.commit()
        delete_note_from_vector_store(note_id)

        return f"Note {note_id} ('{note.title}') deleted from storage and search index."

    else:
        return f"Unknown notes tool: {tool_name}"
