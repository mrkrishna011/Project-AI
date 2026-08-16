"""Auth routes: register, login, logout, me."""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from auth_utils import (
    create_access_token,
    get_current_user,
    hash_password,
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


async def _is_context_complete(db, ctx: AcademicContext | None) -> bool:
    """Complete = university + college + department all point to existing records."""
    if not ctx:
        return False
    ids = [ctx.university_id, ctx.college_id, ctx.department_id]
    if not all(v and ObjectId.is_valid(v) for v in ids):
        return False
    checks = [
        ("universities", ctx.university_id),
        ("colleges", ctx.college_id),
        ("departments", ctx.department_id),
    ]
    for coll, val in checks:
        doc = await db[coll].find_one({"_id": ObjectId(val)})
        if not doc:
            return False
    # semester is optional (non-pilot departments have none), but if given must exist
    if ctx.semester_id and ObjectId.is_valid(ctx.semester_id):
        if not await db.semesters.find_one({"_id": ObjectId(ctx.semester_id)}):
            return False
    return True


async def _to_public_user(db, user: User) -> PublicUser:
    complete = await _is_context_complete(db, user.context)
    return PublicUser(
        id=str(user.id),
        email=user.email,
        name=user.name,
        role=getattr(user, "role", "student"),
        context=user.context or AcademicContext(),
        context_complete=complete,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    db = get_db()
    email = payload.email.lower().strip()
    # New students start with no academic context — the onboarding wizard fills it in.
    doc = {
        "email": email,
        "name": payload.name.strip(),
        "password_hash": hash_password(payload.password),
        "role": "student",
        "context": AcademicContext().model_dump(),
        "created_at": utc_now_iso(),
    }
    try:
        res = await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User.from_mongo({**doc, "_id": res.inserted_id})
    token = create_access_token(str(user.id), user.email)
    return AuthResponse(token=token, user=await _to_public_user(db, user))


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest):
    db = get_db()
    email = payload.email.lower().strip()
    doc = await db.users.find_one({"email": email})
    if not doc or not verify_password(payload.password, doc.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    user = User.from_mongo(doc)
    token = create_access_token(str(user.id), user.email)
    return AuthResponse(token=token, user=await _to_public_user(db, user))


@router.post("/logout")
async def logout(current: User = Depends(get_current_user)):
    return {"ok": True}


@router.get("/me", response_model=PublicUser)
async def me(current: User = Depends(get_current_user)):
    db = get_db()
    return await _to_public_user(db, current)
