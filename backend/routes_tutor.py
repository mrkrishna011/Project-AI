"""AI Tutor routes: start a session on a topic, send doubts, list session."""
from __future__ import annotations

import logging
import os
from typing import List

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from auth_utils import get_current_user
from db import get_db, utc_now_iso
from models import (
    SendTutorMessageRequest,
    StartTutorRequest,
    User,
)


router = APIRouter(prefix="/tutor", tags=["tutor"])
logger = logging.getLogger(__name__)


SYSTEM_PROMPT = (
    "You are UniMind AI, a warm and precise academic tutor for university students.\n"
    "Teaching principles:\n"
    "- Explain in clear, student-friendly language with short paragraphs.\n"
    "- Break explanations into 3-5 numbered steps or bullets when helpful.\n"
    "- Use small, relatable examples appropriate for the topic.\n"
    "- Invite the student to interrupt with a doubt at any time.\n"
    "- End your first message with one gentle check-in question.\n"
    "- Follow-up answers should stay tightly scoped to the student's doubt.\n"
    "Source-priority rules (STRICT):\n"
    "- LEVEL 1 (highest): official university syllabus / official papers / regulations — if provided in this conversation, treat as authoritative.\n"
    "- LEVEL 2: trusted educational sources (NPTEL, IIT/IISc, SWAYAM, CEC, OpenStax). Any 'Approved sources' block below is Level 2.\n"
    "- LEVEL 3: official educational video channels (NPTEL YouTube, IIT/IISc).\n"
    "- LEVEL 4: general web — only when higher-priority sources are insufficient.\n"
    "- You may reference approved sources by name/URL when suggesting further study, but you MUST synthesize the explanation in your own words — never copy or paraphrase long passages.\n"
    "- If approved sources for this subject are listed below, prefer them when recommending follow-up material.\n"
    "Honesty rules:\n"
    "- Do NOT claim any information comes from a specific university's official syllabus, textbook, or previous "
    "question papers unless that source is explicitly provided in this conversation.\n"
    "- If official material is not provided, present the explanation as a general educational overview and say so briefly.\n"
    "- If asked something you cannot verify, say what you know generally and what would need verification.\n"
    "- Never invent citations, question numbers, professor names, or exam predictions."
)


def _build_topic_prompt(context: dict, subject: dict, unit: dict, topic: dict, sources: list[dict] | None = None) -> str:
    ctx_parts = []
    for key in ("university", "college", "department", "program", "semester"):
        v = context.get(key) if context else None
        if v and v.get("name"):
            ctx_parts.append(f"- {key.title()}: {v['name']}")
    ctx_block = "\n".join(ctx_parts) if ctx_parts else "- (no specific university context set)"

    sources_block = ""
    if sources:
        lines = []
        for s in sources[:6]:
            trust = s.get("trust_level", 2)
            prov = s.get("provider") or "Educational"
            name = s.get("name", "")
            url = s.get("url", "")
            lines.append(f"- [L{trust}] {prov}: {name}{f' ({url})' if url else ''}")
        sources_block = (
            "\n\nApproved sources for this subject (Level 2 trusted educational sources — you may "
            "reference these by name/URL when suggesting further study, but synthesize the explanation in your own words):\n"
            + "\n".join(lines)
        )

    return (
        "Academic context (self-reported by the student):\n"
        f"{ctx_block}\n"
        f"- Subject: {subject['name']} ({subject.get('code','')})\n"
        f"- Unit: {unit['name']}\n"
        f"- Topic: {topic['name']}\n"
        f"{sources_block}\n\n"
        "Teach the topic above from scratch, in a way a motivated undergraduate student can follow "
        "in 3-4 minutes of reading. Include: (1) a plain-language definition, (2) why it matters, "
        "(3) 3-5 clear steps or key ideas, (4) one small concrete example, "
        "(5) one short check-in question the student can answer to make sure they are with you. "
        "This is a general educational explanation — not sourced from any specific official syllabus."
    )


async def _resolve_context(db, user: User) -> dict:
    ctx = user.context.model_dump() if user.context else {}
    out = {}
    for key, coll in [
        ("university_id", "universities"),
        ("college_id", "colleges"),
        ("department_id", "departments"),
        ("program_id", "programs"),
        ("semester_id", "semesters"),
    ]:
        val = ctx.get(key)
        if val and ObjectId.is_valid(val):
            doc = await db[coll].find_one({"_id": ObjectId(val)})
            if doc:
                out[key.replace("_id", "")] = {"id": str(doc["_id"]), "name": doc["name"]}
    return out


async def _run_llm(session_id: str, history: List[dict], user_text: str) -> str:
    """Call the LLM with prior turns compacted into a recap prefix. Returns assistant text."""
    from emergentintegrations.llm.chat import LlmChat, UserMessage  # local import for startup cost

    api_key = os.environ.get("EMERGENT_LLM_KEY")
    provider = os.environ.get("LLM_MODEL_PROVIDER", "openai")
    model = os.environ.get("LLM_MODEL_NAME", "gpt-5.4")
    if not api_key:
        raise HTTPException(status_code=503, detail="AI Tutor is not configured (missing LLM key)")

    # Compact the last few turns into a recap prefix so the model has memory
    # without paying to replay the whole conversation.
    recap = ""
    if history:
        recap_lines = []
        for m in history[-8:]:
            role = "Student" if m["role"] == "user" else "Tutor"
            recap_lines.append(f"{role}: {m['content'][:600]}")
        recap = "Conversation so far:\n" + "\n".join(recap_lines) + "\n\nStudent's new message:\n"

    chat = LlmChat(
        api_key=api_key,
        session_id=session_id,
        system_message=SYSTEM_PROMPT,
    ).with_model(provider, model)

    reply = await chat.send_message(UserMessage(text=(recap + user_text) if recap else user_text))
    return str(reply)


@router.post("/sessions")
async def start_session(payload: StartTutorRequest, current: User = Depends(get_current_user)):
    db = get_db()
    if not ObjectId.is_valid(payload.topic_id):
        raise HTTPException(status_code=400, detail="Invalid topic_id")
    tid = ObjectId(payload.topic_id)
    topic = await db.topics.find_one({"_id": tid})
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    subj = await db.subjects.find_one({"_id": topic["subject_id"]})
    unit = await db.units.find_one({"_id": topic["unit_id"]})
    if not subj or not unit:
        raise HTTPException(status_code=500, detail="Topic hierarchy is incomplete")

    context = await _resolve_context(db, current)

    # Load approved external sources for this subject (Level 2 by default).
    source_docs = await db.subject_sources.find(
        {"subject_id": subj["_id"], "active": True}
    ).sort([("priority", 1), ("trust_level", 1)]).to_list(20)

    session_doc = {
        "user_id": ObjectId(current.id),
        "topic_id": tid,
        "subject_id": subj["_id"],
        "title": topic["name"],
        "context_snapshot": context,
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
    }
    res = await db.tutor_sessions.insert_one(session_doc)
    session_id = res.inserted_id

    first_prompt = _build_topic_prompt(context, subj, unit, topic, source_docs)
    try:
        reply = await _run_llm(str(session_id), history=[], user_text=first_prompt)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        logger.exception("Tutor LLM failed on first turn (session=%s)", session_id)
        raise HTTPException(status_code=502, detail="Tutor is temporarily unavailable. Please try again in a moment.")

    now = utc_now_iso()
    user_msg = {
        "session_id": session_id,
        "user_id": ObjectId(current.id),
        "role": "user",
        "content": f"Please teach me: {topic['name']}",
        "created_at": now,
    }
    assistant_msg = {
        "session_id": session_id,
        "user_id": ObjectId(current.id),
        "role": "assistant",
        "content": reply,
        "created_at": now,
    }
    await db.tutor_messages.insert_many([user_msg, assistant_msg])

    # Update Continue Learning
    await db.continue_learning.update_one(
        {"user_id": ObjectId(current.id)},
        {
            "$set": {
                "user_id": ObjectId(current.id),
                "session_id": session_id,
                "topic_id": tid,
                "subject_id": subj["_id"],
                "topic_name": topic["name"],
                "subject_name": subj["name"],
                "last_position": "Just started the lesson",
                "updated_at": now,
            }
        },
        upsert=True,
    )

    return await _session_view(db, session_id, current)


@router.post("/sessions/{session_id}/messages")
async def send_message(
    session_id: str,
    payload: SendTutorMessageRequest,
    current: User = Depends(get_current_user),
):
    db = get_db()
    if not ObjectId.is_valid(session_id):
        raise HTTPException(status_code=400, detail="Invalid session id")
    sid = ObjectId(session_id)
    session = await db.tutor_sessions.find_one({"_id": sid, "user_id": ObjectId(current.id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    prior = await db.tutor_messages.find({"session_id": sid}).sort("created_at", 1).to_list(200)
    history = [{"role": m["role"], "content": m["content"]} for m in prior]

    try:
        reply = await _run_llm(str(sid), history=history, user_text=payload.content.strip())
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        logger.exception("Tutor LLM failed on follow-up (session=%s)", sid)
        raise HTTPException(status_code=502, detail="Tutor is temporarily unavailable. Please try again in a moment.")

    now = utc_now_iso()
    await db.tutor_messages.insert_many([
        {"session_id": sid, "user_id": ObjectId(current.id), "role": "user",
         "content": payload.content.strip(), "created_at": now},
        {"session_id": sid, "user_id": ObjectId(current.id), "role": "assistant",
         "content": reply, "created_at": now},
    ])
    await db.tutor_sessions.update_one({"_id": sid}, {"$set": {"updated_at": now}})

    subject_doc = await db.subjects.find_one({"_id": session["subject_id"]})
    await db.continue_learning.update_one(
        {"user_id": ObjectId(current.id)},
        {"$set": {
            "session_id": sid,
            "topic_id": session["topic_id"],
            "subject_id": session["subject_id"],
            "topic_name": session["title"],
            "subject_name": subject_doc["name"] if subject_doc else "",
            "last_position": payload.content.strip()[:120],
            "updated_at": now,
        }},
        upsert=True,
    )

    return await _session_view(db, sid, current)


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    if not ObjectId.is_valid(session_id):
        raise HTTPException(status_code=400, detail="Invalid session id")
    sid = ObjectId(session_id)
    session = await db.tutor_sessions.find_one({"_id": sid, "user_id": ObjectId(current.id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return await _session_view(db, sid, current)


async def _session_view(db, sid: ObjectId, current: User) -> dict:
    session = await db.tutor_sessions.find_one({"_id": sid, "user_id": ObjectId(current.id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    topic = await db.topics.find_one({"_id": session["topic_id"]})
    subject = await db.subjects.find_one({"_id": session["subject_id"]})
    messages = await db.tutor_messages.find({"session_id": sid}).sort("created_at", 1).to_list(500)
    return {
        "session": {
            "id": str(session["_id"]),
            "topic_id": str(session["topic_id"]),
            "subject_id": str(session["subject_id"]),
            "title": session["title"],
            "created_at": session["created_at"],
            "updated_at": session["updated_at"],
            "context_snapshot": session.get("context_snapshot", {}),
        },
        "topic": {"id": str(topic["_id"]), "name": topic["name"],
                  "description": topic.get("description")} if topic else None,
        "subject": {"id": str(subject["_id"]), "name": subject["name"],
                    "code": subject.get("code")} if subject else None,
        "messages": [
            {"id": str(m["_id"]), "role": m["role"], "content": m["content"], "created_at": m["created_at"]}
            for m in messages
        ],
    }
