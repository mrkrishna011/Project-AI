"""Onboarding lookup endpoints: browse the academic hierarchy pre-signup context."""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException

from auth_utils import get_current_user
from db import get_db
from models import User


router = APIRouter(prefix="/onboarding", tags=["onboarding"])


def _oid(v: str, label: str) -> ObjectId:
    if not v or not ObjectId.is_valid(v):
        raise HTTPException(status_code=400, detail=f"Invalid {label} id")
    return ObjectId(v)


@router.get("/universities")
async def list_universities(current: User = Depends(get_current_user)):
    db = get_db()
    docs = await db.universities.find({}, {"_id": 1, "name": 1, "code": 1, "country": 1}).sort("name", 1).to_list(200)
    return [{"id": str(d["_id"]), "name": d["name"], "code": d.get("code"), "country": d.get("country")} for d in docs]


@router.get("/universities/{university_id}/colleges")
async def list_colleges(university_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    uid = _oid(university_id, "university")
    docs = await db.colleges.find({"university_id": uid}).sort("name", 1).to_list(200)
    return [{"id": str(d["_id"]), "name": d["name"], "code": d.get("code"), "website": d.get("website")} for d in docs]


@router.get("/colleges/{college_id}/departments")
async def list_departments(college_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    cid = _oid(college_id, "college")
    docs = await db.departments.find({"college_id": cid}).sort("name", 1).to_list(200)
    return [
        {"id": str(d["_id"]), "name": d["name"], "code": d.get("code"), "is_pilot": bool(d.get("is_pilot"))}
        for d in docs
    ]


@router.get("/departments/{department_id}/semesters")
async def list_semesters(department_id: str, current: User = Depends(get_current_user)):
    db = get_db()
    did = _oid(department_id, "department")
    dept = await db.departments.find_one({"_id": did})
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    if not dept.get("is_pilot"):
        return {"is_pilot": False, "semesters": []}

    # Preferred path: department points to a shared program via shared_program_id.
    shared_prog_id = dept.get("shared_program_id")
    if shared_prog_id:
        program_id = shared_prog_id
    else:
        programs = await db.programs.find({"department_id": did}).to_list(20)
        if not programs:
            return {"is_pilot": True, "semesters": []}
        program_id = programs[0]["_id"]

    sem_docs = await db.semesters.find({"program_id": program_id}).sort("number", 1).to_list(50)
    return {
        "is_pilot": True,
        "program_id": str(program_id),
        "semesters": [
            {"id": str(s["_id"]), "name": s["name"], "number": s["number"], "program_id": str(s["program_id"])}
            for s in sem_docs
        ],
    }
