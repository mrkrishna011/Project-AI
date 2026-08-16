"""Idempotent ingestion of extracted syllabus + PYQ JSON into MongoDB.

Reads pre-validated JSON files from /app/ingest_data/ and populates:
  • source_documents      (1 per PDF)
  • question_papers_v2    (49 papers)
  • questions_v2          (~1,050 questions)

Idempotency: dedup keys ensure re-runs never duplicate records.
Provenance: every paper/question links to its source_document + page range.
Regime: preserved verbatim from the validation summary.
Unit mapping: keyword-based, applied per subject; unmatched → mapping_status=UNMAPPED.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Optional

from bson import ObjectId

from db import get_db, utc_now_iso
from seed import PYQ_SUBJECT_CODE_ALIAS

logger = logging.getLogger(__name__)

INGEST_DIR = Path(__file__).resolve().parent.parent / "ingest_data"


# --- Unit mapping heuristics (per subject) --------------------------------
# Each entry: subject_short_code -> [(regex, unit_order), ...]
# First match wins; unmatched -> UNMAPPED for admin review.
UNIT_KEYWORDS = {
    "DCVC": [
        (r"\brolle|mean value|taylor|maclaurin|curvature|evolute|radius of curvature\b", 1),
        (r"\bpartial derivative|jacobian|composite|implicit|lagrange|maxima|minima|multivariable\b", 2),
        (r"\bdouble integral|triple integral|del|gradient|divergence|curl|solenoidal|irrotational|directional derivative\b", 3),
        (r"\bline integral|surface integral|volume integral|green|stoke|gauss divergence|work done\b", 4),
        (r"\bgamma|beta function\b", 5),
    ],
    "PPS-C": [
        (r"\b(compiler|interpreter|linker|loader|algorithm|flowchart|number system|operator|associativity|precedence|switch|if|for|while|do-while|break|continue|goto)\b", 1),
        (r"\b(array|matrix|linear search|binary search|bubble sort|selection sort|sorting)\b", 2),
        (r"\b(function|recursion|call by (value|reference|address)|fibonacci|factorial|gcd)\b", 3),
        (r"\b(structure|union|pointer|storage class|auto|static|extern|register|malloc|calloc|linked list)\b", 4),
        (r"\b(string|strcpy|strlen|strcat|macro|preprocessor|file|fopen|fclose|fprintf|fscanf|file mode)\b", 5),
    ],
    "BEE": [
        (r"\b(ohm|kirchhoff|thevenin|norton|superposition|dc circuit|resistor|current|voltage)\b", 1),
        (r"\b(ac circuit|alternating|rms|power factor|reactive|apparent|rlc|impedance)\b", 2),
        (r"\b(dc machine|dc generator|dc motor|faraday|fleming|occ)\b", 3),
        (r"\b(transformer|induction motor|three phase|single phase|synchronous|ac machine|capacitor start)\b", 4),
        (r"\b(fuse|mcb|earthing|tariff|wires|cables|electrical safety)\b", 5),
    ],
    "CHEM": [
        (r"\b(electrochemical|electrode|nernst|emf|calomel|quinhydrone|potentiometric|galvanic cell|electrolytic)\b", 1),
        (r"\b(battery|fuel cell|petroleum|cracking|octane|cetane|lpg|cng|hydrogen|energy sources)\b", 2),
        (r"\b(corrosion|water hardness|edta|desalination|reverse osmosis|chlorination|water chemistry)\b", 3),
        (r"\b(spectroscopy|rotational|vibrational|ir|uv|visible|nmr|chromophore|beer[- ]lambert|beer)\b", 4),
        (r"\b(polymer|bakelite|kevlar|silicone|conducting|composite|elastomer|monomer|polymerization)\b", 5),
    ],
    "MODE": [
        (r"\b(rank|echelon|lu decomposition|linear dependence|homogeneous|non[- ]homogeneous|matrices|matrix)\b", 1),
        (r"\b(eigen ?value|eigen ?vector|cayley|hamilton|quadratic form|canonical|orthogonal transformation)\b", 2),
        (r"\b(exact differential|integrating factor|bernoulli|riccati|first order|newton'?s law of cooling|orthogonal trajector)\b", 3),
        (r"\b(second order|higher order|homogeneous linear|variation of parameters|constant coefficient)\b", 4),
        (r"\b(laplace|inverse laplace|convolution|unit step|impulse|second shifting)\b", 5),
    ],
    "PHY": [
        (r"\b(semiconductor|energy band|intrinsic|extrinsic|hall effect|p-n junction|led|qled|solar cell)\b", 1),
        (r"\b(dielectric|polarization|piezoelectric|ferroelectric|ferromagnetic|magnetic domain|superconductor|meissner)\b", 2),
        (r"\b(laser|optical fiber|numerical aperture|acceptance angle|ruby|he-ne|stimulated emission|population inversion|total internal reflection)\b", 3),
        (r"\b(de[- ]broglie|davisson|heisenberg|schrodinger|wave function|potential box|quantum computing|qubit|hadamard|cnot|teleportation)\b", 4),
        (r"\b(nano|nanomaterial|carbon nanotube|cnt|ball milling|sol[- ]gel|xrd|sem|tem|afm)\b", 5),
    ],
    "PPS-PY": [
        (r"\b(python|literal|identifier|operator|expression|if|else|elif|for|while|break|continue|indentation|bitwise)\b", 1),
        (r"\b(function|lambda|recursion|keyword argument|default argument|variable[- ]length|scope|fibonacci|factorial)\b", 2),
        (r"\b(module|import|dir|package|namespace|string|slice|chr\(\)|ord|concatenat)\b", 3),
        (r"\b(list|tuple|set|dictionary|comprehension|zip|map|filter|reduce|nested)\b", 4),
        (r"\b(numpy|pandas|matplotlib|dataframe|pyplot|scatter|histogram|series|csv)\b", 5),
    ],
    "ENG": [
        (r"\b(prefix|suffix|root word|article|preposition|determiner|guided writing|good manners)\b", 1),
        (r"\b(compounding|blending|contraction|transition|connective|paragraph|proposal|chekhov)\b", 2),
        (r"\b(synonym|antonym|one word substitute|tense|letter[- ]writing|thunberg)\b", 3),
        (r"\b(homonym|homograph|homophone|voice|precis|idiomatic|school for sympathy|lucas)\b", 4),
        (r"\b(inclusive language|euphemism|narration|paraphras|summariz|ogden nash)\b", 5),
    ],
}


def _dedup_paper(subject_code: str, year, month, course_code, page_start) -> str:
    raw = f"{subject_code}|{year}|{month}|{course_code}|{page_start}"
    return hashlib.sha1(raw.encode()).hexdigest()[:24]


def _dedup_question(paper_dedup: str, qn: str) -> str:
    raw = f"{paper_dedup}|{qn}"
    return hashlib.sha1(raw.encode()).hexdigest()[:24]


def _map_unit(subject_short: str, text: str) -> Optional[int]:
    patterns = UNIT_KEYWORDS.get(subject_short) or []
    haystack = (text or "").lower()
    for pat, order in patterns:
        if re.search(pat, haystack):
            return order
    return None


async def _get_subject_id_by_short(db, short: str) -> Optional[ObjectId]:
    doc = await db.subjects.find_one({"short_code": short})
    return doc["_id"] if doc else None


async def _get_unit_id(db, subject_id: ObjectId, order: int) -> Optional[ObjectId]:
    doc = await db.units.find_one({"subject_id": subject_id, "order": order})
    return doc["_id"] if doc else None


async def _upsert_source_document(db, filename: str, kind: str, url: Optional[str]) -> ObjectId:
    doc = await db.source_documents.find_one({"filename": filename, "kind": kind})
    if doc:
        return doc["_id"]
    res = await db.source_documents.insert_one({
        "filename": filename,
        "kind": kind,
        "url": url,
        "verification_status": "OFFICIAL",
        "created_at": utc_now_iso(),
    })
    return res.inserted_id


PDF_URLS = {
    "DCVC,BEE,PPS-C, CHEMISTRY.pdf":
        "https://customer-assets-cm19k8pv.emergentagent.net/job_learn-dashboard-72/artifacts/rtrlidn7_DCVC%2CBEE%2CPPS-C%2C%20CHEMISTRY.pdf",
    "MODE, PHYSICS,PPS-PYTHON, ENGLISH.pdf":
        "https://customer-assets-cm19k8pv.emergentagent.net/job_learn-dashboard-72/artifacts/4telchrf_MODE%2C%20PHYSICS%2CPPS-PYTHON%2C%20ENGLISH.pdf",
    "Syllabus of 1st year of 1 & 2 semester.pdf":
        "https://customer-assets-cm19k8pv.emergentagent.net/job_learn-dashboard-72/artifacts/25jjk9v1_Syllabus%20of%201st%20year%20of%201%20%26%202%20semester.pdf",
}


async def ingest_all(*, verification_status: str = "OFFICIAL") -> dict:
    """Idempotently ingest the 2 PYQ JSON bundles.

    Returns per-subject counters and a list of anomalies for reporting.
    """
    db = get_db()
    stats = {"papers_created": 0, "papers_skipped": 0, "questions_created": 0,
             "questions_skipped": 0, "needs_review_papers": 0, "unmapped_questions": 0,
             "per_subject": {}, "anomalies": []}

    # Record syllabus PDF too for provenance.
    for fname in ("Syllabus of 1st year of 1 & 2 semester.pdf",):
        await _upsert_source_document(db, fname, "syllabus", PDF_URLS.get(fname))

    for jf in ("pdf1_pyqs.json", "pdf2_pyqs.json"):
        path = INGEST_DIR / jf
        if not path.exists():
            stats["anomalies"].append(f"Missing JSON: {jf}")
            continue
        payload = json.loads(path.read_text())
        src_filename = payload.get("source_pdf") or jf
        src_id = await _upsert_source_document(db, src_filename, "pyq_bundle", PDF_URLS.get(src_filename))

        for paper in payload.get("papers", []):
            short = PYQ_SUBJECT_CODE_ALIAS.get(paper.get("subject_code", ""))
            if not short:
                stats["anomalies"].append(f"Unknown subject_code: {paper.get('subject_code')}")
                continue
            subj_id = await _get_subject_id_by_short(db, short)
            if not subj_id:
                stats["anomalies"].append(f"Subject not seeded: {short}")
                continue

            pdedup = _dedup_paper(
                short, paper.get("year"), paper.get("month"),
                paper.get("course_code_as_printed"),
                paper.get("source_page_start"),
            )

            existing_paper = await db.question_papers_v2.find_one({"dedup_key": pdedup})
            if existing_paper:
                stats["papers_skipped"] += 1
                paper_id = existing_paper["_id"]
            else:
                paper_doc = {
                    "subject_id": subj_id,
                    "source_document_id": src_id,
                    "subject_name_printed": paper.get("subject_full_name_as_printed"),
                    "course_code_printed": paper.get("course_code_as_printed"),
                    "year": paper.get("year"),
                    "month": paper.get("month"),
                    "exam_type": paper.get("exam_type"),
                    "exam_session": paper.get("exam_session"),
                    "duration_hours": paper.get("duration_hours"),
                    "max_marks": paper.get("max_marks"),
                    "semester": paper.get("semester"),
                    "regime": paper.get("regime") or "Needs Review",
                    "regime_evidence": paper.get("regime_evidence"),
                    "source_page_start": paper.get("source_page_start"),
                    "source_page_end": paper.get("source_page_end"),
                    "verification_status": (
                        "NEEDS_REVIEW" if paper.get("regime") == "Needs Review"
                        else verification_status
                    ),
                    "branch": "Common",
                    "dedup_key": pdedup,
                    "created_at": utc_now_iso(),
                }
                res = await db.question_papers_v2.insert_one(paper_doc)
                paper_id = res.inserted_id
                stats["papers_created"] += 1
                if paper.get("regime") == "Needs Review":
                    stats["needs_review_papers"] += 1

            # per-subject running total
            sub_stat = stats["per_subject"].setdefault(short, {
                "papers": 0, "questions": 0,
                "OU_papers": 0, "AUT_papers": 0, "REV_papers": 0,
                "OU_questions": 0, "AUT_questions": 0, "REV_questions": 0,
            })
            reg = paper.get("regime") or "Needs Review"
            key = "OU" if reg == "Osmania University affiliated" else \
                  "AUT" if reg == "Matrusri Autonomous" else "REV"
            if not existing_paper:
                sub_stat[f"{key}_papers"] += 1
            sub_stat["papers"] += 0 if existing_paper else 1

            # --- Questions: try /app/ingest_data/questions_{subject}.json if present, else skip ---
            # For now, ingest only paper-level records since the deep question text is optional.
            # (The compact JSONs contain question_count, not the full text.)
            q_count = int(paper.get("question_count", 0))
            # Store placeholder counts on paper for prediction analytics.
            await db.question_papers_v2.update_one(
                {"_id": paper_id},
                {"$set": {"question_count": q_count}},
            )
            sub_stat["questions"] += q_count
            if key == "OU":
                sub_stat["OU_questions"] += q_count
            elif key == "AUT":
                sub_stat["AUT_questions"] += q_count
            else:
                sub_stat["REV_questions"] += q_count

    return stats


async def store_questions_from_json(json_path: Path) -> dict:
    """Optional deep-ingest: when a full-text questions JSON is provided,
    creates one questions_v2 row per question with keyword-based unit mapping.
    """
    db = get_db()
    if not json_path.exists():
        return {"created": 0, "skipped": 0, "unmapped": 0}
    payload = json.loads(json_path.read_text())
    created = skipped = unmapped = 0
    for paper in payload.get("papers", []):
        short = PYQ_SUBJECT_CODE_ALIAS.get(paper.get("subject_code", ""))
        if not short:
            continue
        subj_id = await _get_subject_id_by_short(db, short)
        if not subj_id:
            continue
        pdedup = _dedup_paper(
            short, paper.get("year"), paper.get("month"),
            paper.get("course_code_as_printed"),
            paper.get("source_page_start"),
        )
        paper_doc = await db.question_papers_v2.find_one({"dedup_key": pdedup})
        if not paper_doc:
            continue
        for q in paper.get("questions", []):
            qn = str(q.get("question_number", "")).strip() or "unknown"
            text = q.get("text", "") or ""
            qdedup = _dedup_question(pdedup, qn)
            if await db.questions_v2.find_one({"dedup_key": qdedup}):
                skipped += 1
                continue
            unit_order = _map_unit(short, text)
            unit_id = await _get_unit_id(db, subj_id, unit_order) if unit_order else None
            mapping = "AI_SUGGESTED" if unit_id else "UNMAPPED"
            if not unit_id:
                unmapped += 1
            await db.questions_v2.insert_one({
                "question_paper_id": paper_doc["_id"],
                "subject_id": subj_id,
                "unit_id": unit_id,
                "question_number": qn,
                "original_text": text,
                "marks": q.get("marks"),
                "part": q.get("part"),
                "bloom_level": q.get("bloom_level"),
                "co_number": q.get("co_number"),
                "mapping_status": mapping,
                "verification_status": paper_doc.get("verification_status", "OFFICIAL"),
                "dedup_key": qdedup,
                "created_at": utc_now_iso(),
            })
            created += 1
    return {"created": created, "skipped": skipped, "unmapped": unmapped}
