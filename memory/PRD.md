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
