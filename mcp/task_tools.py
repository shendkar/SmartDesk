"""
mcp/task_tools.py
-----------------
WHY THIS FILE EXISTS:
  MCP (Model Context Protocol) tools are functions that AI agents can call.
  Think of them like a menu of capabilities. When Claude is acting as the
  Task Agent, it can only call the tools listed in TASK_TOOLS.

  This file has TWO parts:
    1. TASK_TOOLS — the JSON schema that tells Claude what each tool does
       and what arguments it accepts (like a function signature in human language)
    2. execute_task_tool() — the actual Python code that runs when Claude
       decides to call a tool

HOW MCP WORKS:
  Claude reads the tool schema → decides which tool to call → returns a
  "tool_use" block → we run execute_task_tool() → pass the result back →
  Claude uses the result to compose its final reply.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from db.models import Task


# ─── Tool Definitions (the "menu" Claude reads) ───────────────────────────────

TASK_TOOLS = [
    {
        "name": "create_task",
        "description": "Create a new task with title, priority, due date, and description.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title":       {"type": "string",  "description": "Short task title"},
                "description": {"type": "string",  "description": "Longer notes (optional)"},
                "priority":    {"type": "string",  "enum": ["low", "medium", "high"], "description": "Task priority"},
                "due_date":    {"type": "string",  "description": "Due date string, e.g. '2024-12-31' (optional)"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_tasks",
        "description": "List tasks. Can filter by status or priority.",
        "input_schema": {
            "type": "object",
            "properties": {
                "status":   {"type": "string", "enum": ["todo", "in_progress", "done"], "description": "Filter by status (optional)"},
                "priority": {"type": "string", "enum": ["low", "medium", "high"],       "description": "Filter by priority (optional)"},
            },
        },
    },
    {
        "name": "update_task",
        "description": "Update an existing task's fields (status, priority, title, etc.).",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id":     {"type": "integer", "description": "The task ID to update"},
                "title":       {"type": "string"},
                "description": {"type": "string"},
                "priority":    {"type": "string", "enum": ["low", "medium", "high"]},
                "status":      {"type": "string", "enum": ["todo", "in_progress", "done"]},
                "due_date":    {"type": "string"},
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "delete_task",
        "description": "Permanently delete a task by its ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "integer", "description": "The task ID to delete"},
            },
            "required": ["task_id"],
        },
    },
]


# ─── Tool Executor ─────────────────────────────────────────────────────────────

async def execute_task_tool(tool_name: str, tool_input: dict, db: AsyncSession) -> str:
    """
    Run the actual database operation for a given tool call.
    Returns a string that gets sent back to Claude as the tool result.

    This is the bridge between "Claude wants to create a task" and
    "a row appears in the tasks table".
    """

    if tool_name == "create_task":
        task = Task(
            title=tool_input["title"],
            description=tool_input.get("description"),
            priority=tool_input.get("priority", "medium"),
            due_date=tool_input.get("due_date"),
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return f"Task created successfully. ID: {task.id}, Title: '{task.title}', Priority: {task.priority}"

    elif tool_name == "list_tasks":
        # Build query with optional filters
        stmt = select(Task)
        if status := tool_input.get("status"):
            stmt = stmt.where(Task.status == status)
        if priority := tool_input.get("priority"):
            stmt = stmt.where(Task.priority == priority)
        stmt = stmt.order_by(Task.created_at.desc())

        result = await db.execute(stmt)
        tasks = result.scalars().all()

        if not tasks:
            return "No tasks found matching the criteria."

        lines = [f"Found {len(tasks)} task(s):"]
        for t in tasks:
            lines.append(
                f"  [{t.id}] {t.title} | {t.priority} priority | {t.status}"
                + (f" | due {t.due_date}" if t.due_date else "")
            )
        return "\n".join(lines)

    elif tool_name == "update_task":
        task_id = tool_input["task_id"]
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()

        if not task:
            return f"Error: Task with ID {task_id} not found."

        # Update only the fields that were provided
        for field in ["title", "description", "priority", "status", "due_date"]:
            if field in tool_input:
                setattr(task, field, tool_input[field])

        await db.commit()
        return f"Task {task_id} updated successfully."

    elif tool_name == "delete_task":
        task_id = tool_input["task_id"]
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one_or_none()

        if not task:
            return f"Error: Task with ID {task_id} not found."

        await db.delete(task)
        await db.commit()
        return f"Task {task_id} ('{task.title}') deleted successfully."

    else:
        return f"Unknown tool: {tool_name}"
