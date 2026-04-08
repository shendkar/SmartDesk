"""
mcp/calendar_tools.py
---------------------
MCP tool definitions and executor for the Calendar Agent.
Handles events: creating, listing, updating, and finding free time slots.
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from db.models import Event
from datetime import datetime


CALENDAR_TOOLS = [
    {
        "name": "create_event",
        "description": "Create a calendar event with a title, start/end time, and optional location.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title":            {"type": "string", "description": "Event name"},
                "description":      {"type": "string", "description": "Event details (optional)"},
                "start_time":       {"type": "string", "description": "ISO datetime, e.g. '2024-12-31T14:00:00'"},
                "end_time":         {"type": "string", "description": "ISO datetime"},
                "location":         {"type": "string", "description": "Location string (optional)"},
                "reminder_minutes": {"type": "integer","description": "Minutes before event to remind (default 15)"},
            },
            "required": ["title", "start_time", "end_time"],
        },
    },
    {
        "name": "list_events",
        "description": "List upcoming calendar events, optionally filtered by a date range.",
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date": {"type": "string", "description": "Start date filter, e.g. '2024-12-01' (optional)"},
                "to_date":   {"type": "string", "description": "End date filter (optional)"},
            },
        },
    },
    {
        "name": "update_event",
        "description": "Update an existing calendar event.",
        "input_schema": {
            "type": "object",
            "properties": {
                "event_id":         {"type": "integer", "description": "The event ID to update"},
                "title":            {"type": "string"},
                "description":      {"type": "string"},
                "start_time":       {"type": "string"},
                "end_time":         {"type": "string"},
                "location":         {"type": "string"},
                "reminder_minutes": {"type": "integer"},
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "delete_event",
        "description": "Delete a calendar event by its ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "integer", "description": "The event ID to delete"},
            },
            "required": ["event_id"],
        },
    },
]


async def execute_calendar_tool(tool_name: str, tool_input: dict, db: AsyncSession) -> str:
    """Run the actual database operation for a calendar tool call."""

    if tool_name == "create_event":
        event = Event(
            title=tool_input["title"],
            description=tool_input.get("description"),
            start_time=tool_input["start_time"],
            end_time=tool_input["end_time"],
            location=tool_input.get("location"),
            reminder_minutes=tool_input.get("reminder_minutes", 15),
        )
        db.add(event)
        await db.commit()
        await db.refresh(event)
        return (
            f"Event created. ID: {event.id}, Title: '{event.title}', "
            f"Start: {event.start_time}, End: {event.end_time}"
        )

    elif tool_name == "list_events":
        stmt = select(Event).order_by(Event.start_time)

        result = await db.execute(stmt)
        events = result.scalars().all()

        # Apply optional date filters in Python (simpler than SQL datetime string comparisons)
        from_date = tool_input.get("from_date")
        to_date   = tool_input.get("to_date")

        if from_date:
            events = [e for e in events if e.start_time >= from_date]
        if to_date:
            events = [e for e in events if e.start_time <= to_date]

        if not events:
            return "No events found."

        lines = [f"Found {len(events)} event(s):"]
        for e in events:
            loc = f" @ {e.location}" if e.location else ""
            lines.append(f"  [{e.id}] {e.title}{loc} | {e.start_time} → {e.end_time}")
        return "\n".join(lines)

    elif tool_name == "update_event":
        event_id = tool_input["event_id"]
        result = await db.execute(select(Event).where(Event.id == event_id))
        event = result.scalar_one_or_none()

        if not event:
            return f"Error: Event with ID {event_id} not found."

        for field in ["title", "description", "start_time", "end_time", "location", "reminder_minutes"]:
            if field in tool_input:
                setattr(event, field, tool_input[field])

        await db.commit()
        return f"Event {event_id} updated successfully."

    elif tool_name == "delete_event":
        event_id = tool_input["event_id"]
        result = await db.execute(select(Event).where(Event.id == event_id))
        event = result.scalar_one_or_none()

        if not event:
            return f"Error: Event with ID {event_id} not found."

        await db.delete(event)
        await db.commit()
        return f"Event {event_id} ('{event.title}') deleted."

    else:
        return f"Unknown calendar tool: {tool_name}"
