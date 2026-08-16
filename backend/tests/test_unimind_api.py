"""UniMind AI backend integration tests (P-002).

Covers: auth (register/login/me/logout), academic tree/subject/topic,
tutor session start + follow-up + isolation, and continue-learning.
"""
from __future__ import annotations

import os
import uuid
import time

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"

API = f"{BASE_URL}/api"

LLM_TIMEOUT = 90


# ---------- fixtures ----------
@pytest.fixture(scope="session")
def http():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _resolve_csd_sem5(http, token):
    """Walk onboarding tree to resolve Osmania → MREC → CSD → Sem5 ids."""
    h = auth_headers(token)
    unis = http.get(f"{API}/onboarding/universities", headers=h, timeout=15).json()
    ou = next(u for u in unis if u["code"] == "OU")
    cols = http.get(f"{API}/onboarding/universities/{ou['id']}/colleges", headers=h, timeout=15).json()
    mrec = next(c for c in cols if c["code"] == "MREC")
    depts = http.get(f"{API}/onboarding/colleges/{mrec['id']}/departments", headers=h, timeout=15).json()
    csd = next(d for d in depts if d["code"] == "CSD")
    sems = http.get(f"{API}/onboarding/departments/{csd['id']}/semesters", headers=h, timeout=15).json()
    sem5 = next(s for s in sems["semesters"] if s["number"] == 5)
    return {"university_id": ou["id"], "college_id": mrec["id"], "department_id": csd["id"], "semester_id": sem5["id"]}


def _register_and_onboard(http, prefix):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    r = http.post(f"{API}/auth/register", json={
        "email": email, "password": "Password123!", "name": f"Student {prefix}"
    }, timeout=30)
    assert r.status_code == 201, r.text
    data = r.json()
    token = data["token"]
    reg_user = data["user"]  # snapshot BEFORE context set (used by no-default-context assertion)
    ids = _resolve_csd_sem5(http, token)
    r2 = http.put(f"{API}/me/context", headers=auth_headers(token), json=ids, timeout=15)
    assert r2.status_code == 200, r2.text
    return {"email": email, "password": "Password123!", "token": token, "user": reg_user, "ids": ids}


@pytest.fixture(scope="session")
def student_a(http):
    return _register_and_onboard(http, "test_a")


@pytest.fixture(scope="session")
def student_b(http):
    return _register_and_onboard(http, "test_b")


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------- health ----------
def test_health(http):
    r = http.get(f"{API}/health", timeout=15)
    assert r.status_code == 200
    assert r.json().get("status") == "ok"


# ---------- auth ----------
class TestAuth:
    def test_register_returns_token_and_no_default_context(self, student_a):
        # P-003: register no longer auto-assigns context; user must complete onboarding.
        u = student_a["user"]
        assert "id" in u and u["email"] == student_a["email"]
        assert u.get("name") == "Student test_a"
        assert u.get("context_complete") is False
        ctx = u.get("context") or {}
        for k in ("university_id", "college_id", "department_id", "program_id", "semester_id"):
            assert ctx.get(k) in (None, ""), f"expected null default context field {k}, got {ctx.get(k)}"
        assert student_a["token"] and isinstance(student_a["token"], str)

    def test_me_with_token(self, http, student_a):
        r = http.get(f"{API}/auth/me", headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        me = r.json()
        assert me["email"] == student_a["email"]
        assert me["id"] == student_a["user"]["id"]

    def test_me_without_token_is_401(self, http):
        r = http.get(f"{API}/auth/me", timeout=15)
        assert r.status_code in (401, 403)

    def test_login_returns_fresh_token(self, http, student_a):
        r = http.post(f"{API}/auth/login", json={
            "email": student_a["email"], "password": student_a["password"]
        }, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["token"] and isinstance(data["token"], str)
        assert data["user"]["email"] == student_a["email"]
        assert data["user"]["id"] == student_a["user"]["id"]

    def test_login_wrong_password_is_401(self, http, student_a):
        r = http.post(f"{API}/auth/login", json={
            "email": student_a["email"], "password": "WrongPass999!"
        }, timeout=15)
        assert r.status_code == 401

    def test_duplicate_register_is_409(self, http, student_a):
        r = http.post(f"{API}/auth/register", json={
            "email": student_a["email"], "password": "Password123!", "name": "Dup"
        }, timeout=15)
        assert r.status_code == 409

    def test_logout(self, http, student_a):
        r = http.post(f"{API}/auth/logout", headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json().get("ok") is True


# ---------- academic ----------
class TestAcademic:
    def test_tree_returns_context_and_three_subjects(self, http, student_a):
        r = http.get(f"{API}/academic/tree", headers=auth_headers(student_a["token"]), timeout=30)
        assert r.status_code == 200, r.text
        data = r.json()
        ctx = data.get("context", {})
        for k in ("university", "college", "department", "program", "semester"):
            assert ctx.get(k, {}).get("name"), f"context missing {k}.name"
        subjects = data.get("subjects", [])
        assert len(subjects) == 3, f"expected 3 seeded subjects, got {len(subjects)}: {[s['name'] for s in subjects]}"
        names = {s["name"] for s in subjects}
        expected = {"Design Thinking Foundations", "Data Structures & Algorithms", "Human-Centred Interaction Design"}
        assert expected.issubset(names), f"missing seeded subject names; got {names}"
        # Each subject has ObjectId-shape id + units with topics
        for s in subjects:
            assert len(s["id"]) == 24
            assert isinstance(s.get("units"), list) and len(s["units"]) >= 1
            for u in s["units"]:
                assert isinstance(u.get("topics"), list)

    def test_subject_detail_ok_and_invalid(self, http, student_a):
        tree = http.get(f"{API}/academic/tree", headers=auth_headers(student_a["token"]), timeout=15).json()
        sid = tree["subjects"][0]["id"]
        r = http.get(f"{API}/academic/subjects/{sid}", headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        subj = r.json()
        assert subj["id"] == sid and subj.get("units")

        r2 = http.get(f"{API}/academic/subjects/not-an-id", headers=auth_headers(student_a["token"]), timeout=15)
        assert r2.status_code in (400, 404)

        # Valid-shaped but non-existent
        r3 = http.get(f"{API}/academic/subjects/507f1f77bcf86cd799439011",
                      headers=auth_headers(student_a["token"]), timeout=15)
        assert r3.status_code == 404

    def test_topic_detail(self, http, student_a):
        tree = http.get(f"{API}/academic/tree", headers=auth_headers(student_a["token"]), timeout=15).json()
        first_topic = tree["subjects"][0]["units"][0]["topics"][0]
        tid = first_topic["id"]
        r = http.get(f"{API}/academic/topics/{tid}", headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        t = r.json()
        assert t["id"] == tid
        assert t.get("subject") and t["subject"].get("name")
        assert t.get("unit") and t["unit"].get("name")


# ---------- tutor + continue-learning ----------
class TestTutorAndContinueLearning:
    def test_continue_learning_null_before_any_session(self, http, student_b):
        r = http.get(f"{API}/me/continue-learning", headers=auth_headers(student_b["token"]), timeout=15)
        assert r.status_code == 200
        # Fresh student -> None/null
        assert r.json() is None

    def test_start_session_generates_assistant_message(self, http, student_a):
        tree = http.get(f"{API}/academic/tree", headers=auth_headers(student_a["token"]), timeout=15).json()
        topic_id = tree["subjects"][0]["units"][0]["topics"][0]["id"]

        r = http.post(f"{API}/tutor/sessions",
                      headers=auth_headers(student_a["token"]),
                      json={"topic_id": topic_id}, timeout=LLM_TIMEOUT)
        assert r.status_code == 200, r.text
        view = r.json()
        assert view["session"]["id"]
        msgs = view["messages"]
        assert len(msgs) >= 2, f"expected at least 2 messages, got {len(msgs)}"
        assert msgs[-1]["role"] == "assistant"
        assert msgs[-1]["content"] and len(msgs[-1]["content"]) > 80, "assistant reply too short"

        # store session_id on the fixture dict for later tests
        student_a["session_id"] = view["session"]["id"]
        student_a["topic_id"] = topic_id

    def test_send_followup_message(self, http, student_a):
        assert student_a.get("session_id"), "requires start_session to have run"
        sid = student_a["session_id"]
        r = http.post(f"{API}/tutor/sessions/{sid}/messages",
                      headers=auth_headers(student_a["token"]),
                      json={"content": "Can you explain step 2 with a simpler example?"},
                      timeout=LLM_TIMEOUT)
        assert r.status_code == 200, r.text
        view = r.json()
        assert len(view["messages"]) >= 4
        assert view["messages"][-1]["role"] == "assistant"
        assert view["messages"][-1]["content"]

    def test_get_session_ok(self, http, student_a):
        sid = student_a["session_id"]
        r = http.get(f"{API}/tutor/sessions/{sid}",
                     headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["session"]["id"] == sid

    def test_session_isolation_between_students(self, http, student_a, student_b):
        sid = student_a["session_id"]
        r = http.get(f"{API}/tutor/sessions/{sid}",
                     headers=auth_headers(student_b["token"]), timeout=15)
        assert r.status_code == 404, f"expected 404 for cross-user access, got {r.status_code}"

    def test_continue_learning_after_session(self, http, student_a):
        r = http.get(f"{API}/me/continue-learning",
                     headers=auth_headers(student_a["token"]), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data is not None, "continue-learning should not be null after a session"
        assert data["session_id"] == student_a["session_id"]
        assert data["topic_id"] == student_a["topic_id"]
        assert data.get("topic_name")
        assert data.get("subject_name")
        assert data.get("updated_at")

    def test_start_session_invalid_topic(self, http, student_a):
        r = http.post(f"{API}/tutor/sessions",
                      headers=auth_headers(student_a["token"]),
                      json={"topic_id": "bad"}, timeout=15)
        assert r.status_code == 400
        r2 = http.post(f"{API}/tutor/sessions",
                       headers=auth_headers(student_a["token"]),
                       json={"topic_id": "507f1f77bcf86cd799439011"}, timeout=15)
        assert r2.status_code == 404
