"""Pydantic models for the UniMind AI foundation API."""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field

from db import BaseDocument, PyObjectId


# --- Academic hierarchy ---------------------------------------------------

class University(BaseDocument):
    name: str
    code: str
    country: Optional[str] = None
    created_at: Optional[datetime] = None


class College(BaseDocument):
    university_id: PyObjectId
    name: str
    code: str
    created_at: Optional[datetime] = None


class Department(BaseDocument):
    college_id: PyObjectId
    name: str
    code: str
    is_pilot: bool = False
    created_at: Optional[datetime] = None


class Program(BaseDocument):
    department_id: PyObjectId
    name: str
    code: str
    degree: Optional[str] = None
    created_at: Optional[datetime] = None


class Semester(BaseDocument):
    program_id: PyObjectId
    name: str
    number: int
    created_at: Optional[datetime] = None


class Subject(BaseDocument):
    semester_id: PyObjectId
    name: str
    code: str
    description: Optional[str] = None
    color: Optional[str] = "blue"
    created_at: Optional[datetime] = None


class Unit(BaseDocument):
    subject_id: PyObjectId
    name: str
    order: int
    description: Optional[str] = None


class Topic(BaseDocument):
    unit_id: PyObjectId
    subject_id: PyObjectId
    name: str
    description: Optional[str] = None
    importance: Optional[Literal["core", "important", "supporting"]] = "supporting"
    estimated_minutes: Optional[int] = 20


# --- Future-ready placeholders (schema only) ------------------------------

class Question(BaseDocument):
    topic_id: Optional[PyObjectId] = None
    subject_id: Optional[PyObjectId] = None
    question_text: str
    marks: Optional[int] = None
    source: Optional[str] = None
    verified: bool = False
    created_at: Optional[datetime] = None


class QuestionPaper(BaseDocument):
    subject_id: Optional[PyObjectId] = None
    semester_id: Optional[PyObjectId] = None
    year: Optional[int] = None
    exam_type: Optional[str] = None
    title: str
    resource_url: Optional[str] = None
    verified: bool = False
    created_at: Optional[datetime] = None


class AcademicResource(BaseDocument):
    topic_id: Optional[PyObjectId] = None
    subject_id: Optional[PyObjectId] = None
    title: str
    url: Optional[str] = None
    kind: Optional[str] = None
    verified: bool = False
    created_at: Optional[datetime] = None


# --- Source Registry (external educational sources supporting the Tutor) ---
# Trust levels (per product spec):
#   1 = Primary Academic (official university syllabus / papers / regulations)
#   2 = Trusted Educational (NPTEL / IIT / SWAYAM / CEC / OpenStax / gov institutional)
#   3 = Trusted Educational Video (official NPTEL YouTube, IIT/IISc channels)
#   4 = General Web (only when higher-priority sources are insufficient)
SourceTrustLevel = Literal[1, 2, 3, 4]
SourcePriority = Literal["primary", "secondary"]


class SubjectSource(BaseDocument):
    """A single approved external source assigned to a subject."""
    subject_id: PyObjectId
    name: str
    url: Optional[str] = None
    provider: Optional[str] = None            # NPTEL, IIT Kharagpur, SWAYAM, CEC, OpenStax, ...
    kind: Optional[str] = None                # course, video, textbook, article, ...
    trust_level: SourceTrustLevel = 2
    priority: SourcePriority = "primary"
    use_for: List[str] = Field(default_factory=list)   # e.g. ["Derivations", "Worked examples"]
    notes: Optional[str] = None
    license: Optional[str] = None
    active: bool = True
    created_at: Optional[datetime] = None
    created_by: Optional[PyObjectId] = None


class SubjectSourceCreate(BaseModel):
    subject_id: str
    name: str = Field(min_length=1, max_length=240)
    url: Optional[str] = None
    provider: Optional[str] = None
    kind: Optional[str] = None
    trust_level: SourceTrustLevel = 2
    priority: SourcePriority = "primary"
    use_for: List[str] = Field(default_factory=list)
    notes: Optional[str] = None
    license: Optional[str] = None


# --- Users & auth ---------------------------------------------------------

class AcademicContext(BaseModel):
    university_id: Optional[PyObjectId] = None
    college_id: Optional[PyObjectId] = None
    department_id: Optional[PyObjectId] = None
    program_id: Optional[PyObjectId] = None
    semester_id: Optional[PyObjectId] = None


class User(BaseDocument):
    email: EmailStr
    name: str
    password_hash: Optional[str] = None
    role: Literal["student", "admin"] = "student"
    context: AcademicContext = Field(default_factory=AcademicContext)
    created_at: Optional[datetime] = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PublicUser(BaseModel):
    id: str
    email: EmailStr
    name: str
    role: Literal["student", "admin"] = "student"
    context: AcademicContext
    context_complete: bool = False


class ContextUpdateRequest(BaseModel):
    university_id: str
    college_id: str
    department_id: str
    semester_id: Optional[str] = None  # optional — non-pilot departments have no semester yet


class AuthResponse(BaseModel):
    token: str
    user: PublicUser


# --- Tutor ---------------------------------------------------------------

TutorRole = Literal["user", "assistant", "system"]


class TutorMessage(BaseDocument):
    session_id: PyObjectId
    user_id: PyObjectId
    role: TutorRole
    content: str
    created_at: Optional[datetime] = None


class TutorSession(BaseDocument):
    user_id: PyObjectId
    topic_id: PyObjectId
    subject_id: PyObjectId
    title: str
    context_snapshot: Optional[dict] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class StartTutorRequest(BaseModel):
    topic_id: str


class SendTutorMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class TutorSessionView(BaseModel):
    session: TutorSession
    topic: Topic
    subject: Subject
    messages: List[TutorMessage]


# --- Continue Learning ---------------------------------------------------

class ContinueLearning(BaseDocument):
    user_id: PyObjectId
    session_id: PyObjectId
    topic_id: PyObjectId
    subject_id: PyObjectId
    topic_name: str
    subject_name: str
    last_position: Optional[str] = None
    updated_at: Optional[datetime] = None
