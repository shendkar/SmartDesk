"""
agents/orchestrator.py
----------------------
Orchestrator using Google Gemini API instead of Anthropic.
Routes user requests to the appropriate specialist agent(s).
"""

import google.generativeai as genai
import os
import json
from sqlalchemy.ext.asyncio import AsyncSession
from agents.task_agent import run_task_agent
from agents.calendar_agent import run_calendar_agent
from agents.knowledge_agent import run_knowledge_agent

MODEL = "gemini-2.5-flash"

ORCHESTRATOR_SYSTEM_PROMPT = """
You are the Orchestrator for SmartDesk, a personal productivity AI assistant.
Your job is to understand the user's request and decide which specialist agent(s) should handle it.

You must respond with ONLY a JSON object in this exact format:
{
  "intent": "TASK" | "CALENDAR" | "KNOWLEDGE" | "MULTI",
  "agents": ["task", "calendar", "knowledge"],
  "reasoning": "brief explanation of your routing decision",
  "refined_message": "the message to send to the sub-agent(s)"
}

Routing rules:
- TASK: anything about to-do items, tasks, priorities, deadlines, work items
- CALENDAR: anything about scheduling, events, meetings, reminders, time blocks
- KNOWLEDGE: anything about saving, finding, or recalling information/notes
- MULTI: requests that clearly need 2+ agents

In "refined_message", rewrite the user's message to be clear and specific for the sub-agent.
""".strip()


async def route_request(user_message: str) -> dict:
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=ORCHESTRATOR_SYSTEM_PROMPT,
    )

    response = await model.generate_content_async(user_message)
    raw = response.text.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "intent": "TASK",
            "agents": ["task"],
            "reasoning": "Fallback routing",
            "refined_message": user_message,
        }


async def run_orchestrator(
    user_message: str,
    db: AsyncSession,
    history: list[dict] | None = None,
) -> dict:
    routing = await route_request(user_message)
    intent  = routing.get("intent", "TASK")
    agents  = routing.get("agents", ["task"])
    msg     = routing.get("refined_message", user_message)

    all_actions: list[str] = []
    all_replies: list[str] = []

    if "task" in agents:
        reply, actions = await run_task_agent(msg, db)
        all_replies.append(reply)
        all_actions.extend(actions)

    if "calendar" in agents:
        reply, actions = await run_calendar_agent(msg, db)
        all_replies.append(reply)
        all_actions.extend(actions)

    if "knowledge" in agents:
        reply, actions = await run_knowledge_agent(msg, db)
        all_replies.append(reply)
        all_actions.extend(actions)

    if len(all_replies) > 1:
        final_reply = await synthesize_responses(user_message, all_replies)
    elif all_replies:
        final_reply = all_replies[0]
    else:
        final_reply = "I wasn't sure how to handle that. Could you rephrase your request?"

    return {
        "reply":         final_reply,
        "actions_taken": all_actions,
        "agent_used":    " + ".join(agents),
        "routing":       routing,
    }


async def synthesize_responses(original_message: str, replies: list[str]) -> str:
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    model = genai.GenerativeModel(
        model_name=MODEL,
        system_instruction=(
            "You are synthesizing responses from multiple AI agents into one coherent reply. "
            "Combine the information naturally. Avoid repeating yourself. "
            "Be concise and action-oriented. Don't mention 'agents' to the user."
        ),
    )

    combined = "\n\n---\n\n".join(
        f"Agent {i+1} output:\n{r}" for i, r in enumerate(replies)
    )

    response = await model.generate_content_async(
        f"Original user request: {original_message}\n\n"
        f"Multiple agent outputs to combine:\n\n{combined}"
    )

    return response.text.strip()
