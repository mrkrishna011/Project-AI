"""Idempotent seeding of a minimal academic hierarchy for the pilot demo.

We store just enough structure to demonstrate the API integration end-to-end.
NOTHING here is official university data. Real ingestion happens in a later phase.
"""
from __future__ import annotations

from bson import ObjectId

from db import get_db, utc_now_iso


PILOT = {
    "university": {"name": "Pilot University", "code": "PU", "country": "IN"},
    "college": {"name": "Pilot College of Engineering", "code": "PCE"},
    "department": {"name": "Department of Computing", "code": "CS"},
    "program": {"name": "BSc Computer Science", "code": "BSC-CS", "degree": "BSc"},
    "semester": {"name": "Semester 2", "number": 2},
    "subjects": [
        {
            "name": "Computing Foundations",
            "code": "CS 201",
            "description": "Build a strong base in algorithms, systems, and problem solving.",
            "color": "blue",
            "units": [
                {
                    "name": "Thinking Like a Computer Scientist",
                    "order": 1,
                    "description": "Foundational habits for reasoning about problems and solutions.",
                    "topics": [
                        {
                            "name": "Problem decomposition",
                            "description": "Break complex problems into smaller, workable pieces.",
                            "importance": "core",
                            "estimated_minutes": 25,
                        },
                        {
                            "name": "Algorithms and flow",
                            "description": "Sequence, selection, and repetition in solving problems.",
                            "importance": "core",
                            "estimated_minutes": 35,
                        },
                    ],
                },
                {
                    "name": "Data and Decisions",
                    "order": 2,
                    "description": "Represent data cleanly and make small design decisions well.",
                    "topics": [
                        {
                            "name": "Working with patterns",
                            "description": "Notice, describe, and reuse recurring solution patterns.",
                            "importance": "important",
                            "estimated_minutes": 30,
                        },
                    ],
                },
            ],
        },
        {
            "name": "Data & Society",
            "code": "CS 205",
            "description": "Explore how data shapes decisions, communities, and responsible technology.",
            "color": "green",
            "units": [
                {
                    "name": "Data in Context",
                    "order": 1,
                    "description": "Where data comes from, and what it can and cannot tell us.",
                    "topics": [
                        {
                            "name": "Evidence and interpretation",
                            "description": "Read data claims with a careful, curious eye.",
                            "importance": "important",
                            "estimated_minutes": 30,
                        },
                    ],
                },
            ],
        },
        {
            "name": "Human-Centred Design",
            "code": "CS 210",
            "description": "Learn to design useful, inclusive experiences around real human needs.",
            "color": "amber",
            "units": [
                {
                    "name": "Understanding People",
                    "order": 1,
                    "description": "Build empathy for the people who will use what you make.",
                    "topics": [
                        {
                            "name": "Listening to users",
                            "description": "Ask good questions and listen for what matters.",
                            "importance": "supporting",
                            "estimated_minutes": 20,
                        },
                    ],
                },
            ],
        },
    ],
}


async def _upsert(coll, key: dict, doc: dict) -> ObjectId:
    """Insert if not exists (by key); return _id."""
    existing = await coll.find_one(key)
    if existing:
        # Merge in any missing display fields (idempotent)
        updates = {k: v for k, v in doc.items() if k not in existing and k != "_id"}
        if updates:
            await coll.update_one({"_id": existing["_id"]}, {"$set": updates})
        return existing["_id"]
    doc = {**doc, "created_at": utc_now_iso()}
    res = await coll.insert_one(doc)
    return res.inserted_id


async def ensure_indexes():
    db = get_db()
    await db.users.create_index("email", unique=True)
    await db.subjects.create_index("semester_id")
    await db.units.create_index("subject_id")
    await db.topics.create_index("unit_id")
    await db.topics.create_index("subject_id")
    await db.tutor_sessions.create_index("user_id")
    await db.tutor_messages.create_index("session_id")
    await db.continue_learning.create_index("user_id", unique=True)


async def seed_pilot() -> dict:
    """Seed the minimal pilot hierarchy. Idempotent."""
    db = get_db()
    p = PILOT

    uni_id = await _upsert(db.universities, {"code": p["university"]["code"]}, dict(p["university"]))
    col_id = await _upsert(
        db.colleges,
        {"university_id": uni_id, "code": p["college"]["code"]},
        {"university_id": uni_id, **p["college"]},
    )
    dep_id = await _upsert(
        db.departments,
        {"college_id": col_id, "code": p["department"]["code"]},
        {"college_id": col_id, **p["department"]},
    )
    prog_id = await _upsert(
        db.programs,
        {"department_id": dep_id, "code": p["program"]["code"]},
        {"department_id": dep_id, **p["program"]},
    )
    sem_id = await _upsert(
        db.semesters,
        {"program_id": prog_id, "number": p["semester"]["number"]},
        {"program_id": prog_id, **p["semester"]},
    )

    for subj in p["subjects"]:
        subj_id = await _upsert(
            db.subjects,
            {"semester_id": sem_id, "code": subj["code"]},
            {
                "semester_id": sem_id,
                "name": subj["name"],
                "code": subj["code"],
                "description": subj["description"],
                "color": subj["color"],
            },
        )
        for unit in subj["units"]:
            unit_id = await _upsert(
                db.units,
                {"subject_id": subj_id, "order": unit["order"]},
                {
                    "subject_id": subj_id,
                    "name": unit["name"],
                    "order": unit["order"],
                    "description": unit["description"],
                },
            )
            for topic in unit["topics"]:
                await _upsert(
                    db.topics,
                    {"unit_id": unit_id, "name": topic["name"]},
                    {
                        "unit_id": unit_id,
                        "subject_id": subj_id,
                        "name": topic["name"],
                        "description": topic["description"],
                        "importance": topic["importance"],
                        "estimated_minutes": topic["estimated_minutes"],
                    },
                )

    return {
        "university_id": str(uni_id),
        "college_id": str(col_id),
        "department_id": str(dep_id),
        "program_id": str(prog_id),
        "semester_id": str(sem_id),
    }
