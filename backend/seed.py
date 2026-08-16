"""Idempotent seeding of the pilot academic hierarchy + first-year subjects,
subject source registry, and admin account.

Pilot data — not official university content. Real syllabus/paper ingestion
happens in a later phase.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import bcrypt
from bson import ObjectId

from db import get_db, utc_now_iso

logger = logging.getLogger(__name__)


# --- Pilot hierarchy ------------------------------------------------------

UNIVERSITY = {"name": "Osmania University", "code": "OU", "country": "IN"}
LEGACY_UNIVERSITY = {"name": "Pilot University", "code": "PU", "country": "IN"}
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

CSD_PROGRAM = {"name": "B.Tech in Computer Science and Design", "code": "BTECH-CSD", "degree": "B.Tech"}

# --- First-year subject layout ------------------------------------------
# MVP scope: first-year engineering students only.
# Typical Indian BTech Year-1 split; kept simple for the pilot.
FIRST_YEAR_SUBJECTS = [
    # Semester 1
    {"semester_number": 1, "code": "MATH-I",   "name": "Mathematics-I",
     "description": "Calculus, matrices, and differential equations for engineers.", "color": "blue"},
    {"semester_number": 1, "code": "PHY",      "name": "Engineering Physics",
     "description": "Waves, optics, quantum ideas, and electromagnetism for engineers.", "color": "amber"},
    {"semester_number": 1, "code": "BEE",      "name": "Basic Electrical Engineering",
     "description": "DC/AC circuits, electrical machines, and network theorems.", "color": "green"},
    {"semester_number": 1, "code": "PPS-C",    "name": "Programming for Problem Solving using C",
     "description": "Problem solving, algorithms, and programming in C.", "color": "sky"},
    # Semester 2
    {"semester_number": 2, "code": "MATH-II",  "name": "Mathematics-II",
     "description": "Advanced calculus, linear algebra, and complex analysis for engineers.", "color": "blue"},
    {"semester_number": 2, "code": "CHEM",     "name": "Engineering Chemistry",
     "description": "Structure of matter, reactions, and industrial chemistry.", "color": "green"},
    {"semester_number": 2, "code": "PPS-PY",   "name": "Programming for Problem Solving using Python",
     "description": "Python programming, data structures, and problem solving.", "color": "sky"},
    {"semester_number": 2, "code": "ENG",      "name": "English",
     "description": "Communication, grammar, technical writing, and comprehension.", "color": "amber"},
]

# --- Approved external source registry ---------------------------------
# Per product spec: NPTEL / IIT / SWAYAM / CEC / OpenStax etc. — trusted educational sources.
# These are supporting knowledge sources; they do NOT override official syllabus/PYQs.
FIRST_YEAR_SUBJECT_SOURCES = {
    "MATH-I": [
        {"name": "NPTEL — Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105123",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Mathematical concepts", "Derivations", "Worked examples", "Formula explanations", "Tutor explanations"]},
        {"name": "NPTEL — Advanced Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105035",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Mathematical concepts", "Derivations", "Formula explanations"]},
    ],
    "MATH-II": [
        {"name": "NPTEL — Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105123",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Mathematical concepts", "Derivations", "Worked examples", "Tutor explanations"]},
        {"name": "SWAYAM — NPTEL Mathematics Courses", "url": "https://swayam.gov.in/explorer?category=Mathematics",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Mathematical concepts", "Worked examples"]},
    ],
    "CHEM": [
        {"name": "NPTEL — Engineering Chemistry (IIT)", "url": "https://nptel.ac.in/courses/104101021",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Chemistry concepts", "Reactions", "Theory", "Explanations", "Concept relationships"]},
        {"name": "OpenStax — Chemistry", "url": "https://openstax.org/details/books/chemistry-2e",
         "provider": "OpenStax", "kind": "textbook", "trust_level": 2, "priority": "secondary",
         "use_for": ["Chemistry concepts", "Reactions", "Explanations"]},
    ],
    "BEE": [
        {"name": "NPTEL — Fundamentals of Electrical Engineering (IIT Kharagpur)",
         "url": "https://nptel.ac.in/courses/108105053",
         "provider": "IIT Kharagpur", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Circuit concepts", "DC/AC concepts", "Electrical machines", "Electrical theory", "Worked explanations"]},
        {"name": "SWAYAM — NPTEL Electrical Engineering", "url": "https://swayam.gov.in/explorer?category=Electrical%20Engineering",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Circuit concepts", "Electrical theory"]},
    ],
    "PPS-C": [
        {"name": "NPTEL — Problem Solving Through Programming in C (IIT Kharagpur)",
         "url": "https://nptel.ac.in/courses/106105171",
         "provider": "IIT Kharagpur", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["C concepts", "Algorithms", "Program flow", "Arrays", "Functions", "Pointers", "Recursion", "Structures", "Problem solving", "Code explanations"]},
        {"name": "NPTEL — Introduction to Programming in C (IIT Kanpur)",
         "url": "https://nptel.ac.in/courses/106104128",
         "provider": "IIT Kanpur", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["C concepts", "Program flow", "Code explanations"]},
    ],
    "PPS-PY": [
        {"name": "NPTEL — Programming, Data Structures and Algorithms Using Python",
         "url": "https://nptel.ac.in/courses/106106145",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Python syntax", "Programming concepts", "Algorithms", "Data structures", "Problem solving", "Code explanations"]},
        {"name": "SWAYAM — NPTEL Python Courses", "url": "https://swayam.gov.in/explorer?searchText=python",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Python syntax", "Programming concepts"]},
    ],
    "PHY": [
        {"name": "NPTEL — Engineering Physics I (IIT Roorkee)", "url": "https://nptel.ac.in/courses/115107095",
         "provider": "IIT Roorkee", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Physics theory", "Mathematical relationships", "Derivations", "Physical interpretation", "Concept explanations"]},
        {"name": "NPTEL — Engineering Physics I (IIT Guwahati)", "url": "https://nptel.ac.in/courses/115103108",
         "provider": "IIT Guwahati", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Physics theory", "Derivations", "Concept explanations"]},
    ],
    "ENG": [
        {"name": "NPTEL — Technical English / Communication Skills",
         "url": "https://nptel.ac.in/courses/109106094",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Grammar", "Communication", "Technical writing", "Reading comprehension", "Vocabulary", "Writing skills"]},
        {"name": "SWAYAM/CEC — English & Communication Resources",
         "url": "https://swayam.gov.in/explorer?category=English%20Language",
         "provider": "CEC/SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Grammar", "Communication concepts", "Vocabulary"]},
    ],
}


# --- Helpers -------------------------------------------------------------

async def _upsert(coll, key: dict, doc: dict) -> ObjectId:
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
    await db.subjects.create_index([("semester_id", 1), ("code", 1)], unique=True)
    await db.units.create_index("subject_id")
    await db.topics.create_index("unit_id")
    await db.topics.create_index("subject_id")
    await db.tutor_sessions.create_index("user_id")
    await db.tutor_messages.create_index("session_id")
    await db.continue_learning.create_index("user_id", unique=True)
    await db.subject_sources.create_index("subject_id")
    await db.subject_sources.create_index([("subject_id", 1), ("name", 1)], unique=True)


async def seed_admin() -> Optional[str]:
    """Seed the admin account from ADMIN_EMAIL / ADMIN_PASSWORD env. Never hardcoded."""
    db = get_db()
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not email or not password:
        logger.info("Admin seed skipped — ADMIN_EMAIL / ADMIN_PASSWORD not set.")
        return None

    existing = await db.users.find_one({"email": email})
    now = utc_now_iso()
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    if existing:
        # Ensure role and password are aligned with current secrets. Keep it idempotent.
        updates = {"role": "admin"}
        # Only reset password if the current one no longer matches the env value.
        current_hash = existing.get("password_hash", "")
        try:
            if not bcrypt.checkpw(password.encode("utf-8"), current_hash.encode("utf-8")):
                updates["password_hash"] = password_hash
        except (ValueError, TypeError):
            updates["password_hash"] = password_hash
        await db.users.update_one({"_id": existing["_id"]}, {"$set": updates})
        return str(existing["_id"])

    doc = {
        "email": email,
        "name": "UniMind Admin",
        "password_hash": password_hash,
        "role": "admin",
        "context": {},
        "created_at": now,
    }
    res = await db.users.insert_one(doc)
    logger.info("Admin account created: %s", email)
    return str(res.inserted_id)


async def seed_pilot() -> dict:
    """Osmania → Matrusri → 8 depts → BTech CSD → 8 semesters → first-year subjects + sources. Idempotent."""
    db = get_db()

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

    # First-year subjects (Semesters 1 & 2) — the MVP scope.
    subject_ids: dict[str, ObjectId] = {}
    for subj in FIRST_YEAR_SUBJECTS:
        sem_id = semester_ids[subj["semester_number"]]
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
        subject_ids[subj["code"]] = subj_id

    # Subject source registry (external sources — Level 2/3, primary/secondary).
    for code, sources in FIRST_YEAR_SUBJECT_SOURCES.items():
        subj_id = subject_ids.get(code)
        if not subj_id:
            continue
        for s in sources:
            await _upsert(
                db.subject_sources,
                {"subject_id": subj_id, "name": s["name"]},
                {
                    "subject_id": subj_id,
                    "name": s["name"],
                    "url": s.get("url"),
                    "provider": s.get("provider"),
                    "kind": s.get("kind"),
                    "trust_level": s.get("trust_level", 2),
                    "priority": s.get("priority", "primary"),
                    "use_for": s.get("use_for", []),
                    "notes": s.get("notes"),
                    "license": s.get("license"),
                    "active": True,
                },
            )

    admin_id = await seed_admin()

    return {
        "university_id": str(uni_id),
        "college_id": str(col_id),
        "csd_department_id": str(csd_id),
        "program_id": str(prog_id),
        "subjects_seeded": list(subject_ids.keys()),
        "admin_seeded": bool(admin_id),
    }
