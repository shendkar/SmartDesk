"""
schemas/models.py
-----------------
WHY THIS FILE EXISTS:
  FastAPI uses Pydantic models to validate request bodies and shape responses.
  When a user sends JSON to our API, Pydantic checks it matches the expected
  shape BEFORE any code runs. If a required field is missing, FastAPI returns
  a clear 422 error automatically — no manual validation code needed.

LEARNING NOTE:
  Think of Pydantic schemas as "contracts" for your API.
  The ORM models in db/models.py define what the DATABASE looks like.
  The Pydantic schemas here define what the API accepts and returns.
  They're separate on purpose — the DB might have fields you don't
  want to expose in the API (like internal flags or raw IDs).
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum


# --- Enums (allowed string values) ---

class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"

class TaskStatus(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"


# --- Task Schemas ---

class TaskCreate(BaseModel):
    """What the API expects when creating a new task."""
    title: str = Field(..., min_length=1, max_length=200, description="Task title")
    description: Optional[str] = Field(None, description="Longer notes")
    priority: Priority = Field(Priority.medium, description="low / medium / high")
    due_date: Optional[str] = Field(None, description="Due date, e.g. '2024-12-31'")

class TaskUpdate(BaseModel):
    """All fields optional — only send what you want to change."""
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[Priority] = None
    status: Optional[TaskStatus] = None
    due_date: Optional[str] = None

class TaskResponse(BaseModel):
    """What the API returns when you read a task."""
    id: int
    title: str
    description: Optional[str]
    priority: str
    status: str
    due_date: Optional[str]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True  # allows creating from SQLAlchemy ORM objects


# --- Event Schemas ---

class EventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    start_time: str = Field(..., description="ISO datetime, e.g. '2024-12-31T14:00:00'")
    end_time: str = Field(..., description="ISO datetime")
    location: Optional[str] = None
    reminder_minutes: int = Field(15, ge=0, le=10080)  # 0 to 1 week

class EventResponse(BaseModel):
    id: int
    title: str
    description: Optional[str]
    start_time: str
    end_time: str
    location: Optional[str]
    reminder_minutes: int
    created_at: str

    class Config:
        from_attributes = True


# --- Note Schemas ---

class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    tags: Optional[List[str]] = Field(default_factory=list)

class NoteResponse(BaseModel):
    id: int
    title: str
    content: str
    tags: List[str]
    created_at: str

    class Config:
        from_attributes = True


# --- Chat Schemas ---

class ChatMessage(BaseModel):
    """Single message in a conversation thread."""
    role: str          # "user" or "assistant"
    content: str

class ChatRequest(BaseModel):
    """
    The main chat endpoint payload.
    history lets callers maintain multi-turn conversations.
    """
    message: str = Field(..., min_length=1, description="The user's message")
    history: Optional[List[ChatMessage]] = Field(
        default_factory=list,
        description="Previous messages for multi-turn context"
    )

class ChatResponse(BaseModel):
    """What the /chat endpoint returns."""
    reply: str                        # the assistant's response text
    actions_taken: List[str]          # e.g. ["Created task: Write tests", "Scheduled event"]
    agent_used: str                   # which agent(s) handled this request
