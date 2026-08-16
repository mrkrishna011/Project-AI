"""Continue Learning route — student-specific pointer to the last active session."""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends

from auth_utils import get_current_user
from db import get_db
from models import User


router = APIRouter(prefix="/me", tags=["me"])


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
