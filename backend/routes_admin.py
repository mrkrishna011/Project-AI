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
        dept = await db.departments.find_one({"_id": prog["department_id"]}) if prog else None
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
