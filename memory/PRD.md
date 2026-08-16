# UniMind AI — PRD (P-001 Foundation)

## Problem Statement
Build the foundation of **UniMind AI**, a mobile-first, AI-powered university learning platform. This task is P-001: **foundation only** — brand setup, mobile-first UI shell, foundational screens, centralized brand configuration. No AI, no DB, no backend logic beyond the base template.

Long-term strategy: One College → One Department → One Semester → Pilot Students → Feedback → Expand.

## User Personas
- **University Student (primary, mobile-first)**: needs quick access to Continue Learning, Subjects, AI Tutor, Practice, Progress.
- **Future: Faculty / Admin** (out of scope for P-001).

## Core Requirements (Static)
- Mobile-first responsive design; desktop is secondary.
- Bottom navigation on mobile (Home / Learn / Tutor / Practice / Profile).
- Centralized brand configuration (name, logo, favicon) — no hard-coding across files.
- Academic hierarchy driven by structured data: College → Department → Program → Semester → Subject → Unit → Topic → Concept.
- Reusable design system (colors, typography, cards, buttons, empty/loading/error states).
- Accessibility: semantic HTML, focus states, touch-friendly targets.
- No production academic data yet; mock data only.

## What's Been Implemented (2026-02-16)
- **Brand**
  - Centralized `BRAND` config in `App.js` with `name`, `logo`, `logoAlt`, `favicon`, `tagline`.
  - Extracted the official UniMind AI logo from the provided `ACE Scanner_20260811.pdf` (544×540 JPEG → transparent-background PNG at 404×404).
  - Logo asset at `/app/frontend/public/brand/unimind-logo.png` + favicon set (16/32/64/192/512 + `favicon.ico`).
  - Single `<Logo>` component consumes `BRAND` — rebranding requires only asset/config swap.
- **UI shell**
  - Mobile-first responsive layout with sticky top bar + fixed bottom nav; desktop sidebar at ≥720px.
  - Routes: `/` (Welcome), `/auth` (Sign in/up UI-only), `/app` (Dashboard), `/app/subjects`, `/app/subject/:id`, `/app/topic/:id`, `/app/tutor`, `/app/practice`, `/app/profile`.
- **Screens**
  - Welcome/landing with brand messaging.
  - Auth UI (sign in / sign up / forgot password) — demo-only, toasts, no backend.
  - Dashboard: greeting, Continue Learning, academic context, subjects, progress strip.
  - Subject → Units → Topics navigation.
  - Topic screen scaffold (Learn / AI Tutor / Practice / Mark complete).
  - Tutor + Practice placeholders (future-phase-ready).
  - Profile with student info, settings toggles.
- **Design system**: CSS variables for color/typography/spacing, shadcn `Button`, `Input`, `Progress`, `Switch`, sonner toasts, Outfit + Inter typography.
- **HTML meta**: title, description, theme-color, favicon links updated for UniMind AI.
- **Mock data**: single `ACADEMIC_DATA` constant modeling University → Department → Program → Semester → Subject → Unit → Topic. Structured to swap for API later.

## Prioritized Backlog

### P0 (Next phase)
- Backend: MongoDB models for the academic hierarchy (College → … → Concept).
- Backend: real authentication (JWT or Emergent Google OAuth).
- API endpoints replacing mock `ACADEMIC_DATA` for Dashboard/Subjects/Topics.

### P1
- University Knowledge Engine / academic data ingestion (structured import for pilot college).
- AI Tutor conversational UI + LLM integration (Emergent LLM key).
- Student progress tracking (persistence + analytics).

### P2
- Question paper OCR + analysis.
- Practice/quiz engine.
- Study planner + advanced analytics.
- Faculty/admin dashboards.

## Assumptions
- Auth is UI-only for P-001; a demo submit routes to `/app`.
- Mock academic data is illustrative — will be replaced by ingestion pipeline in a later phase.
- Logo colors (deep navy + soft blues + cream) informed the palette; sky/ink neutrals used across UI.

## Risks / Notes
- Any future rebranding must go through the single `BRAND` object and `/public/brand/` assets.
- Testing agent has validated all foundation flows (see `/app/test_reports/iteration_1.json`).

---

## P-002 — Backend, Auth, Tutor & Continue Learning (2026-02-16)

### What was implemented
- **Backend architecture (FastAPI + MongoDB, all endpoints prefixed /api)**
  - Modular routers: `routes_auth`, `routes_academic`, `routes_tutor`, `routes_learning`.
  - `PyObjectId` + `BaseDocument` in `db.py`; every id is a real MongoDB ObjectId.
  - Startup hooks: idempotent index creation + pilot hierarchy seed (never overwrites).
- **Academic Data API (real data model, ready for ingestion)**
  - Collections: `universities`, `colleges`, `departments`, `programs`, `semesters`, `subjects`, `units`, `topics` — full parent-child relationships via ObjectId refs.
  - Placeholder collections (schema documented in `models.py`): `questions`, `question_papers`, `academic_resources`.
  - Endpoints: `GET /api/academic/tree`, `.../subjects`, `.../subjects/{id}`, `.../topics/{id}`, `.../context`.
  - Frontend no longer holds any hardcoded academic data — Dashboard/Subjects/Subject/Topic all fetch from API.
- **Auth (MVP-only, JWT Bearer)**
  - Endpoints: `POST /api/auth/register`, `/login`, `/logout`, `GET /me`.
  - bcrypt password hashing, HS256 JWT, 7-day access token, `Authorization: Bearer` header.
  - Every new student inherits the pilot semester context on registration.
  - Frontend: `AuthProvider` context, token stored in `localStorage`, `RequireAuth` guard.
- **AI Tutor (real conversation via Emergent LLM Key)**
  - `POST /api/tutor/sessions` → creates session + generates first assistant explanation (openai gpt-5.4 via `emergentintegrations.llm.chat.LlmChat`).
  - `POST /api/tutor/sessions/{id}/messages` → appends user doubt + generates assistant follow-up. History is compacted into a recap prefix for cost + continuity.
  - System prompt enforces: student-friendly steps, invite doubts, and **do not** claim explanations come from a specific university's official material unless it is provided in the conversation.
  - Student isolation: sessions and messages are always filtered by `user_id` — a session belonging to another student returns 404.
- **Continue Learning (per-student)**
  - `continue_learning` collection: unique per user, upserted on session start and after every tutor message.
  - `GET /api/me/continue-learning` returns topic/subject names + session pointer + last position.
  - Dashboard + Tutor home surface it; Resume jumps back into the same session.

### Genuinely functional
- Real JWT auth with password hashing (verified end-to-end, register/login/me).
- Full academic tree seeded and served from MongoDB via API.
- Working multi-turn AI tutor conversation with LLM (verified 3.7k-char explanations, doubts answered).
- Continue Learning writes/reads correctly across sessions.
- Frontend fully consumes the API — zero hardcoded academic content in components.

### Still mocked / demo-only
- **Practice / quiz screen**: placeholder with "coming next" copy.
- **Password reset**: shows a toast only (no email / reset flow yet).
- **Academic context "Change" button**: toast informing that context switching arrives with ingestion.
- **Pilot academic data**: seeded demo hierarchy — 1 university, 3 subjects, 4 topics. Clearly not official; ready to be replaced by the ingestion phase.

### API / DB structure created
- Users, universities, colleges, departments, programs, semesters, subjects, units, topics, tutor_sessions, tutor_messages, continue_learning, questions (placeholder), question_papers (placeholder), academic_resources (placeholder).
- Indexes: `users.email` unique, `subjects.semester_id`, `units.subject_id`, `topics.unit_id`, `topics.subject_id`, `tutor_sessions.user_id`, `tutor_messages.session_id`, `continue_learning.user_id` unique.

### Limitations / blockers
- Tutor uses `send_message()` (non-streaming) for MVP simplicity — a later phase can switch to SSE `stream_message()` for real-time token streaming.
- LLM model is currently `openai/gpt-5.4` via Emergent LLM Key. Change via `LLM_MODEL_PROVIDER`/`LLM_MODEL_NAME` in `/app/backend/.env`.
- No admin, faculty, or role system. No rate-limiting beyond JWT expiry.
- No academic content ingestion pipeline yet (planned for the next phase).

---

## P-003 — University/College/Department Selection + Academic Context (2026-02-16)

### What was implemented
- **Onboarding wizard (mobile-first, 4 steps)**: University → College → Department → Semester with progress indicator, back navigation, and academic-profile summary + confirm.
- **Pilot data (Osmania → Matrusri)**: Osmania University (OU) → Matrusri Engineering College (MREC, https://matrusri.edu.in/) → 8 departments (CE, ME, EEE, ECE, CSE, IT, CSD, AIML). Only **CSD is `is_pilot=true`** → BTech CSD program → 8 semesters. Sem 5 has 3 illustrative demo subjects (Design Thinking Foundations, Data Structures & Algorithms, Human-Centred Interaction Design) — NOT official syllabus, awaiting ingestion.
- **Non-pilot departments**: appear in the selector; on selection show a friendly "Academic knowledge for this department is being added" notice and let the student save the context without a semester.
- **Academic context persistence**: `PUT /api/me/context` validates the university → college → department chain and (for pilot departments) the semester; auto-derives `program_id`; stored on user document under `context`.
- **Context gate**: RequireAuth force-routes to `/onboarding` whenever `context_complete=false`. Dashboard "Change" button and Profile "Edit" button both re-open the wizard.
- **Dashboard learning modules**: added AI Tutor, Exam Intelligence, Previous Papers, Practice Questions module cards (real routes: `/app/tutor`, `/app/exam-intelligence`, `/app/previous-papers`, `/app/practice`).
- **Exam Intelligence & Previous Papers**: placeholder screens with clear "awaiting ingestion" messaging (no fake analytics).
- **Profile academic block**: shows University/College/Department/Semester with an Edit action.

### Backend endpoints added
- `GET /api/onboarding/universities`
- `GET /api/onboarding/universities/{id}/colleges`
- `GET /api/onboarding/colleges/{id}/departments` (returns `is_pilot`)
- `GET /api/onboarding/departments/{id}/semesters` (returns `{ is_pilot, semesters, program_id }`)
- `PUT /api/me/context` (chain-validated + program auto-derivation)

### Data model additions
- `Department.is_pilot: bool` (default False).
- `PublicUser.context_complete: bool` (derived; true when university + college + department all resolve, and semester if required by pilot).
- `ContextUpdateRequest` model.
- Unique indexes: `universities.code`, `colleges (university_id, code)`, `departments (college_id, code)`, `programs (department_id, code)`, `semesters (program_id, number)`.

### Frontend routes/screens
- `/onboarding` (top-level, requires auth but not context).
- `/app/exam-intelligence`, `/app/previous-papers` (module placeholders).
- Updated: `/app` dashboard (modules grid + real context), `/app/profile` (academic block + edit).

### How University → College → Department is stored
Every entity has an ObjectId `_id` and points to its parent via a typed FK (`college.university_id`, `department.college_id`, `program.department_id`, `semester.program_id`). Uniqueness indexes prevent duplicates. The student's active context lives on `users.context = { university_id, college_id, department_id, program_id, semester_id }` as string ObjectIds; `context_complete` is computed at read time by verifying each id resolves. Adding a new university/college/department = adding a row; no frontend changes required.

### Assumptions
- One program per pilot department in this phase (BTech CSD); frontend hides the program layer inside the wizard.
- Existing "Pilot University" records from earlier phases are kept for backward compatibility with previously-registered dev users.

### Verified (100%)
- 31/31 pytest backend tests pass (auth, academic, tutor+LLM, continue-learning, onboarding lookups, context update).
- Frontend E2E: signup→onboarding→dashboard, non-pilot notice, pilot semester flow, dashboard modules, Exam Intelligence/Previous Papers placeholders, Profile academic block, Change/Edit buttons, RequireAuth context gating.

### Intentionally deferred to later phases
- Syllabus ingestion + previous question paper OCR + question extraction.
- Actual Exam Intelligence analytics (topic frequency, unit weightage, difficulty trends).
- Practice/quiz engine.
- Admin academic-data upload tool.
- Adding academic data for the other 7 departments of Matrusri and other Osmania colleges.

### Recommended next development step
**Academic Data Ingestion phase**: upload CSD syllabus + Semester 5 previous question papers → OCR + extraction → map to Unit/Topic → replace the 3 demo subjects with real Sem 5 subjects → surface first real Exam Intelligence signals.

---

## P-004 — Subject-Specific Source Registry + Admin Role (2026-02-16)

### What was implemented
- **Source registry (Level 1-4 trust model)**: new `subject_sources` collection with `subject_id`, `name`, `url`, `provider`, `kind`, `trust_level (1-4)`, `priority (primary|secondary)`, `use_for[]`, `notes`, `license`, `active`. Unique index on `(subject_id, name)`.
- **First-year MVP curriculum**: 8 subjects seeded under CSD Semesters 1 & 2 (MATH-I, MATH-II, PHY, CHEM, BEE, PPS-C, PPS-PY, ENG) — no fake units/topics (awaiting official ingestion). Each subject seeded with 1 primary + 1 secondary trusted source per the product spec (NPTEL / IIT Kharagpur / IIT Kanpur / IIT Roorkee / IIT Guwahati / SWAYAM / CEC / OpenStax).
- **Admin role**: `User.role ∈ {student, admin}`. Admin idempotently seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD` env vars — password never appears in source, seed, frontend, or docs (verified via grep).
- **Admin endpoints (require role='admin')**: `GET /api/admin/subjects`, `GET /api/admin/subjects/{id}/sources`, `POST /api/admin/sources`, `PATCH /api/admin/sources/{id}?active=…`, `DELETE /api/admin/sources/{id}`. Students get 403.
- **Public sources endpoint**: `GET /api/academic/subjects/{id}/sources` returns only `active=true`, sorted primary→secondary→trust_level→name. Any authenticated user can read.
- **Tutor prompt enforcement**: `SYSTEM_PROMPT` now enumerates Level 1-4 rules; the topic-start prompt includes the subject's approved sources with instructions to synthesize (never copy) and to prefer them when suggesting follow-up study.
- **Frontend**: Subject screen shows an "Approved reference sources" block with trust-level pill + priority badge + provider + use-for tags. When a subject has no topics yet, an explicit "Syllabus arriving with ingestion" empty state renders alongside the sources. Topic screen also renders the same block. AI Paper Prediction placeholder copy updated to state the strict rule that external sources cannot introduce out-of-syllabus topics into predictions.

### Genuinely functional
- Admin auth + admin-only source CRUD.
- Student read of approved sources per subject.
- First-year subject browse (correctly empty of topics).
- Tutor + Continue Learning regression (LLM working).

### Still mocked / demo-only
- No official CSD syllabus, units, topics, or previous-year question papers yet — Subject/Topic screens intentionally show the awaiting-syllabus state for first-year subjects.
- No AI Paper Prediction analytics yet; placeholder screen only.
- No admin UI in the frontend yet — admin operations run via API (curl / testing agent).

### Verified
- 45/45 pytest backend tests pass (14 new + 31 P-003 regression).
- Frontend E2E: register → onboard CSD Sem 1 → subjects list (4) → open Mathematics-I → "Syllabus arriving with ingestion" empty state + Approved sources block with L2 PRIMARY NPTEL cards.
- Security: admin password grep-clean outside `/app/backend/.env`.

### Recommended next step
Kick off the **Academic Data Ingestion phase** for one first-year subject (recommendation: **PPS-C** — smallest content surface, tightest verification loop): upload the official CSD Sem-1 PPS-C syllabus + 3+ years of PYQs, run OCR + question extraction, populate `units`, `topics`, `question_papers`, `questions`, `question_topic_map`. Only after ingestion do we build the analytics engine + Prediction bucketing + AI Paper Prediction UI wiring.
