"""
agents/calendar_agent.py
------------------------
Calendar Agent using Google Gemini API with function calling.
"""

import google.generativeai as genai
import os
from sqlalchemy.ext.asyncio import AsyncSession
from mcp.calendar_tools import execute_calendar_tool

MODEL = "gemini-2.5-flash"

CALENDAR_AGENT_SYSTEM_PROMPT = """
You are the Calendar Agent for SmartDesk, a personal productivity assistant.
Your ONLY job is to help users manage their schedule and calendar events.

You have tools to: create events, list events, update events, and delete events.

Guidelines:
- When creating events, always confirm the title, date, time, and duration.
- When listing events, show them in chronological order and highlight upcoming ones.
- If the user gives vague times like "tomorrow at 3pm", use that string directly in the start_time field.
- For recurring events, create the first occurrence and note in the description that it recurs.
- Always mention the reminder setting when creating events.
- Be concise: confirm what you did, don't repeat all event details back.
""".strip()

CALENDAR_FUNCTIONS = [
    genai.protos.FunctionDeclaration(
        name="create_event",
        description="Create a calendar event with a title, start/end time, and optional location.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "title":            genai.protos.Schema(type=genai.protos.Type.STRING, description="Event name"),
                "description":      genai.protos.Schema(type=genai.protos.Type.STRING, description="Event details (optional)"),
                "start_time":       genai.protos.Schema(type=genai.protos.Type.STRING, description="ISO datetime, e.g. '2024-12-31T14:00:00'"),
                "end_time":         genai.protos.Schema(type=genai.protos.Type.STRING, description="ISO datetime"),
                "location":         genai.protos.Schema(type=genai.protos.Type.STRING, description="Location string (optional)"),
                "reminder_minutes": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="Minutes before event to remind (default 15)"),
            },
            required=["title", "start_time", "end_time"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="list_events",
        description="List upcoming calendar events, optionally filtered by a date range.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "from_date": genai.protos.Schema(type=genai.protos.Type.STRING, description="Start date filter, e.g. '2024-12-01' (optional)"),
                "to_date":   genai.protos.Schema(type=genai.protos.Type.STRING, description="End date filter (optional)"),
            },
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="update_event",
        description="Update an existing calendar event.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "event_id":         genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The event ID to update"),
                "title":            genai.protos.Schema(type=genai.protos.Type.STRING),
                "description":      genai.protos.Schema(type=genai.protos.Type.STRING),
                "start_time":       genai.protos.Schema(type=genai.protos.Type.STRING),
                "end_time":         genai.protos.Schema(type=genai.protos.Type.STRING),
                "location":         genai.protos.Schema(type=genai.protos.Type.STRING),
                "reminder_minutes": genai.protos.Schema(type=genai.protos.Type.INTEGER),
            },
            required=["event_id"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="delete_event",
        description="Delete a calendar event by its ID.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "event_id": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The event ID to delete"),
            },
            required=["event_id"],
        ),
    ),
]


async def run_calendar_agent(user_message: str, db: AsyncSession) -> tuple[str, list[str]]:
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=CALENDAR_AGENT_SYSTEM_PROMPT,
        tools=[genai.protos.Tool(function_declarations=CALENDAR_FUNCTIONS)],
    )

    chat = model.start_chat()
    actions_taken = []

    response = await chat.send_message_async(user_message)

    while True:
        fn_calls = [
            part.function_call
            for candidate in response.candidates
            for part in candidate.content.parts
            if part.function_call.name
        ]

        if not fn_calls:
            reply = "".join(
                part.text
                for candidate in response.candidates
                for part in candidate.content.parts
                if hasattr(part, "text")
            )
            return reply.strip(), actions_taken

        tool_results = []
        for fn_call in fn_calls:
            tool_name = fn_call.name
            tool_input = dict(fn_call.args)

            if "event_id" in tool_input:
                tool_input["event_id"] = int(tool_input["event_id"])
            if "reminder_minutes" in tool_input:
                tool_input["reminder_minutes"] = int(tool_input["reminder_minutes"])

            result_text = await execute_calendar_tool(tool_name, tool_input, db)
            actions_taken.append(f"{tool_name}: {result_text[:80]}")

            tool_results.append(
                genai.protos.Part(
                    function_response=genai.protos.FunctionResponse(
                        name=tool_name,
                        response={"result": result_text},
                    )
                )
            )

        response = await chat.send_message_async(tool_results)
