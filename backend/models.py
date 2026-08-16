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
    # If set, onboarding uses this shared program's semesters instead of a per-department
    # program lookup. Enables 7 branches to share one common first-year subject pool.
    shared_program_id: Optional[PyObjectId] = None
    created_at: Optional[datetime] = None


class Program(BaseDocument):
    department_id: Optional[PyObjectId] = None   # nullable for shared common programs
    name: str
    code: str
    degree: Optional[str] = None
    is_shared: bool = False                       # True for the shared first-year pool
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


# --- Ingestion / Academic Regime models -----------------------------------
# Ingestion pipeline: PDF → structured JSON → validation → these collections.
# All records are idempotent-keyed and preserve source provenance.

RegimeType = Literal["Osmania University affiliated", "Matrusri Autonomous", "Needs Review"]
VerificationStatus = Literal["OFFICIAL", "PENDING_REVIEW", "NEEDS_REVIEW"]
MappingStatus = Literal["VERIFIED", "AI_SUGGESTED", "NEEDS_REVIEW", "UNMAPPED"]


class AcademicYear(BaseDocument):
    """A single academic year e.g. '2025-2026'."""
    label: str                                    # e.g. "2025-2026"
    start_year: int
    end_year: int
    regime: RegimeType
    created_at: Optional[datetime] = None


class SyllabusVersion(BaseDocument):
    """A distinct syllabus (e.g. Matrusri R25) that governs a set of subjects."""
    code: str                                     # e.g. "R25"
    name: str                                     # e.g. "Matrusri R25 2025-26"
    regime: RegimeType
    academic_year_label: str
    college_id: Optional[PyObjectId] = None
    source_document_id: Optional[PyObjectId] = None
    created_at: Optional[datetime] = None


class SourceDocument(BaseDocument):
    """The original PDF (syllabus or PYQ bundle) — audit + provenance."""
    filename: str
    kind: Literal["syllabus", "pyq_bundle", "other"] = "other"
    url: Optional[str] = None                    # remote asset URL
    checksum: Optional[str] = None               # optional dedup hash
    ingested_by: Optional[PyObjectId] = None
    verification_status: VerificationStatus = "OFFICIAL"
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class QuestionPaperV2(BaseDocument):
    """Rich question-paper record — regime + provenance + verification."""
    subject_id: PyObjectId
    college_id: Optional[PyObjectId] = None
    program_id: Optional[PyObjectId] = None       # shared program for first-year
    semester_id: Optional[PyObjectId] = None
    branch: Optional[str] = None                  # e.g. "Common", "CSE-DS"
    year: Optional[int] = None
    month: Optional[str] = None
    exam_type: Optional[str] = None               # "End Semester", "CIE", "SEE"
    exam_session: Optional[str] = None            # "Main", "Backlog", "Supplementary"
    duration_hours: Optional[float] = None
    max_marks: Optional[int] = None
    course_code_printed: Optional[str] = None
    subject_name_printed: Optional[str] = None
    regime: RegimeType
    regime_evidence: Optional[str] = None
    source_document_id: PyObjectId
    source_page_start: Optional[int] = None
    source_page_end: Optional[int] = None
    verification_status: VerificationStatus = "OFFICIAL"
    dedup_key: str                                # subject_code + year + month + code + pages
    created_at: Optional[datetime] = None


class QuestionV2(BaseDocument):
    """Individual question extracted from a paper."""
    question_paper_id: PyObjectId
    subject_id: PyObjectId
    unit_id: Optional[PyObjectId] = None          # populated by unit mapping
    topic_id: Optional[PyObjectId] = None
    question_number: str                          # e.g. "1a", "2", "5b"
    original_text: str
    normalized_text: Optional[str] = None
    marks: Optional[str] = None
    part: Optional[str] = None                    # "A" / "B" / null
    question_type: Optional[str] = None           # "short" / "long" / "numerical"
    bloom_level: Optional[str] = None
    co_number: Optional[str] = None
    source_page: Optional[int] = None
    mapping_status: MappingStatus = "UNMAPPED"
    verification_status: VerificationStatus = "OFFICIAL"
    dedup_key: str                                # paper_id + question_number
    created_at: Optional[datetime] = None


class StudentUpload(BaseDocument):
    """A student-uploaded file. Strictly isolated from official academic data."""
    user_id: PyObjectId
    filename: str
    url: Optional[str] = None
    subject_id: Optional[PyObjectId] = None
    kind: Optional[str] = None                    # notes | past_paper | other
    verification_status: VerificationStatus = "PENDING_REVIEW"
    is_official: bool = False                     # never true — kept as an invariant
    created_at: Optional[datetime] = None


class PredictionRun(BaseDocument):
    """A stored AI Paper Prediction run for auditability."""
    user_id: PyObjectId
    subject_id: PyObjectId
    regime_filter: Optional[RegimeType] = None
    inputs: Optional[dict] = None                 # snapshot of what fed the model
    results: Optional[dict] = None                # ranked topics/questions + evidence
    created_at: Optional[datetime] = None


class TutorSource(BaseDocument):
    """Approved supporting knowledge source used by the AI Tutor (Level 1-4).

    This is a separate collection from `SubjectSource` (kept for backward
    compatibility) to store curated tutor-facing context (e.g., a summarised
    unit note distilled from the official syllabus).
    """
    subject_id: PyObjectId
    unit_id: Optional[PyObjectId] = None
    topic_id: Optional[PyObjectId] = None
    trust_level: SourceTrustLevel = 2
    title: str
    body: Optional[str] = None                    # curated summary/notes
    url: Optional[str] = None
    provider: Optional[str] = None
    active: bool = True
    created_at: Optional[datetime] = None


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
