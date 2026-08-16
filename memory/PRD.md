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
