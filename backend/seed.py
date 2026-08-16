"""Idempotent seeding of the Matrusri Engineering College academic hierarchy.

Design decisions (P-005, first-year MVP):
- Osmania University → Matrusri Engineering College
- 7 branch departments (CSE-DS, EEE, ECE, CIVIL, MECHANICAL, CSE, AIML), all pilot-enabled.
- ONE shared "First-Year Common (R25)" program that owns the 8 first-year theory subjects.
- All 7 branches point to this shared program via `Department.shared_program_id`, so the
  same first-year subject pool serves every branch without duplicating rows.
- 8 subjects × 5 units = 40 units, seeded verbatim from the official Matrusri R25 syllabus.
- Existing subject_sources (NPTEL/IIT/SWAYAM) are preserved and re-seeded idempotently.

CSD is intentionally NOT seeded any more. Legacy CSD data is cleaned on startup.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

import bcrypt
from bson import ObjectId

from db import get_db, utc_now_iso

logger = logging.getLogger(__name__)

INGEST_DIR = Path(__file__).resolve().parent.parent / "ingest_data"


# --- Pilot hierarchy ------------------------------------------------------

UNIVERSITY = {"name": "Osmania University", "code": "OU", "country": "IN"}
LEGACY_UNIVERSITY = {"name": "Pilot University", "code": "PU", "country": "IN"}
COLLEGE = {"name": "Matrusri Engineering College", "code": "MREC",
           "website": "https://matrusri.edu.in/"}

# The 7 real branches. All share the same first-year pool.
DEPARTMENTS = [
    {"name": "Computer Science and Engineering (Data Science)", "code": "CSE-DS"},
    {"name": "Electrical and Electronics Engineering", "code": "EEE"},
    {"name": "Electronics and Communication Engineering", "code": "ECE"},
    {"name": "Civil Engineering", "code": "CIVIL"},
    {"name": "Mechanical Engineering", "code": "MECHANICAL"},
    {"name": "Computer Science and Engineering", "code": "CSE"},
    {"name": "Artificial Intelligence and Machine Learning", "code": "AIML"},
]

SHARED_PROGRAM = {
    "name": "First-Year Common (R25) — B.Tech",
    "code": "MREC-FY-R25",
    "degree": "B.Tech",
    "is_shared": True,
}

SYLLABUS_VERSION = {
    "code": "R25",
    "name": "Matrusri R25 2025-26",
    "regime": "Matrusri Autonomous",
    "academic_year_label": "2025-2026",
}

ACADEMIC_YEARS = [
    {"label": f"{y}-{y+1}", "start_year": y, "end_year": y + 1,
     "regime": "Osmania University affiliated"}
    for y in range(2010, 2023)
] + [
    {"label": f"{y}-{y+1}", "start_year": y, "end_year": y + 1,
     "regime": "Matrusri Autonomous"}
    for y in range(2023, 2027)
]


# --- Subject descriptions (branded, safe) --------------------------------
SUBJECT_META = {
    "DCVC":   {"description": "Differential calculus, multivariable calculus, vector calculus and special functions.",   "color": "blue",  "credits": 4},
    "PPS-C":  {"description": "Problem solving, algorithmic thinking and programming with C.",                            "color": "sky",   "credits": 3},
    "BEE":    {"description": "DC/AC circuits, electrical machines, network theorems and installation basics.",           "color": "green", "credits": 2},
    "CHEM":   {"description": "Electrochemistry, energy sources, corrosion, spectroscopy and engineering materials.",     "color": "amber", "credits": 3},
    "MODE":   {"description": "Matrices, eigenvalues, ordinary differential equations and Laplace transforms.",           "color": "blue",  "credits": 4},
    "PHY":    {"description": "Semiconductor devices, materials, modern optics, quantum computation and nanotechnology.", "color": "amber", "credits": 3},
    "PPS-PY": {"description": "Python programming, data structures, modules, NumPy/Pandas/Matplotlib.",                   "color": "sky",   "credits": 2},
    "ENG":    {"description": "Reading comprehension, vocabulary, grammar and technical writing.",                        "color": "green", "credits": 2},
}


def _load_syllabus() -> dict:
    """Load the pre-approved syllabus JSON. Returns {} if the ingest file is absent."""
    p = INGEST_DIR / "pdf3_syllabus.json"
    if not p.exists():
        logger.warning("Syllabus JSON not found at %s — first-year subjects will seed without units/topics.", p)
        return {}
    return json.loads(p.read_text())


# Short-code lookup used across ingestion. Matches the subject_code used in PYQ JSON.
SHORT_CODE_MAP = {
    "Differential Calculus and Vector Calculus": "DCVC",
    "Programming for Problem Solving using C":   "PPS-C",
    "Basic Electrical Engineering":              "BEE",
    "Engineering Chemistry":                     "CHEM",
    "Matrices and Ordinary Differential Equations": "MODE",
    "Engineering Physics":                       "PHY",
    "Programming for Problem Solving using Python": "PPS-PY",
    "English":                                   "ENG",
    "English (Basic English Language Skills)":   "ENG",
}

# Also map the PYQ JSON's own subject_code -> our canonical short code
PYQ_SUBJECT_CODE_ALIAS = {
    "DCVC": "DCVC",
    "PPS-C": "PPS-C",
    "BEE": "BEE",
    "CHEM": "CHEM",
    "MODE": "MODE",
    "PHYSICS": "PHY",
    "PPS-PY": "PPS-PY",
    "ENGLISH": "ENG",
}


# --- Approved external source registry (unchanged — kept for regression) ---
FIRST_YEAR_SUBJECT_SOURCES = {
    "DCVC": [
        {"name": "NPTEL — Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105123",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Mathematical concepts", "Derivations", "Worked examples", "Formula explanations", "Tutor explanations"]},
        {"name": "NPTEL — Advanced Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105035",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Mathematical concepts", "Derivations", "Formula explanations"]},
    ],
    "MODE": [
        {"name": "NPTEL — Engineering Mathematics", "url": "https://nptel.ac.in/courses/111105123",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Matrices", "ODEs", "Laplace transforms", "Worked examples", "Tutor explanations"]},
        {"name": "SWAYAM — NPTEL Mathematics Courses", "url": "https://swayam.gov.in/explorer?category=Mathematics",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Mathematical concepts", "Worked examples"]},
    ],
    "CHEM": [
        {"name": "NPTEL — Engineering Chemistry (IIT)", "url": "https://nptel.ac.in/courses/104101021",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Chemistry concepts", "Reactions", "Theory", "Explanations"]},
        {"name": "OpenStax — Chemistry", "url": "https://openstax.org/details/books/chemistry-2e",
         "provider": "OpenStax", "kind": "textbook", "trust_level": 2, "priority": "secondary",
         "use_for": ["Chemistry concepts", "Reactions", "Explanations"]},
    ],
    "BEE": [
        {"name": "NPTEL — Fundamentals of Electrical Engineering (IIT Kharagpur)",
         "url": "https://nptel.ac.in/courses/108105053",
         "provider": "IIT Kharagpur", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Circuit concepts", "DC/AC concepts", "Electrical machines", "Worked explanations"]},
        {"name": "SWAYAM — NPTEL Electrical Engineering", "url": "https://swayam.gov.in/explorer?category=Electrical%20Engineering",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Circuit concepts", "Electrical theory"]},
    ],
    "PPS-C": [
        {"name": "NPTEL — Problem Solving Through Programming in C (IIT Kharagpur)",
         "url": "https://nptel.ac.in/courses/106105171",
         "provider": "IIT Kharagpur", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["C concepts", "Algorithms", "Arrays", "Functions", "Pointers", "Recursion", "Structures", "Code explanations"]},
        {"name": "NPTEL — Introduction to Programming in C (IIT Kanpur)",
         "url": "https://nptel.ac.in/courses/106104128",
         "provider": "IIT Kanpur", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["C concepts", "Program flow", "Code explanations"]},
    ],
    "PPS-PY": [
        {"name": "NPTEL — Programming, Data Structures and Algorithms Using Python",
         "url": "https://nptel.ac.in/courses/106106145",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Python syntax", "Data structures", "Algorithms", "Problem solving", "Code explanations"]},
        {"name": "SWAYAM — NPTEL Python Courses", "url": "https://swayam.gov.in/explorer?searchText=python",
         "provider": "SWAYAM", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Python syntax", "Programming concepts"]},
    ],
    "PHY": [
        {"name": "NPTEL — Engineering Physics I (IIT Roorkee)", "url": "https://nptel.ac.in/courses/115107095",
         "provider": "IIT Roorkee", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Physics theory", "Derivations", "Concept explanations"]},
        {"name": "NPTEL — Engineering Physics I (IIT Guwahati)", "url": "https://nptel.ac.in/courses/115103108",
         "provider": "IIT Guwahati", "kind": "course", "trust_level": 2, "priority": "secondary",
         "use_for": ["Physics theory", "Derivations"]},
    ],
    "ENG": [
        {"name": "NPTEL — Technical English / Communication Skills",
         "url": "https://nptel.ac.in/courses/109106094",
         "provider": "NPTEL", "kind": "course", "trust_level": 2, "priority": "primary",
         "use_for": ["Grammar", "Communication", "Technical writing", "Reading comprehension"]},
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


async def _upsert_and_set(coll, key: dict, doc: dict, set_fields: dict) -> ObjectId:
    existing = await coll.find_one(key)
    if existing:
        await coll.update_one({"_id": existing["_id"]}, {"$set": set_fields})
        return existing["_id"]
    body = {**doc, **set_fields, "created_at": utc_now_iso()}
    res = await coll.insert_one(body)
    return res.inserted_id


async def ensure_indexes():
    db = get_db()
    # Drop legacy indexes that conflict with the new schema (idempotent).
    try:
        await db.programs.drop_index("department_id_1_code_1")
    except Exception:  # noqa: BLE001
        pass
    await db.users.create_index("email", unique=True)
    await db.universities.create_index("code", unique=True)
    await db.colleges.create_index([("university_id", 1), ("code", 1)], unique=True)
    await db.departments.create_index([("college_id", 1), ("code", 1)], unique=True)
    await db.programs.create_index("code", unique=True)
    await db.semesters.create_index([("program_id", 1), ("number", 1)], unique=True)
    await db.subjects.create_index("semester_id")
    await db.subjects.create_index([("semester_id", 1), ("code", 1)], unique=True)
    await db.units.create_index("subject_id")
    await db.units.create_index([("subject_id", 1), ("order", 1)], unique=True)
    await db.topics.create_index("unit_id")
    await db.topics.create_index("subject_id")
    await db.tutor_sessions.create_index("user_id")
    await db.tutor_messages.create_index("session_id")
    await db.continue_learning.create_index("user_id", unique=True)
    await db.subject_sources.create_index("subject_id")
    await db.subject_sources.create_index([("subject_id", 1), ("name", 1)], unique=True)

    # Ingestion / regime-aware collections
    await db.academic_years.create_index("label", unique=True)
    await db.syllabus_versions.create_index("code", unique=True)
    await db.source_documents.create_index([("filename", 1), ("kind", 1)], unique=True)
    await db.question_papers_v2.create_index("subject_id")
    await db.question_papers_v2.create_index("regime")
    await db.question_papers_v2.create_index("dedup_key", unique=True)
    await db.questions_v2.create_index("question_paper_id")
    await db.questions_v2.create_index("subject_id")
    await db.questions_v2.create_index("dedup_key", unique=True)
    await db.student_uploads.create_index("user_id")
    await db.prediction_runs.create_index("user_id")
    await db.tutor_sources.create_index("subject_id")


async def _cleanup_legacy_csd():
    """Remove legacy CSD dept + old dummy programs + related subjects/units/topics.
    Also drops replaced dept codes (CE→CIVIL, ME→MECHANICAL, IT dropped). Idempotent."""
    db = get_db()
    mrec = await db.colleges.find_one({"code": "MREC"})
    college_id = mrec["_id"] if mrec else None

    csd = await db.departments.find_one({"code": "CSD"})
    if csd:
        logger.info("Cleaning up legacy CSD department (id=%s)", csd["_id"])
        old_progs = await db.programs.find({"department_id": csd["_id"]}).to_list(20)
        for p in old_progs:
            old_sems = await db.semesters.find({"program_id": p["_id"]}).to_list(50)
            for s in old_sems:
                old_subs = await db.subjects.find({"semester_id": s["_id"]}).to_list(50)
                for sub in old_subs:
                    await db.units.delete_many({"subject_id": sub["_id"]})
                    await db.topics.delete_many({"subject_id": sub["_id"]})
                    await db.subject_sources.delete_many({"subject_id": sub["_id"]})
                await db.subjects.delete_many({"semester_id": s["_id"]})
            await db.semesters.delete_many({"program_id": p["_id"]})
            await db.programs.delete_one({"_id": p["_id"]})
        # Any users still referencing the CSD context — reset their context so they re-onboard.
        await db.users.update_many(
            {"context.department_id": str(csd["_id"])},
            {"$set": {"context": {}}},
        )
        await db.departments.delete_one({"_id": csd["_id"]})

    if college_id:
        # Drop legacy dept codes replaced in R25: CE→CIVIL, ME→MECHANICAL, IT dropped.
        await db.departments.delete_many({"college_id": college_id, "code": {"$in": ["CE", "ME", "IT"]}})

    # Legacy Pilot University / BSC-CS demo cleanup (pre-P-002).
    legacy_pu = await db.universities.find_one({"code": "PU"})
    if legacy_pu:
        legacy_cols = await db.colleges.find({"university_id": legacy_pu["_id"]}).to_list(20)
        for lc in legacy_cols:
            legacy_depts = await db.departments.find({"college_id": lc["_id"]}).to_list(20)
            for ld in legacy_depts:
                legacy_progs = await db.programs.find({"department_id": ld["_id"]}).to_list(20)
                for lp in legacy_progs:
                    legacy_sems = await db.semesters.find({"program_id": lp["_id"]}).to_list(20)
                    for ls in legacy_sems:
                        legacy_subs = await db.subjects.find({"semester_id": ls["_id"]}).to_list(50)
                        for lsub in legacy_subs:
                            await db.units.delete_many({"subject_id": lsub["_id"]})
                            await db.topics.delete_many({"subject_id": lsub["_id"]})
                            await db.subject_sources.delete_many({"subject_id": lsub["_id"]})
                        await db.subjects.delete_many({"semester_id": ls["_id"]})
                    await db.semesters.delete_many({"program_id": lp["_id"]})
                    await db.programs.delete_one({"_id": lp["_id"]})
                await db.departments.delete_one({"_id": ld["_id"]})
            await db.colleges.delete_one({"_id": lc["_id"]})
        # Reset any user contexts still pointing to PU
        await db.users.update_many(
            {"context.university_id": str(legacy_pu["_id"])},
            {"$set": {"context": {}}},
        )
        await db.universities.delete_one({"_id": legacy_pu["_id"]})

    # Orphan cleanup: any subjects/units/topics whose parent no longer exists
    # (e.g., legacy CS 201 / CS 205 / CS 210 from earlier CSD Sem-5 demo).
    all_semester_ids = {s["_id"] async for s in db.semesters.find({}, {"_id": 1})}
    orphan_subjects = await db.subjects.find(
        {"semester_id": {"$nin": list(all_semester_ids)}}, {"_id": 1}
    ).to_list(500)
    orphan_ids = [o["_id"] for o in orphan_subjects]
    if orphan_ids:
        logger.info("Cleaning up %d orphan subjects", len(orphan_ids))
        await db.units.delete_many({"subject_id": {"$in": orphan_ids}})
        await db.topics.delete_many({"subject_id": {"$in": orphan_ids}})
        await db.subject_sources.delete_many({"subject_id": {"$in": orphan_ids}})
        await db.subjects.delete_many({"_id": {"$in": orphan_ids}})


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
        updates = {"role": "admin"}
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
    """OU → Matrusri → 7 branches (share one first-year program) → 2 sems → 8 subjects → 40 units → topics."""
    db = get_db()

    # Legacy Pilot University is fully retired — cleanup only, no re-seed.
    uni_id = await _upsert(db.universities, {"code": UNIVERSITY["code"]}, dict(UNIVERSITY))
    col_id = await _upsert(
        db.colleges,
        {"university_id": uni_id, "code": COLLEGE["code"]},
        {"university_id": uni_id, **COLLEGE},
    )

    # 1) Clean up legacy CSD from any previous seed.
    await _cleanup_legacy_csd()

    # 2) Create the ONE shared first-year program (department_id = None).
    prog_id = await _upsert_and_set(
        db.programs,
        {"code": SHARED_PROGRAM["code"]},
        {"code": SHARED_PROGRAM["code"]},
        {
            "name": SHARED_PROGRAM["name"],
            "degree": SHARED_PROGRAM["degree"],
            "is_shared": True,
        },
    )

    # 3) Create/upsert 7 branch departments, each pointing to the shared program.
    dept_ids: dict[str, ObjectId] = {}
    for d in DEPARTMENTS:
        dept_ids[d["code"]] = await _upsert_and_set(
            db.departments,
            {"college_id": col_id, "code": d["code"]},
            {"college_id": col_id, "code": d["code"]},
            {"name": d["name"], "is_pilot": True, "shared_program_id": prog_id},
        )

    # 4) Two shared semesters under the shared program.
    semester_ids: dict[int, ObjectId] = {}
    for n in (1, 2):
        semester_ids[n] = await _upsert(
            db.semesters,
            {"program_id": prog_id, "number": n},
            {"program_id": prog_id, "name": f"Semester {n}", "number": n},
        )

    # 5) Syllabus / academic year.
    for ay in ACADEMIC_YEARS:
        await _upsert(db.academic_years, {"label": ay["label"]}, ay)
    syl_id = await _upsert(db.syllabus_versions, {"code": SYLLABUS_VERSION["code"]},
                           {**SYLLABUS_VERSION, "college_id": col_id})

    # 6) Seed 8 subjects (+ 5 units + topics each) from the parsed syllabus JSON.
    syllabus = _load_syllabus()
    subject_ids: dict[str, ObjectId] = {}
    if syllabus:
        for s in syllabus.get("subjects", []):
            short = s.get("short_code")
            if short not in SUBJECT_META:
                continue
            sem_num = int(s.get("semester", 1))
            meta = SUBJECT_META[short]
            subj_id = await _upsert_and_set(
                db.subjects,
                {"semester_id": semester_ids[sem_num], "code": s["code"]},
                {"semester_id": semester_ids[sem_num], "code": s["code"]},
                {
                    "name": s["name"],
                    "short_code": short,
                    "description": meta["description"],
                    "color": meta["color"],
                    "credits": meta.get("credits"),
                    "syllabus_version_id": syl_id,
                },
            )
            subject_ids[short] = subj_id

            # Units
            for i, unit_title in enumerate(s.get("units", []), start=1):
                unit_id = await _upsert_and_set(
                    db.units,
                    {"subject_id": subj_id, "order": i},
                    {"subject_id": subj_id, "order": i},
                    {"name": unit_title, "description": None},
                )
                # Each unit gets one placeholder topic so Tutor + navigation work
                # until the fine-grained topic pass is done.
                topic_name = unit_title.strip().rstrip(".")[:120]
                await _upsert(
                    db.topics,
                    {"unit_id": unit_id, "name": topic_name},
                    {"unit_id": unit_id, "subject_id": subj_id, "name": topic_name,
                     "importance": "core", "estimated_minutes": 25,
                     "description": f"Auto-generated from syllabus unit: {unit_title}"},
                )

    # 7) Source registry (idempotent).
    for short, sources in FIRST_YEAR_SUBJECT_SOURCES.items():
        subj_id = subject_ids.get(short)
        if not subj_id:
            continue
        for src in sources:
            await _upsert_and_set(
                db.subject_sources,
                {"subject_id": subj_id, "name": src["name"]},
                {"subject_id": subj_id, "name": src["name"]},
                {
                    "url": src.get("url"),
                    "provider": src.get("provider"),
                    "kind": src.get("kind"),
                    "trust_level": src.get("trust_level", 2),
                    "priority": src.get("priority", "primary"),
                    "use_for": src.get("use_for", []),
                    "active": True,
                },
            )

    admin_id = await seed_admin()

    return {
        "university_id": str(uni_id),
        "college_id": str(col_id),
        "shared_program_id": str(prog_id),
        "syllabus_version_id": str(syl_id),
        "branches": list(dept_ids.keys()),
        "subjects_seeded": list(subject_ids.keys()),
        "admin_seeded": bool(admin_id),
    }
