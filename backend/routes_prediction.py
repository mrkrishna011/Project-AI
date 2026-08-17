"""Prediction API routes — exposes the regime-aware AI paper prediction engine."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth_utils import get_current_user
from db import get_db, utc_now_iso
from models import User
from prediction import DEFAULT_REGIME_WEIGHTS, generate_prediction

router = APIRouter(prefix="/prediction", tags=["prediction"])


class PredictRequest(BaseModel):
    subject_id: str
    mode: str = Field(default="historical")  # historical | enhanced (deferred)
    generate_candidates: bool = True
    regime_weights: Optional[dict] = None
    weights: Optional[dict] = None


@router.get("/subjects")
async def list_predictable_subjects(user: User = Depends(get_current_user)):
    """Return subjects for the student's context with ingested paper stats."""
    db = get_db()
    ctx = user.context
    if not ctx or not ctx.semester_id:
        raise HTTPException(status_code=400, detail="Onboarding required")
    subjects = await db.subjects.find({"semester_id": ObjectId(ctx.semester_id)}).sort("order", 1).to_list(50)
    out = []
    for s in subjects:
        papers = await db.question_papers_v2.count_documents({"subject_id": s["_id"]})
        questions = await db.questions_v2.count_documents({"subject_id": s["_id"]})
        mapped = await db.questions_v2.count_documents({
            "subject_id": s["_id"],
            "mapping_status": {"$in": ["VERIFIED", "AI_SUGGESTED"]},
        })
        out.append({
            "id": str(s["_id"]),
            "name": s.get("name"),
            "code": s.get("code"),
            "short_code": s.get("short_code"),
            "papers": papers,
            "questions": questions,
            "mapped_questions": mapped,
            "ready": papers > 0,
        })
    return {"subjects": out}


@router.post("/generate")
async def generate(req: PredictRequest, user: User = Depends(get_current_user)):
    if not ObjectId.is_valid(req.subject_id):
        raise HTTPException(status_code=400, detail="Invalid subject_id")
    try:
        result = await generate_prediction(
            req.subject_id,
            mode=req.mode,
            regime_weights=req.regime_weights,
            weights=req.weights,
            generate_candidates=req.generate_candidates,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    db = get_db()
    run_doc = {
        "user_id": ObjectId(user.id),
        "subject_id": ObjectId(req.subject_id),
        "mode": req.mode,
        "regime_weights": result.get("regime_weights"),
        "component_weights": result.get("component_weights"),
        "totals": result.get("totals"),
        "rankings_summary": [
            {
                "unit_id": r["unit_id"],
                "unit_name": r["unit_name"],
                "priority": r.get("priority"),
                "score": r["score"],
            }
            for r in result.get("rankings", [])
        ],
        "created_at": utc_now_iso(),
    }
    res = await db.prediction_runs.insert_one(run_doc)
    result["run_id"] = str(res.inserted_id)
    return result


@router.get("/runs")
async def list_runs(subject_id: Optional[str] = None, user: User = Depends(get_current_user)):
    db = get_db()
    q = {"user_id": ObjectId(user.id)}
    if subject_id and ObjectId.is_valid(subject_id):
        q["subject_id"] = ObjectId(subject_id)
    cur = db.prediction_runs.find(q).sort("created_at", -1).limit(20)
    out = []
    async for r in cur:
        out.append({
            "id": str(r["_id"]),
            "subject_id": str(r["subject_id"]),
            "mode": r.get("mode"),
            "totals": r.get("totals"),
            "created_at": r.get("created_at"),
        })
    return {"runs": out}
