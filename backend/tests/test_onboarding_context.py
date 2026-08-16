"""P-003 onboarding + context update backend tests."""
from __future__ import annotations

import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"
API = f"{BASE_URL}/api"


def _auth(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def http():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def fresh_user(http):
    email = f"test_ob_{uuid.uuid4().hex[:8]}@example.com"
    r = http.post(f"{API}/auth/register", json={
        "email": email, "password": "Password123!", "name": "Onboarding User"
    }, timeout=30)
    assert r.status_code == 201, r.text
    return {"email": email, "token": r.json()["token"], "user": r.json()["user"]}


# ---------- onboarding lookups ----------
class TestOnboardingLookups:
    def test_requires_auth(self, http):
        r = http.get(f"{API}/onboarding/universities", timeout=15)
        assert r.status_code in (401, 403)

    def test_universities_contains_osmania(self, http, fresh_user):
        r = http.get(f"{API}/onboarding/universities", headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        unis = r.json()
        codes = {u["code"] for u in unis}
        assert "OU" in codes, f"expected OU (Osmania) in {codes}"
        ou = next(u for u in unis if u["code"] == "OU")
        assert ou["name"] == "Osmania University"
        fresh_user["ou_id"] = ou["id"]

    def test_colleges_contains_matrusri(self, http, fresh_user):
        r = http.get(f"{API}/onboarding/universities/{fresh_user['ou_id']}/colleges",
                     headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        cols = r.json()
        mrec = next(c for c in cols if c["code"] == "MREC")
        assert mrec["name"] == "Matrusri Engineering College"
        assert mrec.get("website") == "https://matrusri.edu.in/"
        fresh_user["mrec_id"] = mrec["id"]

    def test_departments_exactly_8_only_csd_pilot(self, http, fresh_user):
        r = http.get(f"{API}/onboarding/colleges/{fresh_user['mrec_id']}/departments",
                     headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        depts = r.json()
        assert len(depts) == 8, f"expected 8 departments, got {len(depts)}: {[d['code'] for d in depts]}"
        codes = {d["code"] for d in depts}
        assert codes == {"CE", "ME", "EEE", "ECE", "CSE", "IT", "CSD", "AIML"}, codes
        pilots = [d for d in depts if d["is_pilot"]]
        assert len(pilots) == 1 and pilots[0]["code"] == "CSD"
        fresh_user["csd_id"] = next(d["id"] for d in depts if d["code"] == "CSD")
        fresh_user["ce_id"] = next(d["id"] for d in depts if d["code"] == "CE")

    def test_semesters_pilot_returns_8_ordered(self, http, fresh_user):
        r = http.get(f"{API}/onboarding/departments/{fresh_user['csd_id']}/semesters",
                     headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["is_pilot"] is True
        assert data.get("program_id")
        sems = data["semesters"]
        assert len(sems) == 8
        numbers = [s["number"] for s in sems]
        assert numbers == sorted(numbers) == list(range(1, 9))
        sem5 = next(s for s in sems if s["number"] == 5)
        fresh_user["sem5_id"] = sem5["id"]

    def test_semesters_non_pilot_empty(self, http, fresh_user):
        r = http.get(f"{API}/onboarding/departments/{fresh_user['ce_id']}/semesters",
                     headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["is_pilot"] is False
        assert data["semesters"] == []


# ---------- register/me: context_complete=false initially ----------
class TestContextComplete:
    def test_register_context_complete_false(self, fresh_user):
        u = fresh_user["user"]
        assert u["context_complete"] is False
        ctx = u.get("context") or {}
        for k in ("university_id", "college_id", "department_id", "program_id", "semester_id"):
            assert ctx.get(k) in (None, "")

    def test_me_context_complete_false(self, http, fresh_user):
        r = http.get(f"{API}/auth/me", headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["context_complete"] is False


# ---------- context update validation ----------
class TestContextUpdate:
    def test_update_pilot_success(self, http, fresh_user):
        # Require prior tests to have populated ids
        payload = {
            "university_id": fresh_user["ou_id"],
            "college_id": fresh_user["mrec_id"],
            "department_id": fresh_user["csd_id"],
            "semester_id": fresh_user["sem5_id"],
        }
        r = http.put(f"{API}/me/context", headers=_auth(fresh_user["token"]), json=payload, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["context_complete"] is True
        ctx = data["context"]
        assert ctx["university_id"] == fresh_user["ou_id"]
        assert ctx["semester_id"] == fresh_user["sem5_id"]
        assert ctx.get("program_id"), "program_id should be auto-populated"

    def test_tree_returns_csd_sem5_subjects(self, http, fresh_user):
        r = http.get(f"{API}/academic/tree", headers=_auth(fresh_user["token"]), timeout=15)
        assert r.status_code == 200
        subjects = r.json()["subjects"]
        names = {s["name"] for s in subjects}
        expected = {"Design Thinking Foundations", "Data Structures & Algorithms",
                    "Human-Centred Interaction Design"}
        assert expected == names, f"got {names}"
        # ObjectId shape ids + nested units + topics
        for s in subjects:
            assert len(s["id"]) == 24
            assert s["units"] and s["units"][0]["topics"]

    def test_update_non_pilot_no_semester(self, http):
        # New user for isolation
        email = f"test_np_{uuid.uuid4().hex[:8]}@example.com"
        r = http.post(f"{API}/auth/register", json={
            "email": email, "password": "Password123!", "name": "NonPilot"
        }, timeout=30)
        token = r.json()["token"]
        # resolve ids
        unis = http.get(f"{API}/onboarding/universities", headers=_auth(token), timeout=15).json()
        ou = next(u for u in unis if u["code"] == "OU")
        cols = http.get(f"{API}/onboarding/universities/{ou['id']}/colleges",
                        headers=_auth(token), timeout=15).json()
        mrec = next(c for c in cols if c["code"] == "MREC")
        depts = http.get(f"{API}/onboarding/colleges/{mrec['id']}/departments",
                         headers=_auth(token), timeout=15).json()
        ce = next(d for d in depts if d["code"] == "CE")

        r = http.put(f"{API}/me/context", headers=_auth(token), json={
            "university_id": ou["id"], "college_id": mrec["id"], "department_id": ce["id"],
        }, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["context_complete"] is True
        assert data["context"].get("semester_id") in (None, "")

    def test_update_pilot_missing_semester_400(self, http, fresh_user):
        # Fresh user for this since we don't want to mutate other state
        email = f"test_ps_{uuid.uuid4().hex[:8]}@example.com"
        r = http.post(f"{API}/auth/register", json={
            "email": email, "password": "Password123!", "name": "PilotNoSem"
        }, timeout=30)
        token = r.json()["token"]
        r = http.put(f"{API}/me/context", headers=_auth(token), json={
            "university_id": fresh_user["ou_id"],
            "college_id": fresh_user["mrec_id"],
            "department_id": fresh_user["csd_id"],
        }, timeout=15)
        assert r.status_code == 400, r.text

    def test_update_mismatched_chain_400(self, http, fresh_user):
        # college not under a bogus university id (use CE dept id as university id — invalid chain)
        r = http.put(f"{API}/me/context", headers=_auth(fresh_user["token"]), json={
            "university_id": fresh_user["csd_id"],  # wrong: not a university
            "college_id": fresh_user["mrec_id"],
            "department_id": fresh_user["csd_id"],
            "semester_id": fresh_user["sem5_id"],
        }, timeout=15)
        assert r.status_code == 400
