"""
db/models.py
------------
WHY THIS FILE EXISTS:
  Defines the shape of every table in our SQLite database.
  Each Python class here = one table in the database.
  Each class attribute = one column in that table.

LEARNING NOTE:
  You never write "CREATE TABLE ..." SQL by hand. SQLAlchemy reads these
  classes and handles the SQL for you.
"""

from sqlalchemy import String, Integer, DateTime, Text, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column
from db.database import Base
from datetime import datetime


class Task(Base):
    """
    Represents a to-do item. Maps to the 'tasks' table.

    Columns:
      id          — auto-incrementing primary key (SQLite gives this automatically)
      title       — short description, required
      description — longer notes, optional
      priority    — "low", "medium", or "high"
      status      — "todo", "in_progress", or "done"
      due_date    — when it needs to be done (optional)
      created_at  — automatically set to NOW when the row is inserted
      updated_at  — automatically updated on every save
    """
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(20), default="medium")   # low/medium/high
    status: Mapped[str] = mapped_column(String(20), default="todo")       # todo/in_progress/done
    due_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    def to_dict(self) -> dict:
        """Convert the ORM row to a plain dictionary (for JSON responses)."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "priority": self.priority,
            "status": self.status,
            "due_date": self.due_date,
            "created_at": str(self.created_at),
            "updated_at": str(self.updated_at),
        }


class Event(Base):
    """
    Represents a calendar event. Maps to the 'events' table.
    """
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_time: Mapped[str] = mapped_column(String(50), nullable=False)   # ISO datetime string
    end_time: Mapped[str] = mapped_column(String(50), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reminder_minutes: Mapped[int] = mapped_column(Integer, default=15)    # minutes before event
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "location": self.location,
            "reminder_minutes": self.reminder_minutes,
            "created_at": str(self.created_at),
        }


class Note(Base):
    """
    Represents a saved note. Maps to the 'notes' table.
    The actual text is also stored in ChromaDB for semantic search.
    The SQLite copy is the "source of truth"; ChromaDB is just the search index.
    """
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[str | None] = mapped_column(String(500), nullable=True)  # comma-separated
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "tags": self.tags.split(",") if self.tags else [],
            "created_at": str(self.created_at),
        }
