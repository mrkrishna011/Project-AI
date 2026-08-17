"""AI Paper Prediction engine — regime-aware, evidence-based, LLM-augmented.

Inputs available today (P-005):
  - subjects, units, topics (from R25 syllabus)
  - question_papers_v2 (49 papers with regime + year + question_count per paper)
  - questions_v2 (deep text — will be populated in Batch 2; engine gracefully degrades)

Scoring model (per unit within a subject):
  freq_score        = normalized_question_count_falling_in_unit  (via question mapping when available, else paper-level proxy)
  recency_score     = exponential decay by (current_year - paper_year), half-life 3 years
  regime_score      = configurable weights (default: Matrusri Autonomous 0.70, OU 0.30)
  syllabus_score    = 1.0 (fixed — every seeded unit is on the current syllabus)
  final_score       = 0.45 * freq + 0.25 * recency + 0.20 * regime + 0.10 * syllabus

Bucketing: top 30% → HIGH, next 40% → MEDIUM, remaining → LOW.

Every ranked unit carries an evidence trail (paper ids + years + regime + observed frequency).

LLM candidate question generation: 2-3 exam-style questions per HIGH unit, grounded in
the unit's syllabus text + representative historical question texts (when available).
"""
from __future__ import annotations

import logging
import math
import os
from datetime import datetime
from typing import Any, Optional

from bson import ObjectId

from db import get_db

logger = logging.getLogger(__name__)

DEFAULT_WEIGHTS = {
    "freq": 0.45,
    "recency": 0.25,
    "regime": 0.20,
    "syllabus": 0.10,
}
DEFAULT_REGIME_WEIGHTS = {"Matrusri Autonomous": 0.70, "Osmania University affiliated": 0.30}
RECENCY_HALFLIFE_YEARS = 3
HIGH_CUT = 0.70   # top 30% -> HIGH
MEDIUM_CUT = 0.30 # top 30-70% -> MEDIUM


def _recency(paper_year: Optional[int], now_year: int) -> float:
    if not paper_year:
        return 0.0
    age = max(0, now_year - int(paper_year))
    return 0.5 ** (age / RECENCY_HALFLIFE_YEARS)


async def _load_papers_for_subject(db, subject_id: ObjectId) -> list[dict]:
    return await db.question_papers_v2.find({"subject_id": subject_id}).to_list(500)


async def _load_units_with_topics(db, subject_id: ObjectId) -> list[dict]:
    units = await db.units.find({"subject_id": subject_id}).sort("order", 1).to_list(50)
    out = []
    for u in units:
        topics = await db.topics.find({"unit_id": u["_id"]}).to_list(50)
        out.append({**u, "topics": topics})
    return out


async def _load_questions_for_papers(db, paper_ids: list[ObjectId]) -> list[dict]:
    if not paper_ids:
        return []
    return await db.questions_v2.find({"question_paper_id": {"$in": paper_ids}}).to_list(5000)


def _score_unit(
    unit: dict,
    subject_paper_map: dict[str, dict],
    questions_by_unit: dict[str, list[dict]],
    weights: dict,
    regime_weights: dict,
    now_year: int,
) -> dict:
    """Returns dict with final score components + evidence."""
    unit_id_s = str(unit["_id"])
    unit_questions = questions_by_unit.get(unit_id_s, [])

    # freq: fraction of total questions falling in this unit; if no mapped questions,
    # fall back to paper-count proxy (every paper equally weighted across all units).
    if unit_questions:
        total_qs = sum(len(v) for v in questions_by_unit.values()) or 1
        freq_raw = len(unit_questions) / total_qs
    else:
        # Proxy: assume the unit's fair share of papers is 1/num_units, and papers themselves
        # contribute evidence at their question_count. Normalize across all subject units.
        num_units = max(1, len(subject_paper_map.get("_units_ranked", [])) or 5)
        total_paper_qs = sum(p.get("question_count", 0) for p in subject_paper_map.get("_papers", []))
        freq_raw = (total_paper_qs / num_units) / max(1, total_paper_qs)

    # recency + regime: aggregate over the papers that contribute questions to this unit
    contributing_papers = []
    if unit_questions:
        pid_set = {q["question_paper_id"] for q in unit_questions}
        contributing_papers = [p for p in subject_paper_map["_papers"] if p["_id"] in pid_set]
    else:
        contributing_papers = subject_paper_map["_papers"]

    if contributing_papers:
        recency_raw = sum(_recency(p.get("year"), now_year) for p in contributing_papers) / len(contributing_papers)
        regime_raw = sum(regime_weights.get(p.get("regime"), 0.1) for p in contributing_papers) / len(contributing_papers)
    else:
        recency_raw = 0.0
        regime_raw = 0.5

    syllabus_raw = 1.0  # every unit lives on the current syllabus

    final = (
        weights["freq"] * freq_raw
        + weights["recency"] * recency_raw
        + weights["regime"] * regime_raw
        + weights["syllabus"] * syllabus_raw
    )

    # Build evidence trail
    ou_count = sum(1 for p in contributing_papers if p.get("regime") == "Osmania University affiliated")
    aut_count = sum(1 for p in contributing_papers if p.get("regime") == "Matrusri Autonomous")
    years = sorted({p.get("year") for p in contributing_papers if p.get("year")})

    return {
        "unit_id": unit_id_s,
        "unit_name": unit.get("name"),
        "unit_order": unit.get("order"),
        "topics": [{"id": str(t["_id"]), "name": t.get("name")} for t in unit.get("topics", [])],
        "score": round(final, 4),
        "components": {
            "frequency": round(freq_raw, 4),
            "recency": round(recency_raw, 4),
            "regime": round(regime_raw, 4),
            "syllabus": syllabus_raw,
        },
        "evidence": {
            "mapped_question_count": len(unit_questions),
            "contributing_paper_count": len(contributing_papers),
            "OU_affiliated_papers": ou_count,
            "Autonomous_papers": aut_count,
            "years_covered": years,
            "sample_paper_ids": [str(p["_id"]) for p in contributing_papers[:5]],
        },
    }


def _bucket(rankings: list[dict]) -> list[dict]:
    if not rankings:
        return []
    scores = sorted([r["score"] for r in rankings], reverse=True)
    n = len(scores)
    high_threshold = scores[max(0, int(n * (1 - HIGH_CUT)) - 1)] if n else 0.0
    med_threshold = scores[max(0, int(n * (1 - MEDIUM_CUT)) - 1)] if n else 0.0
    for r in rankings:
        if r["score"] >= high_threshold:
            r["priority"] = "HIGH"
        elif r["score"] >= med_threshold:
            r["priority"] = "MEDIUM"
        else:
            r["priority"] = "LOW"
    return rankings


async def _generate_candidate_questions_llm(
    subject_name: str,
    unit_name: str,
    unit_topics: list[str],
    historical_samples: list[str],
) -> list[str]:
    """Ask the LLM for 2-3 exam-style candidate questions grounded in unit + PYQ patterns.
    Gracefully returns [] if LLM key missing or call fails.
    """
    api_key = os.environ.get("LLM_API_KEY") or os.environ.get("EMERGENT_LLM_KEY")
    if not api_key:
        return []
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage  # type: ignore
    except Exception:
        return []
    try:
        model_provider = os.environ.get("LLM_MODEL_PROVIDER", "openai")
        model_name = os.environ.get("LLM_MODEL_NAME", "gpt-5.4")
        chat = LlmChat(
            api_key=api_key,
            session_id=f"predict-{subject_name}-{unit_name}",
            system_message=(
                "You are an exam question generator for Indian BTech first-year engineering students. "
                "Generate 3 concise, exam-style candidate questions grounded strictly in the given unit "
                "syllabus and the historical question patterns provided. Do NOT invent questions on topics "
                "outside the given unit syllabus. Do NOT claim these will appear in an actual exam."
            ),
        ).with_model(model_provider, model_name).with_params(max_tokens=600)

        user = UserMessage(
            text=(
                f"Subject: {subject_name}\n"
                f"Unit: {unit_name}\n"
                f"Unit topics: {'; '.join(unit_topics[:8]) or unit_name}\n"
                f"Historical question samples (for pattern reference only):\n"
                + "\n".join(f"- {s}" for s in historical_samples[:6])
                + "\n\nGenerate exactly 3 exam-style candidate questions. "
                "Format: return only the 3 questions, one per line, prefixed by 'Q1:', 'Q2:', 'Q3:'. "
                "No preamble, no closing text."
            )
        )
        resp = await chat.send_message(user)
        text = resp if isinstance(resp, str) else getattr(resp, "content", str(resp))
        lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
        # Keep only lines that look like questions
        out = []
        for l in lines:
            if l.lower().startswith(("q1:", "q2:", "q3:", "1.", "2.", "3.", "- ")):
                q = l.split(":", 1)[-1].strip() if ":" in l[:5] else l.lstrip("-0123456789. ").strip()
                if q:
                    out.append(q)
            if len(out) >= 3:
                break
        return out[:3]
    except Exception as e:  # noqa: BLE001
        logger.warning("LLM candidate generation failed: %s", e)
        return []


async def generate_prediction(
    subject_id: str,
    *,
    mode: str = "historical",
    include_student_docs: bool = False,
    regime_weights: Optional[dict] = None,
    weights: Optional[dict] = None,
    generate_candidates: bool = True,
) -> dict:
    """Main entry — returns HIGH/MEDIUM/LOW ranked units with evidence + candidates."""
    db = get_db()
    sid = ObjectId(subject_id)
    subject = await db.subjects.find_one({"_id": sid})
    if not subject:
        raise ValueError("Subject not found")

    weights = weights or DEFAULT_WEIGHTS
    regime_weights = regime_weights or DEFAULT_REGIME_WEIGHTS
    now_year = datetime.utcnow().year

    papers = await _load_papers_for_subject(db, sid)
    units = await _load_units_with_topics(db, sid)

    # Load per-unit questions (may be empty until deep ingestion in Batch 2)
    paper_ids = [p["_id"] for p in papers]
    questions = await _load_questions_for_papers(db, paper_ids)
    questions_by_unit: dict[str, list[dict]] = {}
    for q in questions:
        if q.get("unit_id"):
            questions_by_unit.setdefault(str(q["unit_id"]), []).append(q)

    subject_paper_map = {
        "_papers": papers,
        "_units_ranked": units,
    }

    rankings = [
        _score_unit(u, subject_paper_map, questions_by_unit, weights, regime_weights, now_year)
        for u in units
    ]
    rankings.sort(key=lambda r: r["score"], reverse=True)
    rankings = _bucket(rankings)

    # Candidate question generation only for HIGH-priority units (bounded cost)
    if generate_candidates:
        for r in rankings:
            if r["priority"] != "HIGH":
                r["candidate_questions"] = []
                continue
            unit_qs = questions_by_unit.get(r["unit_id"], [])
            samples = [q.get("original_text", "")[:180] for q in unit_qs[:6]] or [
                t["name"] for t in r["topics"][:4]
            ]
            r["candidate_questions"] = await _generate_candidate_questions_llm(
                subject.get("name", ""),
                r["unit_name"],
                [t["name"] for t in r["topics"]],
                samples,
            )
    else:
        for r in rankings:
            r["candidate_questions"] = []

    return {
        "subject": {"id": str(subject["_id"]), "name": subject.get("name"), "code": subject.get("code")},
        "mode": mode,
        "regime_weights": regime_weights,
        "component_weights": weights,
        "generated_at": datetime.utcnow().isoformat(),
        "disclaimer": (
            "AI-generated evidence-based study recommendations, not a guarantee of the actual "
            "future examination paper. External sources cannot introduce out-of-syllabus topics."
        ),
        "totals": {
            "papers_analyzed": len(papers),
            "mapped_questions_available": len(questions),
            "units_ranked": len(rankings),
        },
        "rankings": rankings,
    }
