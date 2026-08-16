"""Admin routes — manage the subject source registry (Level 2/3 trusted sources).

All routes require `role='admin'`. External sources support the Tutor and student
understanding; they never override official university syllabus or PYQs used by
the AI Paper Prediction engine — that rule is enforced by the retrieval layer,
not by this admin surface.
"""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError

from auth_utils import require_admin
from db import get_db, utc_now_iso
from ingest import ingest_all
from models import SubjectSourceCreate, User


router = APIRouter(prefix="/admin", tags=["admin"])


def _oid(v: str, label: str) -> ObjectId:
    if not v or not ObjectId.is_valid(v):
        raise HTTPException(status_code=400, detail=f"Invalid {label} id")
    return ObjectId(v)


@router.get("/subjects")
async def list_all_subjects(current: User = Depends(require_admin)):
    """Flat list of all subjects across the pilot hierarchy for admin lookup."""
    db = get_db()
    docs = await db.subjects.find({}).sort("code").to_list(500)
    out = []
    for d in docs:
        sem = await db.semesters.find_one({"_id": d["semester_id"]})
        prog = await db.programs.find_one({"_id": sem["program_id"]}) if sem else None
        dept = None
        if prog and prog.get("department_id"):
            dept = await db.departments.find_one({"_id": prog["department_id"]})
        out.append({
            "id": str(d["_id"]),
            "code": d.get("code"),
            "name": d.get("name"),
            "description": d.get("description"),
            "semester": {"id": str(sem["_id"]), "name": sem["name"], "number": sem["number"]} if sem else None,
            "program": {"id": str(prog["_id"]), "code": prog.get("code")} if prog else None,
            "department": {"id": str(dept["_id"]), "code": dept.get("code"), "name": dept.get("name")} if dept else None,
        })
    return out


@router.get("/subjects/{subject_id}/sources")
async def admin_list_sources(subject_id: str, current: User = Depends(require_admin)):
    db = get_db()
    sid = _oid(subject_id, "subject")
    docs = await db.subject_sources.find({"subject_id": sid}).sort([("priority", 1), ("trust_level", 1), ("name", 1)]).to_list(200)
    return [_source_view(d) for d in docs]


@router.post("/sources", status_code=201)
async def admin_create_source(payload: SubjectSourceCreate, current: User = Depends(require_admin)):
    db = get_db()
    sid = _oid(payload.subject_id, "subject")
    if not await db.subjects.find_one({"_id": sid}):
        raise HTTPException(status_code=404, detail="Subject not found")

    doc = {
        "subject_id": sid,
        "name": payload.name.strip(),
        "url": payload.url,
        "provider": payload.provider,
        "kind": payload.kind,
        "trust_level": payload.trust_level,
        "priority": payload.priority,
        "use_for": payload.use_for or [],
        "notes": payload.notes,
        "license": payload.license,
        "active": True,
        "created_by": ObjectId(current.id),
        "created_at": utc_now_iso(),
    }
    try:
        res = await db.subject_sources.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="A source with this name already exists for this subject")
    saved = await db.subject_sources.find_one({"_id": res.inserted_id})
    return _source_view(saved)


@router.delete("/sources/{source_id}", status_code=204)
async def admin_delete_source(source_id: str, current: User = Depends(require_admin)):
    db = get_db()
    sid = _oid(source_id, "source")
    res = await db.subject_sources.delete_one({"_id": sid})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Source not found")
    return None


@router.patch("/sources/{source_id}")
async def admin_toggle_source(
    source_id: str,
    active: bool = Query(...),
    current: User = Depends(require_admin),
):
    db = get_db()
    sid = _oid(source_id, "source")
    res = await db.subject_sources.update_one({"_id": sid}, {"$set": {"active": active}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Source not found")
    saved = await db.subject_sources.find_one({"_id": sid})
    return _source_view(saved)


def _source_view(d: dict) -> dict:
    return {
        "id": str(d["_id"]),
        "subject_id": str(d["subject_id"]),
        "name": d.get("name"),
        "url": d.get("url"),
        "provider": d.get("provider"),
        "kind": d.get("kind"),
        "trust_level": d.get("trust_level", 2),
        "priority": d.get("priority", "primary"),
        "use_for": d.get("use_for", []),
        "notes": d.get("notes"),
        "license": d.get("license"),
        "active": bool(d.get("active", True)),
        "created_at": d.get("created_at"),
    }


# --- Ingestion & PYQ endpoints (admin-only) --------------------------------

@router.post("/ingest/pyqs")
async def admin_run_ingestion(current: User = Depends(require_admin)):
    """Idempotently ingest the pre-validated PYQ JSONs from /app/ingest_data/.

    Safe to re-run; deduplicates by (subject_short + year + month + course_code + page_start).
    """
    return await ingest_all(verification_status="OFFICIAL")


@router.get("/question-papers")
async def admin_list_papers(
    subject_id: str | None = Query(default=None),
    regime: str | None = Query(default=None),
    current: User = Depends(require_admin),
):
    db = get_db()
    q: dict = {}
    if subject_id and ObjectId.is_valid(subject_id):
        q["subject_id"] = ObjectId(subject_id)
    if regime:
        q["regime"] = regime
    docs = await db.question_papers_v2.find(q).sort([("year", -1), ("month", -1)]).to_list(500)
    return [_paper_view(d) for d in docs]


@router.get("/question-papers/summary")
async def admin_papers_summary(current: User = Depends(require_admin)):
    """Regime-aware paper + question counts, grouped by subject."""
    db = get_db()
    subjects = await db.subjects.find({}).sort("code").to_list(200)
    out = []
    for s in subjects:
        agg = await db.question_papers_v2.aggregate([
            {"$match": {"subject_id": s["_id"]}},
            {"$group": {
                "_id": "$regime",
                "papers": {"$sum": 1},
                "questions": {"$sum": {"$ifNull": ["$question_count", 0]}},
            }},
        ]).to_list(20)
        by_regime = {a["_id"]: {"papers": a["papers"], "questions": a["questions"]} for a in agg}
        out.append({
            "subject_id": str(s["_id"]),
            "code": s.get("code"),
            "short_code": s.get("short_code"),
            "name": s.get("name"),
            "OU": by_regime.get("Osmania University affiliated", {"papers": 0, "questions": 0}),
            "AUT": by_regime.get("Matrusri Autonomous", {"papers": 0, "questions": 0}),
            "REV": by_regime.get("Needs Review", {"papers": 0, "questions": 0}),
        })
    return out


def _paper_view(d: dict) -> dict:
    return {
        "id": str(d["_id"]),
        "subject_id": str(d["subject_id"]),
        "subject_name_printed": d.get("subject_name_printed"),
        "course_code_printed": d.get("course_code_printed"),
        "year": d.get("year"),
        "month": d.get("month"),
        "exam_type": d.get("exam_type"),
        "exam_session": d.get("exam_session"),
        "semester": d.get("semester"),
        "duration_hours": d.get("duration_hours"),
        "max_marks": d.get("max_marks"),
        "regime": d.get("regime"),
        "regime_evidence": d.get("regime_evidence"),
        "source_page_start": d.get("source_page_start"),
        "source_page_end": d.get("source_page_end"),
        "verification_status": d.get("verification_status"),
        "question_count": d.get("question_count", 0),
        "branch": d.get("branch"),
    }
