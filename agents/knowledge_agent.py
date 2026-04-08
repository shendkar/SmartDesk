"""
agents/knowledge_agent.py
-------------------------
Knowledge Agent using Google Gemini API with function calling.
Uses dual storage: SQLite for reliability, ChromaDB for semantic search.
"""

import google.generativeai as genai
import os
from sqlalchemy.ext.asyncio import AsyncSession
from mcp.notes_tools import execute_notes_tool

MODEL = "gemini-2.5-flash"

KNOWLEDGE_AGENT_SYSTEM_PROMPT = """
You are the Knowledge Agent for SmartDesk, a personal productivity assistant.
Your ONLY job is to help users save, find, and retrieve information and notes.

You have tools to: save notes, search notes (by meaning), get specific notes,
list all notes, and delete notes.

Guidelines:
- When saving notes, suggest relevant tags based on the content.
- When searching, always try a semantic search first — it understands meaning, not just keywords.
- If the user says "log", "record", "save", "remember" → save a note.
- If the user says "find", "search", "what did I write about", "recall" → search.
- When showing search results, include a brief preview of the content.
- Keep your replies focused on the information — don't add unnecessary filler.
- If no notes are found, suggest the user save a note on that topic.
""".strip()

NOTES_FUNCTIONS = [
    genai.protos.FunctionDeclaration(
        name="save_note",
        description="Save a note with a title, content, and optional tags.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "title":   genai.protos.Schema(type=genai.protos.Type.STRING, description="Short title for the note"),
                "content": genai.protos.Schema(type=genai.protos.Type.STRING, description="Full note content"),
                "tags":    genai.protos.Schema(
                    type=genai.protos.Type.ARRAY,
                    items=genai.protos.Schema(type=genai.protos.Type.STRING),
                    description="List of tags for categorisation",
                ),
            },
            required=["title", "content"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="search_notes",
        description="Search notes by meaning (semantic search).",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "query":     genai.protos.Schema(type=genai.protos.Type.STRING, description="What to search for"),
                "n_results": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="Max number of results (default 5)"),
            },
            required=["query"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="get_note",
        description="Retrieve the full content of a specific note by ID.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "note_id": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The note ID"),
            },
            required=["note_id"],
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="list_notes",
        description="List all saved notes (title, tags, date — not full content).",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={},
        ),
    ),
    genai.protos.FunctionDeclaration(
        name="delete_note",
        description="Delete a note by ID from both SQLite and the search index.",
        parameters=genai.protos.Schema(
            type=genai.protos.Type.OBJECT,
            properties={
                "note_id": genai.protos.Schema(type=genai.protos.Type.INTEGER, description="The note ID to delete"),
            },
            required=["note_id"],
        ),
    ),
]


async def run_knowledge_agent(user_message: str, db: AsyncSession) -> tuple[str, list[str]]:
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=KNOWLEDGE_AGENT_SYSTEM_PROMPT,
        tools=[genai.protos.Tool(function_declarations=NOTES_FUNCTIONS)],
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

            if "note_id" in tool_input:
                tool_input["note_id"] = int(tool_input["note_id"])
            if "n_results" in tool_input:
                tool_input["n_results"] = int(tool_input["n_results"])

            result_text = await execute_notes_tool(tool_name, tool_input, db)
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
