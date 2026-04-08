"""
api/main.py
-----------
WHY THIS FILE EXISTS:
  This is the entry point of the whole application. FastAPI reads this file
  and exposes all the HTTP endpoints that clients (curl, frontend, mobile app)
  can call.

FASTAPI BASICS:
  @app.post("/chat")   → handles POST requests to /chat
  @app.get("/tasks")   → handles GET requests to /tasks

  FastAPI automatically:
    - Parses the request body JSON into your Pydantic schema
    - Validates the data (returns 422 if invalid)
    - Generates interactive docs at /docs (Swagger UI)
    - Handles async operations efficiently

STARTUP SEQUENCE:
  When the server starts, @app.on_event("startup") runs init_db()
  which creates all database tables if they don't exist.
"""

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from contextlib import asynccontextmanager
import os

from db.database import get_db, init_db
from db.models import Task, Event, Note
from schemas.models import (
    ChatRequest, ChatResponse,
    TaskCreate, TaskUpdate, TaskResponse,
    EventCreate, EventResponse,
    NoteCreate, NoteResponse,
)
from agents.orchestrator import run_orchestrator
from mcp.task_tools import execute_task_tool
from mcp.calendar_tools import execute_calendar_tool
from mcp.notes_tools import execute_notes_tool
from db.vector_store import search_notes
from fastapi.responses import FileResponse
from pathlib import Path


# ─── App Lifecycle ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once at startup: initialise the database."""
    await init_db()
    print("✅ SmartDesk started — database ready")
    yield
    # Cleanup (if needed) goes here
    print("SmartDesk shutting down")

app = FastAPI(
    title="SmartDesk API",
    description="Multi-agent AI system for task, calendar, and knowledge management",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow all origins for development. In production, restrict to your frontend URL.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Health Check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
async def health():
    """Quick endpoint to confirm the server is running. Used by load balancers."""
    return {"status": "ok", "service": "SmartDesk"}


# ─── Main Chat Endpoint ────────────────────────────────────────────────────────

@app.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(request: ChatRequest, db: AsyncSession = Depends(get_db)):
    """
    The primary conversational endpoint.

    Send a natural language message and the multi-agent system will:
    1. Classify your intent (task / calendar / knowledge / multi)
    2. Route to the appropriate specialist agent(s)
    3. Execute the needed database operations via MCP tools
    4. Return a combined, coherent reply

    Supports multi-turn conversations via the `history` field.

    Example request:
        POST /chat
        {"message": "Add a high-priority task: write unit tests, due Friday"}

    Example response:
        {
            "reply": "Done! I've created the task 'Write unit tests' with high priority, due this Friday.",
            "actions_taken": ["create_task: Task created. ID: 1, Title: 'Write unit tests'..."],
            "agent_used": "task"
        }
    """
    if not os.getenv("GEMINI_API_KEY"):
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY environment variable not set"
        )

    try:
        result = await run_orchestrator(
            user_message=request.message,
            db=db,
            history=[m.model_dump() for m in (request.history or [])],
        )
        return ChatResponse(
            reply=result["reply"],
            actions_taken=result["actions_taken"],
            agent_used=result["agent_used"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent error: {str(e)}")


# ─── Task Endpoints ────────────────────────────────────────────────────────────

@app.get("/tasks", response_model=list[TaskResponse], tags=["Tasks"])
async def list_tasks(
    status:   str | None = Query(None, description="Filter: todo / in_progress / done"),
    priority: str | None = Query(None, description="Filter: low / medium / high"),
    db: AsyncSession = Depends(get_db),
):
    """List all tasks with optional filters."""
    stmt = select(Task)
    if status:
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    stmt = stmt.order_by(Task.created_at.desc())

    result = await db.execute(stmt)
    return [TaskResponse(**t.to_dict()) for t in result.scalars().all()]


@app.post("/tasks", response_model=TaskResponse, status_code=201, tags=["Tasks"])
async def create_task(payload: TaskCreate, db: AsyncSession = Depends(get_db)):
    """Create a task directly (without going through the chat agent)."""
    task = Task(**payload.model_dump())
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return TaskResponse(**task.to_dict())


@app.patch("/tasks/{task_id}", response_model=TaskResponse, tags=["Tasks"])
async def update_task(task_id: int, payload: TaskUpdate, db: AsyncSession = Depends(get_db)):
    """Update specific fields on a task."""
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(task, field, value)

    await db.commit()
    await db.refresh(task)
    return TaskResponse(**task.to_dict())


@app.delete("/tasks/{task_id}", status_code=204, tags=["Tasks"])
async def delete_task(task_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a task permanently."""
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    await db.delete(task)
    await db.commit()


# ─── Event Endpoints ───────────────────────────────────────────────────────────

@app.get("/events", response_model=list[EventResponse], tags=["Calendar"])
async def list_events(db: AsyncSession = Depends(get_db)):
    """List all calendar events ordered by start time."""
    result = await db.execute(select(Event).order_by(Event.start_time))
    return [EventResponse(**e.to_dict()) for e in result.scalars().all()]


@app.post("/events", response_model=EventResponse, status_code=201, tags=["Calendar"])
async def create_event(payload: EventCreate, db: AsyncSession = Depends(get_db)):
    """Create a calendar event directly."""
    event = Event(**payload.model_dump())
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return EventResponse(**event.to_dict())


@app.delete("/events/{event_id}", status_code=204, tags=["Calendar"])
async def delete_event(event_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a calendar event."""
    result = await db.execute(select(Event).where(Event.id == event_id))
    event = result.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
    await db.delete(event)
    await db.commit()


# ─── Notes Endpoints ───────────────────────────────────────────────────────────

@app.get("/notes/search", tags=["Knowledge"])
async def search_notes_endpoint(
    q: str = Query(..., description="Search query"),
    n: int = Query(5, ge=1, le=20, description="Number of results"),
    db: AsyncSession = Depends(get_db),
):
    """
    Semantic search across all notes.
    Returns notes that are MEANING-similar to your query, not just keyword matches.
    """
    hits = search_notes(q, n_results=n)
    if not hits:
        return []

    results = []
    for hit in hits:
        result = await db.execute(select(Note).where(Note.id == hit["note_id"]))
        note = result.scalar_one_or_none()
        if note:
            results.append({
                **note.to_dict(),
                "similarity": round(1 - hit["distance"], 3),
            })
    return results


@app.get("/notes", response_model=list[NoteResponse], tags=["Knowledge"])
async def list_notes(db: AsyncSession = Depends(get_db)):
    """List all notes."""
    result = await db.execute(select(Note).order_by(Note.created_at.desc()))
    return [NoteResponse(**n.to_dict()) for n in result.scalars().all()]


@app.post("/notes", response_model=NoteResponse, status_code=201, tags=["Knowledge"])
async def create_note(payload: NoteCreate, db: AsyncSession = Depends(get_db)):
    """Save a note directly."""
    from db.vector_store import add_note_to_vector_store
    note = Note(
        title=payload.title,
        content=payload.content,
        tags=",".join(payload.tags) if payload.tags else None,
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    add_note_to_vector_store(note.id, note.title, note.content, payload.tags or [])
    return NoteResponse(**note.to_dict())


# Serve single-page app index at root to avoid 404 for GET /
@app.get("/", include_in_schema=False)
async def serve_index():
    """Return the frontend `index.html` when requesting the root path."""
    repo_root = Path(__file__).resolve().parents[1]
    index_file = repo_root / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "SmartDesk API running. See /docs for API documentation."}
