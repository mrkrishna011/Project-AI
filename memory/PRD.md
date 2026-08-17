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

---

## P-005 — First-Year MVP: 7 branches + verified R25 syllabus + 49 PYQs (2026-02-17)

### What was implemented
- **Extracted 3 official PDFs** into staged JSON at `/app/ingest_data/`:
  - `Syllabus of 1st year of 1 & 2 semester.pdf` → `pdf3_syllabus.json` (8 theory subjects, 5 units each, verbatim topics)
  - `DCVC,BEE,PPS-C, CHEMISTRY.pdf` + `MODE, PHYSICS,PPS-PYTHON, ENGLISH.pdf` → `pdf1_pyqs.json` + `pdf2_pyqs.json` (49 papers with regime + provenance)
- **Validation summary presented for user approval BEFORE persisting** — subjects, unit coverage, PYQ counts by subject × regime, ambiguities, empirical regime boundary (OU 2018–2023 → Matrusri Autonomous 2026).
- **Schema evolution (models.py)**:
  - `Department.shared_program_id` (Optional) — enables N-departments → 1 shared program without duplicating subjects.
  - `Program.is_shared: bool`, `Program.department_id` now Optional.
  - New models: `AcademicYear`, `SyllabusVersion`, `SourceDocument`, `QuestionPaperV2` (rich regime + provenance + verification), `QuestionV2` (with mapping_status), `StudentUpload` (isolation invariant `is_official=false`), `PredictionRun`, `TutorSource`.
  - `VerificationStatus = OFFICIAL | PENDING_REVIEW | NEEDS_REVIEW`; `MappingStatus = VERIFIED | AI_SUGGESTED | NEEDS_REVIEW | UNMAPPED`.
- **Rewritten `seed.py`** (idempotent):
  - Removes CSD department entirely + cleans up legacy dummy subjects (CS 201/205/210) + retires "Pilot University" and BSC-CS demo data + drops legacy MREC dept codes CE/ME/IT.
  - Creates 7 real branch departments: CSE-DS, EEE, ECE, CIVIL, MECHANICAL, CSE, AIML — all `is_pilot=true`.
  - Creates ONE shared program `MREC-FY-R25` (First-Year Common R25 B.Tech) with 2 shared semesters that all 7 branches point to via `shared_program_id`.
  - Seeds 8 subjects (`DCVC, PPS-C, BEE, CHEM` @ Sem 1; `MODE, PHY, PPS-PY, ENG` @ Sem 2) with 5 R25 units each and 1 topic per unit (auto-generated from unit title).
  - Re-seeds 16 NPTEL/IIT/SWAYAM/OpenStax sources idempotently.
- **Idempotent ingestion (`ingest.py`)**:
  - Reads `/app/ingest_data/pdf{1,2}_pyqs.json`, upserts `source_documents` (1 per PDF), inserts 49 rows into `question_papers_v2` with regime + regime_evidence + verification_status.
  - Dedup key = SHA1 of `subject_short|year|month|course_code|page_start` — re-runs skip existing rows.
  - Keyword-based unit-mapping heuristic per subject; unmapped questions marked `UNMAPPED` for admin review.
  - Startup hook auto-runs ingestion after seed.
- **New endpoints**:
  - `GET /api/academic/subjects/{id}/papers` — list PYQ papers with regime metadata (public).
  - `GET /api/academic/subjects/{id}/papers/summary` — regime-split counts + years covered.
  - `POST /api/admin/ingest/pyqs` — re-trigger idempotent ingestion.
  - `GET  /api/admin/question-papers?subject_id&regime` — filtered admin listing.
  - `GET  /api/admin/question-papers/summary` — regime-aware counts grouped by subject.
- **Frontend copy update**: replaced all "CSD" references in `App.js` (onboarding, AI Paper Prediction, Previous Papers) with the shared-first-year language and the actual ingested counts.
- **Onboarding/context**: `routes_onboarding.list_semesters` prefers `Department.shared_program_id`; `routes_learning.update_context` validates the shared-program semester path.

### Genuinely functional
- MongoDB now holds: 1 university (OU), 1 college (MREC), 7 pilot branches, 1 shared program, 2 shared semesters, 8 subjects, 40 units, 40 topics.
- 3 `source_documents` (1 syllabus + 2 PYQ bundles) + 49 `question_papers_v2` records (32 OU-affiliated / 16 Matrusri Autonomous / 1 Needs Review) + regime tagging with verbatim evidence.
- Admin & academic APIs return the correct regime-aware counts and paper metadata.
- Tutor + Continue Learning + Sources regression paths still functional.

### Verified (testing agent, /app/test_reports/iteration_6.json)
- **37/37 pytest cases PASS** against the live preview URL. 15 assertion buckets covered:
  1. Exactly 8 subjects with R25 codes, correct semester distribution.
  2. Papers summary totals match: 49 papers / 1,292 questions / OU 32-874 / AUT 16-404 / REV 1-14, every per-subject count exact.
  3. `POST /admin/ingest/pyqs` is idempotent (papers_created=0 on re-run).
  4. Filtered admin listing (CHEM + OU regime) returns exactly 5 rows.
  5. Student register+login returns `role=student`, `context_complete=false`.
  6. Onboarding shows only OU + MREC + 7 pilot branches (no CSD/CE/ME/IT/PU).
  7. All 7 branches share the SAME program_id and 2 semesters.
  8. `PUT /me/context` succeeds for all 7 × 2 branch/sem combos; program_id derived correctly.
  9. Chain validation returns 400/404 on all mismatch scenarios.
  10. `/academic/subjects` returns the correct 4-subject pool per semester.
  11. Every subject has 5 ordered units with ≥1 topic each.
  12. `/subjects/{id}/papers` + `/papers/summary` return correct regime metadata + years.
  13. ≥2 active sources per subject (trust=2, primary+secondary).
  14. Students receive 403 on `/api/admin/*` routes.
  15. Tutor session + follow-up succeed with strict cross-student isolation (404 on other's session).
  16. `regime_evidence` non-empty; `NEEDS_REVIEW` verification_status only on the 1 ambiguous paper.
  17. Required unique indexes present (`dedup_key`, `programs.code`, `source_documents (filename,kind)`).

### Still intentionally deferred
- **AI Paper Prediction analytics engine** (unit weightage + question-type recurrence + regime-aware ranking) — data is now in place; UI wiring pending.
- **Deep question-text extraction** — currently only the 1 sample paper has full question text ingested; the paper-level metadata + question counts are stored for prediction analytics. `ingest.store_questions_from_json` is ready for the deep pass.
- **Admin Dashboard UI** — CRUD endpoints exist; frontend admin portal not yet built.
- **Student file upload** capability (`StudentUpload` model exists; endpoint + UI pending).
- **Year 2/3/4 content** — schema supports it; scope-locked to Year 1 per user directive.

### Recommended next development step
Build the **AI Paper Prediction backend** on top of the ingested data: (1) topic frequency counts by subject × regime, (2) unit weightage scoring, (3) High/Medium/Low bucketing with an evidence trail per prediction — then surface via a new `/api/prediction/{subject_id}` endpoint and wire the existing UI placeholder.


---

## P-006 — Deep Question Ingestion + Prediction Engine + Papers Browser + Admin MVP (2026-02-17)

### What was implemented
- **Hybrid deep PYQ extraction** (`/app/backend/scripts/extract_questions.py`):
  - Tesseract OCR per page (with disk cache in `/app/ingest_data/ocr_cache/`).
  - Regex parser detects main questions (1., 2., ...) + sub-parts (a-g).
  - LLM fallback (Emergent LLM Key + `openai/gpt-5.4` via LiteLLM) when regex yields <60% of the expected count. Cost bounded: ~1 LLM call per weakly-parsed paper.
  - Idempotent: incremental save to `/app/ingest_data/questions_pdf{1,2}.json`; already-extracted papers are skipped.
- **993 questions** persisted into `questions_v2` MongoDB collection (from 49 PYQ papers × 8 subjects) via `ingest.store_questions_from_json`. Keyword-based unit mapping assigns ~50% to a unit (`AI_SUGGESTED`), the rest tagged `UNMAPPED` for admin review.
- **Prediction engine (`/app/backend/prediction.py`)**: regime-aware scorer:
  - `freq (0.45) + recency (0.25, halflife=3y) + regime (0.20) + syllabus (0.10)`
  - Default regime weights: Matrusri Autonomous **0.70**, OU-affiliated **0.30**.
  - HIGH = top 30% by score, MEDIUM = next 40%, LOW = remainder.
  - Every ranking carries an evidence trail (mapped question count, contributing paper ids/years, OU vs Autonomous split).
  - LLM candidate question generation (2-3 exam-style Qs per HIGH unit) grounded in unit syllabus + historical patterns. Bug fix: `.with_max_tokens` was replaced by `.with_params(max_tokens=…)`.
- **Prediction API (`/app/backend/routes_prediction.py`)**:
  - `GET  /api/prediction/subjects` — subjects for the current student's context with paper/question counts + ready flag.
  - `POST /api/prediction/generate` — persists a `prediction_runs` doc scoped to `user_id`.
  - `GET  /api/prediction/runs` — student-scoped history (max 20).
- **Enriched `/api/academic/subjects/{id}/papers`** — now returns `regime_evidence`, `semester`, `subject_name_printed`, `course_code_printed`.
- **Frontend Predict page** (`/app/prediction`) — full wire-up: subject picker, run button, HIGH/MEDIUM/LOW ranked cards with score %, evidence trail, component breakdown, and AI candidate questions per HIGH unit.
- **Frontend Previous Papers page** (`/app/previous-papers`) — filterable browser: subject × regime × year, with paper cards showing regime tag, full metadata, and verbatim regime evidence.
- **Admin Dashboard MVP** (`/admin`) — top-level admin-only route with 3 tabs:
  - Papers: filterable table (subject × regime) with summary tiles.
  - Academic Structure: subject → semester → department listing.
  - Ingestion: one-click idempotent PYQ ingestion trigger with created/skipped/needs-review/anomaly counters.
- **RequireAuth**: admins now bypass the onboarding gate (they administrate; they don't consume student context).
- **RootGate**: admin logins route to `/admin` (students continue to `/app`).
- **Startup**: `store_questions_from_json` runs for both PDFs on every boot — idempotent (skips existing).

### Verified
- **iteration_7 → iteration_8**: 18/18 backend tests PASS (100%). Full contract validated: deep questions_v2 count, prediction subjects, prediction generate (rankings + evidence + candidates), prediction runs, enriched papers, admin summary, and full regression of P-005.
- **iteration_9**: Frontend 95% — 3 minor issues fixed post-report:
  1. Admin login no longer routes through onboarding.
  2. Ingest tab shows inline result panel (created/skipped/needs-review/anomalies) in addition to toast.
  3. `<code>` block on Ingest tab renders literal path (no HTML entities).

### Still deferred (per user directive)
- Full text OCR extraction for the remaining ~300 questions (some pages had heavy OCR noise / handwritten diagrams).
- Student file upload capability (`StudentUpload` schema exists).
- Tutor interrupt/resume state machine, TTS.
- Full vector RAG (embeddings + chroma) for AI Tutor.
- Year-2/3/4 content.
