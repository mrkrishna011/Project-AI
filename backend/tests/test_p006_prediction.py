"""P-006 Prediction API backend tests.

Verifies:
  - Deep questions_v2 collection populated (>=800), fields valid, mapping_status subset
  - Deep-question ingest idempotency (from backend logs)
  - GET  /api/prediction/subjects (auth, ctx-required, 400 without ctx)
  - POST /api/prediction/generate (rankings + evidence + regime + candidates flag)
  - Regime weighting: PPS-C HIGH unit has Autonomous_papers >= 1
  - GET  /api/prediction/runs (per-user isolation)
  - Enriched /api/academic/subjects/{id}/papers has regime_evidence, semester,
    subject_name_printed, course_code_printed
  - Admin /api/admin/question-papers/summary reachable by admin, 403 for student
"""
from __future__ import annotations

import os
import re
import uuid
import time

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # Fall back to reading frontend/.env
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                    break
    except FileNotFoundError:
        pass
assert BASE_URL, "REACT_APP_BACKEND_URL not set"

API = f"{BASE_URL}/api"

# Load admin creds from backend/.env (never hardcode password)
ADMIN_EMAIL = None
ADMIN_PASSWORD = None
def _strip_env(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
        v = v[1:-1]
    return v

with open("/app/backend/.env") as f:
    for line in f:
        if "=" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split("=", 1)
        k = k.strip(); v = _strip_env(v)
        if k == "ADMIN_EMAIL":
            ADMIN_EMAIL = v
        elif k == "ADMIN_PASSWORD":
            ADMIN_PASSWORD = v
        elif k == "MONGO_URL":
            os.environ["MONGO_URL"] = v
        elif k == "DB_NAME":
            os.environ["DB_NAME"] = v

STUDENT_EMAIL = "firstyear@example.com"
STUDENT_PASSWORD = "Password123!"


# ------------- helpers / fixtures -------------

def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return r.json()["token"]


def _auth(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture(scope="module")
def student_token():
    return _login(STUDENT_EMAIL, STUDENT_PASSWORD)


@pytest.fixture(scope="module")
def admin_token():
    assert ADMIN_EMAIL and ADMIN_PASSWORD, "admin creds missing"
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope="module")
def db():
    cli = MongoClient(os.environ["MONGO_URL"])
    return cli[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def pred_subjects(student_token):
    r = requests.get(f"{API}/prediction/subjects", headers=_auth(student_token), timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["subjects"]


# ============ 1. Deep questions_v2 collection ============

class TestDeepQuestions:
    def test_total_questions_at_least_800(self, db):
        total = db.questions_v2.count_documents({})
        assert total >= 800, f"only {total} questions_v2 docs"

    def test_covers_all_8_first_year_subjects(self, db):
        sids = db.questions_v2.distinct("subject_id")
        # 8 subjects across 2 semesters
        assert len(sids) >= 8, f"only {len(sids)} distinct subjects have questions"

    def test_every_question_has_paper_and_subject(self, db):
        bad = db.questions_v2.count_documents({
            "$or": [
                {"question_paper_id": {"$in": [None, ""]}},
                {"subject_id": {"$in": [None, ""]}},
                {"question_paper_id": {"$exists": False}},
                {"subject_id": {"$exists": False}},
            ]
        })
        assert bad == 0, f"{bad} questions missing paper/subject"

    def test_mapping_status_enum(self, db):
        allowed = {"VERIFIED", "AI_SUGGESTED", "UNMAPPED"}
        vals = set(db.questions_v2.distinct("mapping_status"))
        assert vals, "no mapping_status values found"
        assert vals.issubset(allowed), f"unexpected mapping_status: {vals - allowed}"


# ============ 2. Ingest idempotency (from logs) ============

class TestIngestIdempotency:
    def test_deep_ingest_idempotent_in_logs(self):
        with open("/var/log/supervisor/backend.err.log") as f:
            log = f.read()
        deep = re.findall(r"Deep-question ingest: (\{[^}]+\})", log)
        assert deep, "no 'Deep-question ingest' log lines"
        # Every observed run must have created==0 (since 993 already present) OR
        # at least ONE run must show skipped>0 (idempotent across restarts)
        assert any("'skipped': 993" in d or "'skipped':993" in d for d in deep), \
            f"expected skipped=993 in at least one ingest log line; got: {deep[-3:]}"


# ============ 3. GET /api/prediction/subjects ============

class TestPredictionSubjects:
    def test_requires_auth(self):
        r = requests.get(f"{API}/prediction/subjects", timeout=15)
        assert r.status_code in (401, 403)

    def test_returns_4_subjects_for_sem1(self, pred_subjects):
        assert len(pred_subjects) == 4, f"expected 4 subjects, got {len(pred_subjects)}"
        for s in pred_subjects:
            for k in ("id", "name", "code", "short_code", "papers", "questions", "mapped_questions", "ready"):
                assert k in s, f"missing key {k} in {s}"
            assert isinstance(s["papers"], int)
            assert isinstance(s["questions"], int)
            assert isinstance(s["ready"], bool)

    def test_no_context_returns_400(self):
        # Register a fresh student without context
        email = f"TEST_p006_noctx_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/auth/register",
                          json={"email": email, "password": "Password123!", "name": "NoCtx"},
                          timeout=30)
        assert r.status_code in (200, 201), r.text
        tok = r.json()["token"]
        r2 = requests.get(f"{API}/prediction/subjects", headers=_auth(tok), timeout=15)
        assert r2.status_code == 400, f"expected 400, got {r2.status_code}: {r2.text}"


# ============ 4. POST /api/prediction/generate ============

class TestPredictionGenerate:
    def test_generate_basic_structure(self, student_token, pred_subjects):
        sid = pred_subjects[0]["id"]
        r = requests.post(f"{API}/prediction/generate",
                          json={"subject_id": sid, "generate_candidates": False},
                          headers=_auth(student_token), timeout=90)
        assert r.status_code == 200, r.text
        data = r.json()
        for k in ("subject", "mode", "regime_weights", "component_weights", "totals",
                  "disclaimer", "rankings", "run_id"):
            assert k in data, f"missing {k}"
        assert isinstance(data["rankings"], list) and len(data["rankings"]) >= 3
        for rk in data["rankings"]:
            for k in ("unit_id", "unit_name", "unit_order", "topics", "score",
                      "components", "evidence", "priority", "candidate_questions"):
                assert k in rk, f"missing {k} in ranking"
            for c in ("frequency", "recency", "regime", "syllabus"):
                assert c in rk["components"], f"components missing {c}"
            for e in ("mapped_question_count", "contributing_paper_count",
                      "OU_affiliated_papers", "Autonomous_papers",
                      "years_covered", "sample_paper_ids"):
                assert e in rk["evidence"], f"evidence missing {e}"
            assert rk["priority"] in ("HIGH", "MEDIUM", "LOW")
            # generate_candidates=False -> empty
            assert rk["candidate_questions"] == []

    def test_run_id_persisted(self, student_token, pred_subjects, db):
        sid = pred_subjects[0]["id"]
        r = requests.post(f"{API}/prediction/generate",
                          json={"subject_id": sid, "generate_candidates": False},
                          headers=_auth(student_token), timeout=90)
        assert r.status_code == 200
        run_id = r.json()["run_id"]
        from bson import ObjectId
        doc = db.prediction_runs.find_one({"_id": ObjectId(run_id)})
        assert doc is not None, "run not persisted"

    def test_invalid_subject_id(self, student_token):
        r = requests.post(f"{API}/prediction/generate",
                          json={"subject_id": "not-an-oid"},
                          headers=_auth(student_token), timeout=15)
        assert r.status_code == 400

    def test_ppsc_regime_high_has_autonomous_paper(self, student_token, pred_subjects):
        # Find PPS-C subject (short_code contains PPS-C or PPS)
        pps = None
        for s in pred_subjects:
            sc = (s.get("short_code") or "").upper()
            name = (s.get("name") or "").upper()
            if "PPS-C" in sc or "PPS-C" in name or ("PPS" in sc and "C" in sc and "PY" not in sc):
                pps = s
                break
        if not pps:
            pytest.skip(f"PPS-C not found in sem1 pool: {[(s.get('short_code'), s.get('name')) for s in pred_subjects]}")
        r = requests.post(f"{API}/prediction/generate",
                          json={"subject_id": pps["id"], "generate_candidates": False},
                          headers=_auth(student_token), timeout=60)
        assert r.status_code == 200, r.text
        highs = [rk for rk in r.json()["rankings"] if rk["priority"] == "HIGH"]
        assert highs, "no HIGH-priority units for PPS-C"
        assert any(rk["evidence"]["Autonomous_papers"] >= 1 for rk in highs), \
            f"no HIGH unit has Autonomous_papers>=1: {[(rk['unit_name'], rk['evidence']) for rk in highs]}"

    def test_candidate_generation_flag(self, student_token, pred_subjects):
        # Try to find a subject with mapped questions so LLM has grounding
        sid = None
        for s in pred_subjects:
            if s["mapped_questions"] > 0:
                sid = s["id"]; break
        sid = sid or pred_subjects[0]["id"]
        r = requests.post(f"{API}/prediction/generate",
                          json={"subject_id": sid, "generate_candidates": True},
                          headers=_auth(student_token), timeout=180)
        assert r.status_code == 200, r.text
        highs = [rk for rk in r.json()["rankings"] if rk["priority"] == "HIGH"]
        # LLM may fail silently -> at least assert list exists on HIGH; warn if all empty
        for rk in highs:
            assert isinstance(rk["candidate_questions"], list)
        any_generated = any(len(rk["candidate_questions"]) > 0 for rk in highs)
        if not any_generated:
            pytest.skip("LLM produced no candidate questions (possibly API key/model issue)")
        # If any generated, at least one HIGH unit should have 1-3 candidates
        assert any(1 <= len(rk["candidate_questions"]) <= 3 for rk in highs)


# ============ 5. GET /api/prediction/runs ============

class TestPredictionRuns:
    def test_student_sees_own_runs(self, student_token):
        r = requests.get(f"{API}/prediction/runs", headers=_auth(student_token), timeout=15)
        assert r.status_code == 200
        assert "runs" in r.json()
        assert isinstance(r.json()["runs"], list)

    def test_runs_isolated_per_user(self, student_token, pred_subjects):
        # Create a fresh student B with the same context
        email = f"TEST_p006_iso_{uuid.uuid4().hex[:8]}@example.com"
        rr = requests.post(f"{API}/auth/register",
                           json={"email": email, "password": "Password123!", "name": "IsoB"},
                           timeout=30)
        assert rr.status_code in (200, 201)
        tok_b = rr.json()["token"]

        # Student A generates a run (fresh, so we can verify B doesn't see it)
        sid = pred_subjects[0]["id"]
        gen = requests.post(f"{API}/prediction/generate",
                            json={"subject_id": sid, "generate_candidates": False},
                            headers=_auth(student_token), timeout=90)
        assert gen.status_code == 200
        a_run_id = gen.json()["run_id"]

        # Student B lists runs — must not include A's run
        rb = requests.get(f"{API}/prediction/runs", headers=_auth(tok_b), timeout=15)
        assert rb.status_code == 200
        b_ids = {r["id"] for r in rb.json()["runs"]}
        assert a_run_id not in b_ids, "student B leaked student A's run"


# ============ 6. Enriched /api/academic/subjects/{id}/papers ============

class TestEnrichedPapers:
    def test_papers_carry_new_fields(self, student_token, pred_subjects):
        sid = pred_subjects[0]["id"]
        r = requests.get(f"{API}/academic/subjects/{sid}/papers",
                         headers=_auth(student_token), timeout=15)
        assert r.status_code == 200
        papers = r.json().get("papers", r.json()) if isinstance(r.json(), dict) else r.json()
        # Normalise: some routes return list directly
        if isinstance(papers, dict) and "papers" in papers:
            papers = papers["papers"]
        assert isinstance(papers, list) and papers
        for p in papers:
            for k in ("regime_evidence", "semester", "subject_name_printed", "course_code_printed"):
                assert k in p, f"paper missing {k}: keys={list(p.keys())}"


# ============ 7. Admin summary + student 403 ============

class TestAdminSummary:
    def test_admin_can_read_summary(self, admin_token):
        r = requests.get(f"{API}/admin/question-papers/summary",
                         headers=_auth(admin_token), timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        # Should list 8 first-year subjects with OU/AUT/REV counts
        rows = data if isinstance(data, list) else data.get("subjects") or data.get("rows") or []
        assert len(rows) >= 8, f"expected >=8 subjects, got {len(rows)}: {data}"
        keys_seen = set()
        for row in rows:
            keys_seen.update(row.keys())
        # OU/AUT/REV presence
        joined = " ".join(keys_seen).lower()
        assert ("ou" in joined) and ("aut" in joined) and ("rev" in joined or "review" in joined), \
            f"missing OU/AUT/REV keys, got: {keys_seen}"

    def test_student_forbidden_on_admin_summary(self, student_token):
        r = requests.get(f"{API}/admin/question-papers/summary",
                         headers=_auth(student_token), timeout=15)
        assert r.status_code == 403
