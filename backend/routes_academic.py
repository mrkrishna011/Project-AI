"""Academic hierarchy routes (read-only for MVP; write comes with the ingestion phase)."""
from __future__ import annotations

from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth_utils import get_current_user
from db import get_db
from models import Subject, Topic, Unit, User


router = APIRouter(prefix="/academic", tags=["academic"])


def _oid(v: str, label: str) -> ObjectId:
    if not v or not ObjectId.is_valid(v):
        raise HTTPException(status_code=400, detail=f"Invalid {label} id")
    return ObjectId(v)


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
                out[key.replace("_id", "")] = {"id": str(doc["_id"]), "name": doc["name"], "code": doc.get("code")}
    return out


@router.get("/context")
async def get_context(current: User = Depends(get_current_user)):
    db = get_db()
    return await _resolve_context(db, current)


@router.get("/tree")
async def get_tree(current: User = Depends(get_current_user)):
    """Return the entire hierarchy visible to the current student's context."""
    db = get_db()
    ctx = current.context.model_dump() if current.context else {}
    semester_id = ctx.get("semester_id")
    if not semester_id:
        return {"context": await _resolve_context(db, current), "subjects": []}

    subjects = []
    async for subj in db.subjects.find({"semester_id": ObjectId(semester_id)}).sort("code"):
        units = []
        async for unit in db.units.find({"subject_id": subj["_id"]}).sort("order"):
            topics = []
            async for topic in db.topics.find({"unit_id": unit["_id"]}):
                topics.append({
                    "id": str(topic["_id"]),
                    "name": topic["name"],
                    "description": topic.get("description"),
                    "importance": topic.get("importance"),
                    "estimated_minutes": topic.get("estimated_minutes", 20),
                })
            units.append({
                "id": str(unit["_id"]),
                "name": unit["name"],
                "order": unit["order"],
                "description": unit.get("description"),
                "topics": topics,
            })
        subjects.append({
            "id": str(subj["_id"]),
            "name": subj["name"],
            "code": subj["code"],
            "description": subj.get("description"),
            "color": subj.get("color", "blue"),
            "units": units,
        })

    return {"context": await _resolve_context(db, current), "subjects": subjects}


@router.get("/subjects")
async def list_subjects(
    semester_id: Optional[str] = Query(default=None),
    current: User = Depends(get_current_user),
):
    db = get_db()
    ctx = current.context.model_dump() if current.context else {}
    sem = semester_id or ctx.get("semester_id")
    if not sem:
        return []
    docs = await db.subjects.find({"semester_id": _oid(sem, "semester")}).sort("code").to_list(200)
    return [
        {"id": str(d["_id"]), "name": d["name"], "code": d["code"], "description": d.get("description"),
         "color": d.get("color", "blue")}
        for d in docs
    ]


@router.get("/subjects/{subject_id}")
async def get_subject(subject_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    sid = _oid(subject_id, "subject")
    subj = await db.subjects.find_one({"_id": sid})
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    units = []
    async for unit in db.units.find({"subject_id": sid}).sort("order"):
        topics = await db.topics.find({"unit_id": unit["_id"]}).to_list(200)
        units.append({
            "id": str(unit["_id"]),
            "name": unit["name"],
            "order": unit["order"],
            "description": unit.get("description"),
            "topics": [
                {
                    "id": str(t["_id"]),
                    "name": t["name"],
                    "description": t.get("description"),
                    "importance": t.get("importance"),
                    "estimated_minutes": t.get("estimated_minutes", 20),
                }
                for t in topics
            ],
        })
    return {
        "id": str(subj["_id"]),
        "name": subj["name"],
        "code": subj["code"],
        "description": subj.get("description"),
        "color": subj.get("color", "blue"),
        "units": units,
    }


@router.get("/topics/{topic_id}")
async def get_topic(topic_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    tid = _oid(topic_id, "topic")
    t = await db.topics.find_one({"_id": tid})
    if not t:
        raise HTTPException(status_code=404, detail="Topic not found")
    subj = await db.subjects.find_one({"_id": t["subject_id"]})
    unit = await db.units.find_one({"_id": t["unit_id"]})
    return {
        "id": str(t["_id"]),
        "name": t["name"],
        "description": t.get("description"),
        "importance": t.get("importance"),
        "estimated_minutes": t.get("estimated_minutes", 20),
        "subject": {"id": str(subj["_id"]), "name": subj["name"], "code": subj["code"]} if subj else None,
        "unit": {"id": str(unit["_id"]), "name": unit["name"]} if unit else None,
    }


@router.get("/subjects/{subject_id}/papers")
async def list_subject_papers(subject_id: str, current: User = Depends(get_current_user)):
    """List all question papers for a subject with regime metadata (public read)."""
    db = get_db()
    sid = _oid(subject_id, "subject")
    if not await db.subjects.find_one({"_id": sid}):
        raise HTTPException(status_code=404, detail="Subject not found")
    docs = await db.question_papers_v2.find({"subject_id": sid}).sort([("year", -1), ("month", -1)]).to_list(500)
    return [
        {
            "id": str(d["_id"]),
            "year": d.get("year"),
            "month": d.get("month"),
            "exam_type": d.get("exam_type"),
            "exam_session": d.get("exam_session"),
            "regime": d.get("regime"),
            "regime_evidence": d.get("regime_evidence"),
            "max_marks": d.get("max_marks"),
            "duration_hours": d.get("duration_hours"),
            "question_count": d.get("question_count", 0),
            "verification_status": d.get("verification_status"),
            "semester": d.get("semester"),
            "subject_name_printed": d.get("subject_name_printed"),
            "course_code_printed": d.get("course_code_printed"),
        }
        for d in docs
    ]


@router.get("/subjects/{subject_id}/papers/summary")
async def subject_papers_summary(subject_id: str, current: User = Depends(get_current_user)):
    """Regime-split paper + question counts for a single subject (public read)."""
    db = get_db()
    sid = _oid(subject_id, "subject")
    if not await db.subjects.find_one({"_id": sid}):
        raise HTTPException(status_code=404, detail="Subject not found")
    agg = await db.question_papers_v2.aggregate([
        {"$match": {"subject_id": sid}},
        {"$group": {
            "_id": "$regime",
            "papers": {"$sum": 1},
            "questions": {"$sum": {"$ifNull": ["$question_count", 0]}},
            "years": {"$addToSet": "$year"},
        }},
    ]).to_list(20)
    result = {
        "OU": {"papers": 0, "questions": 0, "years": []},
        "AUT": {"papers": 0, "questions": 0, "years": []},
        "REV": {"papers": 0, "questions": 0, "years": []},
        "total_papers": 0, "total_questions": 0,
    }
    for a in agg:
        key = "OU" if a["_id"] == "Osmania University affiliated" else \
              "AUT" if a["_id"] == "Matrusri Autonomous" else "REV"
        result[key] = {
            "papers": a["papers"], "questions": a["questions"],
            "years": sorted([y for y in a.get("years", []) if y]),
        }
        result["total_papers"] += a["papers"]
        result["total_questions"] += a["questions"]
    return result


@router.get("/subjects/{subject_id}/sources")
async def list_subject_sources(subject_id: str, current: User = Depends(get_current_user)):
    """Return approved external educational sources for a subject.

    Trust levels: 1=Primary Academic, 2=Trusted Educational (NPTEL/IIT/SWAYAM/CEC/OpenStax),
    3=Trusted Educational Video, 4=General Web. Only active sources are returned.
    """
    db = get_db()
    sid = _oid(subject_id, "subject")
    if not await db.subjects.find_one({"_id": sid}):
        raise HTTPException(status_code=404, detail="Subject not found")
    docs = await db.subject_sources.find({"subject_id": sid, "active": True}).sort([
        ("priority", 1), ("trust_level", 1), ("name", 1),
    ]).to_list(200)
    return [
        {
            "id": str(d["_id"]),
            "name": d.get("name"),
            "url": d.get("url"),
            "provider": d.get("provider"),
            "kind": d.get("kind"),
            "trust_level": d.get("trust_level", 2),
            "priority": d.get("priority", "primary"),
            "use_for": d.get("use_for", []),
            "notes": d.get("notes"),
        }
        for d in docs
    ]
