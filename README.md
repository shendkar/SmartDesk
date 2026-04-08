# SmartDesk — AI Project Manager

A multi-agent AI system that manages tasks, schedules, and notes.
Built with FastAPI + Claude AI + SQLite + ChromaDB.

## Architecture

```
User → FastAPI → Orchestrator Agent → [Task Agent | Calendar Agent | Knowledge Agent]
                                              ↓               ↓              ↓
                                        MCP Tools       MCP Tools      MCP Tools
                                              ↓               ↓              ↓
                                          SQLite          SQLite         ChromaDB
```

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set your API key
export GEMINI_API_KEY=your-gemini-api-key-here

# 3. Run the server
uvicorn api.main:app --reload --port 8000

# 4. Test it
URL=${URL:-http://localhost:8000}

curl -X POST $URL/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Add a task: write tests, due Friday, high priority"}'
```

Frontend note: the shipped `index.html` uses relative API paths by default (so it calls the same origin that served the page). If your frontend is hosted separately from the backend, set `const API = 'https://your-deployed-backend...'` in `index.html` at build time or configure your CI to inject the correct URL into the build.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | /chat | Main conversational endpoint |
| GET | /tasks | List all tasks |
| POST | /tasks | Create a task directly |
| GET | /events | List all calendar events |
| POST | /events | Create an event directly |
| GET | /notes/search?q= | Search notes semantically |
| GET | /health | Health check |

## Project Structure

```
smartdesk/
├── api/
│   └── main.py           # FastAPI app and routes
├── agents/
│   ├── orchestrator.py   # Primary coordinator agent
│   ├── task_agent.py     # Handles tasks
│   ├── calendar_agent.py # Handles events/reminders
│   └── knowledge_agent.py# Handles notes and search
├── mcp/
│   ├── task_tools.py     # Task MCP tool definitions
│   ├── calendar_tools.py # Calendar MCP tool definitions
│   └── notes_tools.py    # Notes MCP tool definitions
├── db/
│   ├── database.py       # SQLAlchemy setup
│   ├── models.py         # ORM models
│   └── vector_store.py   # ChromaDB setup
├── schemas/
│   └── models.py         # Pydantic request/response schemas
├── tests/
│   └── test_agents.py    # Integration tests
├── requirements.txt
├── Dockerfile
└── cloudbuild.yaml       # GCP Cloud Run deployment
```
## 🌐 Live Deployment  
🚀 SmartDesk is live here: https://smartdesk-api-98695604750.us-central1.run.app/
