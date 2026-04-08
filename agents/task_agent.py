"""
agents/task_agent.py
--------------------
Task Agent using Google Gemini API with function calling.
Follows the same agentic loop pattern but adapted for Gemini's tool API.
"""

import google.generativeai as genai
import os
import json
from sqlalchemy.ext.asyncio import AsyncSession
from mcp.task_tools import execute_task_tool

MODEL = "gemini-2.5-flash"

TASK_AGENT_SYSTEM_PROMPT = """
You are the Task Agent for SmartDesk, a personal productivity assistant.
Your ONLY job is to help users manage their tasks and to-do items.

You have access to tools to: create tasks, list tasks, update tasks, and delete tasks.

Guidelines:
- When creating tasks, always confirm what you created (title, priority, due date).
- When listing tasks, group by priority if there are many tasks.
- If a user says "mark as done" or "complete", use update_task with status="done".
- Always be concise and action-oriented in your replies.
- If you can't find a task the user mentioned, say so clearly.
- Never make up task IDs — always use list_tasks first if you're unsure of the ID.
""".strip()

# Gemini function declarations for task tools
TASK_FUNCTIONS = [
    genai.protos.FunctionDeclaration(
        name="create_task",
        description="Create a new task with title, priority, due date, and description.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "title":       genai.protos.Schema(type=genai.protos.Type.STRING, description="Short task title"),
                "description": genai.protos.Schema(type=genai.protos.Type.STRING, description="Longer notes (optional)"),
                "priority":    genai.protos.Schema(type=genai.protos.Type.STRING, description="Task priority: low, medium, or high"),
                "due_date":    genai.protos.Schema(type=genai.protos.Type.STRING, description="Due date string, e.g. '2024-12-31' (optional)"),
            },
            required=["title"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="list_tasks",
        description="List tasks. Can filter by status or priority.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "status":   genai.protos.Schema(type=genai.protos.Type.STRING, description="Filter by status: todo, in_progress, or done (optional)"),
                "priority": genai.protos.Schema(type=genai.protos.Type.STRING, description="Filter by priority: low, medium, or high (optional)"),
            },
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="update_task",
        description="Update an existing task's fields (status, priority, title, etc.).",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "task_id":     genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The task ID to update"),
                "title":       genai.protos.Schema(type=genai.protos.Type.STRING),
                "description": genai.protos.Schema(type=genai.protos.Type.STRING),
                "priority":    genai.protos.Schema(type=genai.protos.Type.STRING, description="low, medium, or high"),
                "status":      genai.protos.Schema(type=genai.protos.Type.STRING, description="todo, in_progress, or done"),
                "due_date":    genai.protos.Schema(type=genai.protos.Type.STRING),
            },
            required=["task_id"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="delete_task",
        description="Permanently delete a task by its ID.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "task_id": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The task ID to delete"),
            },
            required=["task_id"],
        ),
    ),
]


async def run_task_agent(user_message: str, db: AsyncSession) -> tuple[str, list[str]]:
    """
    Run the Task Agent to handle a task-related request.

    Returns:
        (reply_text, actions_taken)
    """
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=TASK_AGENT_SYSTEM_PROMPT,
        tools=[genai.protos.Tool(function_declarations=TASK_FUNCTIONS)],
    )

    chat = model.start_chat()
    actions_taken = []

    # Start with the user's message
    response = await chat.send_message_async(user_message)

    # Agentic loop — runs until Gemini gives a text-only reply
    while True:
        # Check if Gemini wants to call a function
        fn_calls = [
            part.function_call
            for candidate in response.candidates
            for part in candidate.content.parts
            if part.function_call.name
        ]

        if not fn_calls:
            # No function calls — extract text reply and return
            reply = "".join(
                part.text
                for candidate in response.candidates
                for part in candidate.content.parts
                if hasattr(part, "text")
            )
            return reply.strip(), actions_taken

        # Execute each function call
        tool_results = []
        for fn_call in fn_calls:
            tool_name = fn_call.name
            tool_input = dict(fn_call.args)

            # Convert integer-like values properly
            if "task_id" in tool_input:
                tool_input["task_id"] = int(tool_input["task_id"])

            result_text = await execute_task_tool(tool_name, tool_input, db)
            actions_taken.append(f"{tool_name}: {result_text[:80]}")

            tool_results.append(
                genai.protos.Part(
                    function_response=genai.protos.FunctionResponse(
                        name=tool_name,
                        response={"result": result_text},
                    )
                )
            )

        # Send tool results back to Gemini
        response = await chat.send_message_async(tool_results)
