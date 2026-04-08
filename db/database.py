"""
db/database.py
--------------
WHY THIS FILE EXISTS:
  Every agent that reads/writes tasks or events needs a database connection.
  Instead of each file opening its own connection, we create ONE shared engine
  here and import it everywhere. This avoids connection leaks and race conditions.

HOW IT WORKS:
  SQLAlchemy is an ORM (Object Relational Mapper). Instead of writing raw SQL
  like "SELECT * FROM tasks", you write Python: session.query(Task).all()
  SQLAlchemy translates that into the right SQL for you.

  AsyncSession = the database session works with Python's async/await so the
  API server never "blocks" while waiting for a DB query to finish.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
import os

# Where the SQLite file lives. You can override via environment variable.
# aiosqlite:// tells SQLAlchemy to use the async SQLite driver.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./smartdesk.db")

# The engine is the low-level connection pool to the DB.
# echo=True prints every SQL statement to the console — useful while learning,
# set to False in production.
engine = create_async_engine(DATABASE_URL, echo=False)

# A "session factory" — calling SessionLocal() gives you a fresh DB session.
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# All ORM models inherit from this Base class.
# When we call Base.metadata.create_all(engine), SQLAlchemy reads all models
# that inherit from Base and creates their tables in the DB automatically.
class Base(DeclarativeBase):
    pass


async def get_db():
    """
    FastAPI dependency: provides a DB session to each request, then closes it.
    Usage in a route:  async def my_route(db: AsyncSession = Depends(get_db))
    """
    async with SessionLocal() as session:
        yield session


async def init_db():
    """
    Called once at startup: creates all tables if they don't exist yet.
    Safe to call multiple times — it won't drop existing data.
    """
    async with engine.begin() as conn:
        # Import here to ensure models are registered with Base before creating tables
        from db.models import Task, Event, Note  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)
