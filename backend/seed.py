"""Idempotent seeding of the pilot academic hierarchy.

Pilot data — not official university content. Real ingestion is a later phase.
"""
from __future__ import annotations

from bson import ObjectId

from db import get_db, utc_now_iso


# --- Pilot hierarchy definition ------------------------------------------

UNIVERSITY = {"name": "Osmania University", "code": "OU", "country": "IN"}
LEGACY_UNIVERSITY = {"name": "Pilot University", "code": "PU", "country": "IN"}  # kept for back-compat with earlier dev

COLLEGE = {"name": "Matrusri Engineering College", "code": "MREC",
           "website": "https://matrusri.edu.in/"}

DEPARTMENTS = [
    {"name": "Civil Engineering", "code": "CE", "is_pilot": False},
    {"name": "Mechanical Engineering", "code": "ME", "is_pilot": False},
    {"name": "Electrical and Electronics Engineering", "code": "EEE", "is_pilot": False},
    {"name": "Electronics and Communication Engineering", "code": "ECE", "is_pilot": False},
    {"name": "Computer Science and Engineering", "code": "CSE", "is_pilot": False},
    {"name": "Information Technology", "code": "IT", "is_pilot": False},
    {"name": "Computer Science and Design", "code": "CSD", "is_pilot": True},
    {"name": "Artificial Intelligence and Machine Learning", "code": "AIML", "is_pilot": False},
]

# Under CSD → BTech program → 8 semesters
CSD_PROGRAM = {"name": "B.Tech in Computer Science and Design", "code": "BTECH-CSD", "degree": "B.Tech"}

# Illustrative demo curriculum for the pilot preview (NOT official syllabus).
# Real ingestion from https://matrusri.edu.in/ arrives in the next phase.
CSD_SEM5_SUBJECTS = [
    {
        "name": "Design Thinking Foundations",
        "code": "CSD 501",
        "description": "Explore empathy, problem framing, ideation, and prototyping habits used across product design.",
        "color": "blue",
        "units": [
            {
                "name": "Empathy & Problem Framing",
                "order": 1,
                "description": "Understand the people you're designing for and frame the right problem.",
                "topics": [
                    {"name": "Listening to users", "description": "Ask good questions and listen for what matters.",
                     "importance": "core", "estimated_minutes": 25},
                    {"name": "Problem decomposition", "description": "Break complex problems into smaller, workable pieces.",
                     "importance": "core", "estimated_minutes": 30},
                ],
            },
            {
                "name": "Ideation & Prototyping",
                "order": 2,
                "description": "Move from insight to a small, testable idea quickly.",
                "topics": [
                    {"name": "Sketching to think", "description": "Use low-fidelity sketches to explore ideas fast.",
                     "importance": "important", "estimated_minutes": 25},
                ],
            },
        ],
    },
    {
        "name": "Data Structures & Algorithms",
        "code": "CSD 502",
        "description": "Reason about arrays, lists, trees, and graphs; compare basic algorithm strategies.",
        "color": "green",
        "units": [
            {
                "name": "Linear Structures",
                "order": 1,
                "description": "Arrays, lists, stacks, queues — the everyday building blocks.",
                "topics": [
                    {"name": "Arrays and dynamic arrays", "description": "Growing lists in memory: cost, resizing, and traps.",
                     "importance": "core", "estimated_minutes": 30},
                    {"name": "Stacks and queues", "description": "LIFO and FIFO patterns and when they show up.",
                     "importance": "important", "estimated_minutes": 25},
                ],
            },
        ],
    },
    {
        "name": "Human-Centred Interaction Design",
        "code": "CSD 503",
        "description": "Design usable, inclusive, and delightful digital interactions.",
        "color": "amber",
        "units": [
            {
                "name": "Interaction Basics",
                "order": 1,
                "description": "The vocabulary of interfaces and the principles that guide them.",
                "topics": [
                    {"name": "Feedback and affordance", "description": "How a good interface tells the user what it can do.",
                     "importance": "core", "estimated_minutes": 20},
                ],
            },
        ],
    },
]


# --- Helpers -------------------------------------------------------------


async def _upsert(coll, key: dict, doc: dict) -> ObjectId:
    """Insert if not exists (matched by key); otherwise merge missing fields. Returns _id."""
    existing = await coll.find_one(key)
    if existing:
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
    await db.universities.create_index("code", unique=True)
    await db.colleges.create_index([("university_id", 1), ("code", 1)], unique=True)
    await db.departments.create_index([("college_id", 1), ("code", 1)], unique=True)
    await db.programs.create_index([("department_id", 1), ("code", 1)], unique=True)
    await db.semesters.create_index([("program_id", 1), ("number", 1)], unique=True)
    await db.subjects.create_index("semester_id")
    await db.units.create_index("subject_id")
    await db.topics.create_index("unit_id")
    await db.topics.create_index("subject_id")
    await db.tutor_sessions.create_index("user_id")
    await db.tutor_messages.create_index("session_id")
    await db.continue_learning.create_index("user_id", unique=True)


async def seed_pilot() -> dict:
    """Seed Osmania University → Matrusri → 8 departments → BTech CSD → 8 semesters → Sem 5 subjects. Idempotent."""
    db = get_db()

    # Keep the earlier "Pilot University" record alive so old dev accounts continue to work.
    await _upsert(db.universities, {"code": LEGACY_UNIVERSITY["code"]}, dict(LEGACY_UNIVERSITY))

    uni_id = await _upsert(db.universities, {"code": UNIVERSITY["code"]}, dict(UNIVERSITY))
    col_id = await _upsert(
        db.colleges,
        {"university_id": uni_id, "code": COLLEGE["code"]},
        {"university_id": uni_id, **COLLEGE},
    )

    dept_ids: dict[str, ObjectId] = {}
    for d in DEPARTMENTS:
        dept_ids[d["code"]] = await _upsert(
            db.departments,
            {"college_id": col_id, "code": d["code"]},
            {"college_id": col_id, **d},
        )

    csd_id = dept_ids["CSD"]
    prog_id = await _upsert(
        db.programs,
        {"department_id": csd_id, "code": CSD_PROGRAM["code"]},
        {"department_id": csd_id, **CSD_PROGRAM},
    )

    semester_ids: dict[int, ObjectId] = {}
    for n in range(1, 9):
        semester_ids[n] = await _upsert(
            db.semesters,
            {"program_id": prog_id, "number": n},
            {"program_id": prog_id, "name": f"Semester {n}", "number": n},
        )

    # Attach the 3 demo subjects to CSD Semester 5.
    sem5_id = semester_ids[5]
    for subj in CSD_SEM5_SUBJECTS:
        subj_id = await _upsert(
            db.subjects,
            {"semester_id": sem5_id, "code": subj["code"]},
            {
                "semester_id": sem5_id,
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
        "csd_department_id": str(csd_id),
        "program_id": str(prog_id),
        "sem5_id": str(sem5_id),
    }
