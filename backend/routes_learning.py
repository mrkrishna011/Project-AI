"""Student-scoped 'me' routes: Continue Learning + academic context updates."""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from auth_utils import get_current_user
from db import get_db
from models import ContextUpdateRequest, PublicUser, User


router = APIRouter(prefix="/me", tags=["me"])


def _oid(v: str, label: str) -> ObjectId:
    if not v or not ObjectId.is_valid(v):
        raise HTTPException(status_code=400, detail=f"Invalid {label} id")
    return ObjectId(v)


@router.get("/continue-learning")
async def continue_learning(current: User = Depends(get_current_user)):
    db = get_db()
    doc = await db.continue_learning.find_one({"user_id": ObjectId(current.id)})
    if not doc:
        return None
    return {
        "session_id": str(doc["session_id"]),
        "topic_id": str(doc["topic_id"]),
        "subject_id": str(doc["subject_id"]),
        "topic_name": doc.get("topic_name"),
        "subject_name": doc.get("subject_name"),
        "last_position": doc.get("last_position"),
        "updated_at": doc.get("updated_at"),
    }


@router.put("/context", response_model=PublicUser)
async def update_context(payload: ContextUpdateRequest, current: User = Depends(get_current_user)):
    db = get_db()

    university_id = _oid(payload.university_id, "university")
    college_id = _oid(payload.college_id, "college")
    department_id = _oid(payload.department_id, "department")

    # Validate the chain: college must belong to university; department to college.
    college = await db.colleges.find_one({"_id": college_id, "university_id": university_id})
    if not college:
        raise HTTPException(status_code=400, detail="College does not belong to the selected university")
    dept = await db.departments.find_one({"_id": department_id, "college_id": college_id})
    if not dept:
        raise HTTPException(status_code=400, detail="Department does not belong to the selected college")

    program_id_str = None
    semester_id_str = None
    if payload.semester_id:
        sem_id = _oid(payload.semester_id, "semester")
        sem = await db.semesters.find_one({"_id": sem_id})
        if not sem:
            raise HTTPException(status_code=404, detail="Semester not found")
        prog_id = sem["program_id"]
        # Allow either (a) traditional dept-owned program or (b) shared program pointed to by department.
        if dept.get("shared_program_id") and dept["shared_program_id"] == prog_id:
            program = await db.programs.find_one({"_id": prog_id})
        else:
            program = await db.programs.find_one({"_id": prog_id, "department_id": department_id})
        if not program:
            raise HTTPException(status_code=400, detail="Semester does not belong to the selected department")
        program_id_str = str(program["_id"])
        semester_id_str = str(sem["_id"])
    elif dept.get("is_pilot"):
        raise HTTPException(status_code=400, detail="Semester is required for pilot departments")

    new_context = {
        "university_id": str(university_id),
        "college_id": str(college_id),
        "department_id": str(department_id),
        "program_id": program_id_str,
        "semester_id": semester_id_str,
    }
    await db.users.update_one({"_id": ObjectId(current.id)}, {"$set": {"context": new_context}})

    # Re-fetch and return the enriched public user (with context_complete recomputed).
    from routes_auth import _to_public_user  # local import to avoid circular

    updated = await db.users.find_one({"_id": ObjectId(current.id)})
    return await _to_public_user(db, User.from_mongo(updated))
