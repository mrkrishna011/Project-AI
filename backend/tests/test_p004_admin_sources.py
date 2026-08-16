"""P-004: Subject-Specific Source Registry + admin role tests."""
from __future__ import annotations

import os
import uuid

import pytest
import requests
from dotenv import load_dotenv

# Load backend .env so ADMIN_EMAIL / ADMIN_PASSWORD are available to the test suite
# without ever being hard-coded in the source tree.
_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(_ENV_PATH)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"
API = f"{BASE_URL}/api"

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
assert ADMIN_EMAIL and ADMIN_PASSWORD, (
    "ADMIN_EMAIL / ADMIN_PASSWORD must be provided via environment (see backend/.env). "
    "Do NOT hard-code credentials in this test file."
)


def _auth(t):
    return {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def http():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def admin_token(http):
    r = http.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["role"] == "admin", data
    return data["token"]


@pytest.fixture(scope="module")
def student_token(http):
    email = f"test_p004_stu_{uuid.uuid4().hex[:8]}@example.com"
    r = http.post(f"{API}/auth/register", json={"email": email, "password": "Password123!", "name": "Stu"}, timeout=30)
    assert r.status_code == 201, r.text
    return r.json()["token"]


# ---------- admin login + role ----------
class TestAdminLogin:
    def test_admin_login_succeeds_and_role_is_admin(self, admin_token, http):
        r = http.get(f"{API}/auth/me", headers=_auth(admin_token), timeout=15)
        assert r.status_code == 200
        me = r.json()
        assert me["role"] == "admin"
        assert me["email"] == ADMIN_EMAIL

    def test_student_role_is_student(self, http, student_token):
        r = http.get(f"{API}/auth/me", headers=_auth(student_token), timeout=15)
        assert r.status_code == 200
        assert r.json()["role"] == "student"


# ---------- admin route protection ----------
class TestAdminAccessControl:
    def test_student_cannot_list_subjects(self, http, student_token):
        r = http.get(f"{API}/admin/subjects", headers=_auth(student_token), timeout=15)
        assert r.status_code == 403

    def test_unauth_cannot_list_subjects(self, http):
        r = http.get(f"{API}/admin/subjects", timeout=15)
        assert r.status_code in (401, 403)

    def test_student_cannot_create_source(self, http, student_token):
        r = http.post(f"{API}/admin/sources", headers=_auth(student_token), json={
            "subject_id": "507f1f77bcf86cd799439011", "name": "Nope", "trust_level": 2, "priority": "primary"
        }, timeout=15)
        assert r.status_code == 403


# ---------- admin subjects listing ----------
class TestAdminSubjects:
    def test_admin_lists_all_subjects_including_first_year(self, http, admin_token):
        r = http.get(f"{API}/admin/subjects", headers=_auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        subs = r.json()
        codes = {s["code"] for s in subs}
        expected_fy = {"MATH-I", "MATH-II", "PHY", "CHEM", "BEE", "PPS-C", "PPS-PY", "ENG"}
        assert expected_fy.issubset(codes), f"missing first-year subjects: {expected_fy - codes}"
        # Each has semester + department metadata
        for s in subs:
            if s["code"] in expected_fy:
                assert s.get("semester") and s["semester"].get("number") in (1, 2)
                assert s.get("department") and s["department"].get("code") == "CSD"


@pytest.fixture(scope="module")
def math_i_subject(http, admin_token):
    r = http.get(f"{API}/admin/subjects", headers=_auth(admin_token), timeout=15)
    assert r.status_code == 200
    m = next(s for s in r.json() if s["code"] == "MATH-I")
    return m


# ---------- source listing ----------
class TestSubjectSources:
    def test_admin_lists_math_i_sources(self, http, admin_token, math_i_subject):
        r = http.get(f"{API}/admin/subjects/{math_i_subject['id']}/sources",
                     headers=_auth(admin_token), timeout=15)
        assert r.status_code == 200
        sources = r.json()
        assert len(sources) == 2, f"expected 2 seeded MATH-I sources, got {len(sources)}"
        primary = [s for s in sources if s["priority"] == "primary"]
        secondary = [s for s in sources if s["priority"] == "secondary"]
        assert len(primary) == 1 and len(secondary) == 1
        assert primary[0]["name"].startswith("NPTEL")
        assert primary[0]["trust_level"] == 2
        # Sorted primary before secondary
        assert sources[0]["priority"] == "primary"

    def test_public_lists_math_i_sources(self, http, student_token, math_i_subject):
        r = http.get(f"{API}/academic/subjects/{math_i_subject['id']}/sources",
                     headers=_auth(student_token), timeout=15)
        assert r.status_code == 200
        sources = r.json()
        assert len(sources) == 2
        # Verify each has required fields
        for s in sources:
            assert s["url"] and s["provider"] and "trust_level" in s and "priority" in s
            assert isinstance(s["use_for"], list)
        # Sort order: primary first
        assert sources[0]["priority"] == "primary"
        assert sources[1]["priority"] == "secondary"
        names = {s["name"] for s in sources}
        assert "NPTEL — Engineering Mathematics" in names
        assert "NPTEL — Advanced Engineering Mathematics" in names

    def test_public_sources_requires_auth(self, http, math_i_subject):
        r = http.get(f"{API}/academic/subjects/{math_i_subject['id']}/sources", timeout=15)
        assert r.status_code in (401, 403)


# ---------- CRUD ----------
class TestAdminSourcesCRUD:
    def test_create_delete_and_duplicate_and_toggle(self, http, admin_token, math_i_subject, student_token):
        sid = math_i_subject["id"]
        test_name = f"TEST_ Source {uuid.uuid4().hex[:6]}"
        payload = {
            "subject_id": sid,
            "name": test_name,
            "url": "https://example.com/test-course",
            "provider": "NPTEL",
            "kind": "course",
            "trust_level": 2,
            "priority": "secondary",
            "use_for": ["Test category"],
        }
        r = http.post(f"{API}/admin/sources", headers=_auth(admin_token), json=payload, timeout=15)
        assert r.status_code == 201, r.text
        created = r.json()
        assert created["name"] == test_name
        assert created["active"] is True
        src_id = created["id"]

        # Duplicate name -> 409
        r2 = http.post(f"{API}/admin/sources", headers=_auth(admin_token), json=payload, timeout=15)
        assert r2.status_code == 409, r2.text

        # GET verifies persistence
        r3 = http.get(f"{API}/admin/subjects/{sid}/sources", headers=_auth(admin_token), timeout=15)
        assert any(s["id"] == src_id for s in r3.json())

        # Deactivate -> public GET omits it
        r4 = http.patch(f"{API}/admin/sources/{src_id}?active=false",
                        headers=_auth(admin_token), timeout=15)
        assert r4.status_code == 200
        assert r4.json()["active"] is False

        r5 = http.get(f"{API}/academic/subjects/{sid}/sources",
                      headers=_auth(student_token), timeout=15)
        assert r5.status_code == 200
        assert all(s["id"] != src_id for s in r5.json()), "deactivated source should not appear in public"

        # Delete -> then 404 on second delete
        r6 = http.delete(f"{API}/admin/sources/{src_id}", headers=_auth(admin_token), timeout=15)
        assert r6.status_code == 204
        r7 = http.delete(f"{API}/admin/sources/{src_id}", headers=_auth(admin_token), timeout=15)
        assert r7.status_code == 404

    def test_create_source_invalid_subject_404(self, http, admin_token):
        r = http.post(f"{API}/admin/sources", headers=_auth(admin_token), json={
            "subject_id": "507f1f77bcf86cd799439011", "name": "TEST_ Fake",
            "trust_level": 2, "priority": "primary"
        }, timeout=15)
        assert r.status_code == 404


# ---------- first-year subjects visible via onboarding->tree ----------
class TestFirstYearAcademicTree:
    def _onboard_to_sem(self, http, sem_number):
        email = f"test_fy_{sem_number}_{uuid.uuid4().hex[:6]}@example.com"
        r = http.post(f"{API}/auth/register",
                      json={"email": email, "password": "Password123!", "name": "FY"}, timeout=30)
        token = r.json()["token"]
        unis = http.get(f"{API}/onboarding/universities", headers=_auth(token), timeout=15).json()
        ou = next(u for u in unis if u["code"] == "OU")
        cols = http.get(f"{API}/onboarding/universities/{ou['id']}/colleges",
                        headers=_auth(token), timeout=15).json()
        mrec = next(c for c in cols if c["code"] == "MREC")
        depts = http.get(f"{API}/onboarding/colleges/{mrec['id']}/departments",
                         headers=_auth(token), timeout=15).json()
        csd = next(d for d in depts if d["code"] == "CSD")
        sems = http.get(f"{API}/onboarding/departments/{csd['id']}/semesters",
                        headers=_auth(token), timeout=15).json()
        sem = next(s for s in sems["semesters"] if s["number"] == sem_number)
        r2 = http.put(f"{API}/me/context", headers=_auth(token), json={
            "university_id": ou["id"], "college_id": mrec["id"],
            "department_id": csd["id"], "semester_id": sem["id"],
        }, timeout=15)
        assert r2.status_code == 200
        return token

    def test_sem1_has_4_first_year_subjects(self, http):
        token = self._onboard_to_sem(http, 1)
        r = http.get(f"{API}/academic/tree", headers=_auth(token), timeout=15)
        subs = r.json()["subjects"]
        codes = {s["code"] for s in subs}
        assert codes == {"MATH-I", "PHY", "BEE", "PPS-C"}, codes
        # First-year subjects have no units yet (awaiting ingestion)
        for s in subs:
            assert s["units"] == [], f"{s['code']} should have no units yet"

    def test_sem2_has_4_first_year_subjects(self, http):
        token = self._onboard_to_sem(http, 2)
        r = http.get(f"{API}/academic/tree", headers=_auth(token), timeout=15)
        subs = r.json()["subjects"]
        codes = {s["code"] for s in subs}
        assert codes == {"MATH-II", "CHEM", "PPS-PY", "ENG"}, codes


# ---------- regression: tutor with CSD Sem 5 still works ----------
class TestTutorRegression:
    def test_tutor_start_and_followup(self, http):
        # Register and onboard to CSD Sem 5
        email = f"test_p004_tutor_{uuid.uuid4().hex[:8]}@example.com"
        r = http.post(f"{API}/auth/register",
                      json={"email": email, "password": "Password123!", "name": "TUser"}, timeout=30)
        token = r.json()["token"]
        unis = http.get(f"{API}/onboarding/universities", headers=_auth(token), timeout=15).json()
        ou = next(u for u in unis if u["code"] == "OU")
        cols = http.get(f"{API}/onboarding/universities/{ou['id']}/colleges",
                        headers=_auth(token), timeout=15).json()
        mrec = next(c for c in cols if c["code"] == "MREC")
        depts = http.get(f"{API}/onboarding/colleges/{mrec['id']}/departments",
                         headers=_auth(token), timeout=15).json()
        csd = next(d for d in depts if d["code"] == "CSD")
        sems = http.get(f"{API}/onboarding/departments/{csd['id']}/semesters",
                        headers=_auth(token), timeout=15).json()
        sem5 = next(s for s in sems["semesters"] if s["number"] == 5)
        http.put(f"{API}/me/context", headers=_auth(token), json={
            "university_id": ou["id"], "college_id": mrec["id"],
            "department_id": csd["id"], "semester_id": sem5["id"],
        }, timeout=15)

        tree = http.get(f"{API}/academic/tree", headers=_auth(token), timeout=15).json()
        topic_id = tree["subjects"][0]["units"][0]["topics"][0]["id"]

        r = http.post(f"{API}/tutor/sessions", headers=_auth(token),
                      json={"topic_id": topic_id}, timeout=90)
        assert r.status_code == 200, r.text
        view = r.json()
        assert view["messages"][-1]["role"] == "assistant"
        assert len(view["messages"][-1]["content"]) > 80

        sid = view["session"]["id"]
        r2 = http.post(f"{API}/tutor/sessions/{sid}/messages", headers=_auth(token),
                       json={"content": "Explain step 1 with a small example."}, timeout=90)
        assert r2.status_code == 200, r2.text
        assert r2.json()["messages"][-1]["role"] == "assistant"
