"""Auth routes: register, login, logout, me."""
from __future__ import annotations

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from auth_utils import (
    create_access_token,
    get_current_user,
    hash_password,
    user_public,
    verify_password,
)
from db import get_db, utc_now_iso
from models import (
    AcademicContext,
    AuthResponse,
    LoginRequest,
    PublicUser,
    RegisterRequest,
    User,
)


router = APIRouter(prefix="/auth", tags=["auth"])


async def _default_context(db) -> AcademicContext:
    """Give every new student the pilot semester context by default."""
    uni = await db.universities.find_one({"code": "PU"})
    col = await db.colleges.find_one({"code": "PCE"})
    dep = await db.departments.find_one({"code": "CS"})
    prog = await db.programs.find_one({"code": "BSC-CS"})
    sem = await db.semesters.find_one({"number": 2})
    return AcademicContext(
        university_id=str(uni["_id"]) if uni else None,
        college_id=str(col["_id"]) if col else None,
        department_id=str(dep["_id"]) if dep else None,
        program_id=str(prog["_id"]) if prog else None,
        semester_id=str(sem["_id"]) if sem else None,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    db = get_db()
    email = payload.email.lower().strip()
    ctx = await _default_context(db)
    doc = {
        "email": email,
        "name": payload.name.strip(),
        "password_hash": hash_password(payload.password),
        "context": ctx.model_dump(),
        "created_at": utc_now_iso(),
    }
    try:
        res = await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User.from_mongo({**doc, "_id": res.inserted_id})
    token = create_access_token(str(user.id), user.email)
    return AuthResponse(token=token, user=PublicUser(**user_public(user)))


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest):
    db = get_db()
    email = payload.email.lower().strip()
    doc = await db.users.find_one({"email": email})
    if not doc or not verify_password(payload.password, doc.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    user = User.from_mongo(doc)
    token = create_access_token(str(user.id), user.email)
    return AuthResponse(token=token, user=PublicUser(**user_public(user)))


@router.post("/logout")
async def logout(current: User = Depends(get_current_user)):
    # Stateless JWT — client discards the token. Endpoint kept for symmetry.
    return {"ok": True}


@router.get("/me", response_model=PublicUser)
async def me(current: User = Depends(get_current_user)):
    return PublicUser(**user_public(current))
