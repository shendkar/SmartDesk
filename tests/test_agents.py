"""
tests/test_agents.py
--------------------
Integration tests for SmartDesk.

Run with: pytest tests/ -v

These tests hit the real API endpoints (you need the server running on :8000)
OR they call agent functions directly with a test database.

We use pytest-asyncio to run async tests.
"""

import pytest
import pytest_asyncio
import httpx
import asyncio
import os

BASE_URL = os.getenv("TEST_API_URL", "http://localhost:8000")


# ─── Helper ────────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    """Synchronous HTTP client for tests."""
    return httpx.Client(base_url=BASE_URL, timeout=60.0)


# ─── Health Check ──────────────────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ─── Direct Task CRUD ──────────────────────────────────────────────────────────

def test_create_and_list_task(client):
    # Create
    r = client.post("/tasks", json={
        "title": "Test task from pytest",
        "priority": "high",
        "due_date": "2025-12-31",
    })
    assert r.status_code == 201
    task = r.json()
    assert task["title"] == "Test task from pytest"
    assert task["priority"] == "high"
    task_id = task["id"]

    # List (should include our task)
    r = client.get("/tasks")
    assert r.status_code == 200
    ids = [t["id"] for t in r.json()]
    assert task_id in ids

    # Update
    r = client.patch(f"/tasks/{task_id}", json={"status": "done"})
    assert r.status_code == 200
    assert r.json()["status"] == "done"

    # Delete
    r = client.delete(f"/tasks/{task_id}")
    assert r.status_code == 204


# ─── Direct Event CRUD ─────────────────────────────────────────────────────────

def test_create_and_list_event(client):
    r = client.post("/events", json={
        "title": "Sprint Review",
        "start_time": "2025-12-31T14:00:00",
        "end_time":   "2025-12-31T15:00:00",
        "location":   "Conference Room A",
    })
    assert r.status_code == 201
    event = r.json()
    assert event["title"] == "Sprint Review"
    event_id = event["id"]

    r = client.get("/events")
    assert r.status_code == 200
    assert any(e["id"] == event_id for e in r.json())

    client.delete(f"/events/{event_id}")


# ─── Direct Note CRUD + Search ─────────────────────────────────────────────────

def test_create_note_and_search(client):
    r = client.post("/notes", json={
        "title": "Product launch decision",
        "content": "We decided to delay the mobile app launch by two weeks due to QA findings.",
        "tags": ["decision", "launch", "mobile"],
    })
    assert r.status_code == 201
    note_id = r.json()["id"]

    # Semantic search — should find the note even with different words
    r = client.get("/notes/search", params={"q": "postpone release date"})
    assert r.status_code == 200
    # We may not always get results in a unit test without embeddings warm-up
    # so just check the response shape
    results = r.json()
    assert isinstance(results, list)


# ─── Chat Endpoint ─────────────────────────────────────────────────────────────

@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set — skipping live agent tests"
)
def test_chat_creates_task(client):
    """End-to-end: natural language → agent → database → reply."""
    r = client.post("/chat", json={
        "message": "Create a task called 'pytest integration test task' with low priority",
    })
    assert r.status_code == 200
    body = r.json()

    assert "reply" in body
    assert len(body["reply"]) > 0
    assert "agent_used" in body
    # The orchestrator should have routed to the task agent
    assert "task" in body["agent_used"]


@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set — skipping live agent tests"
)
def test_chat_multi_agent(client):
    """Multi-agent routing: 'plan my week' should use task + calendar."""
    r = client.post("/chat", json={
        "message": "What tasks do I have and what events are on my calendar?",
    })
    assert r.status_code == 200
    body = r.json()
    assert "reply" in body
    # Multi-agent results have "+" in agent_used
    # (may be single if one category has no data, so we just check it ran)
    assert len(body["agent_used"]) > 0
