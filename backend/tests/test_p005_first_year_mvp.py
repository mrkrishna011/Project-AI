"""P-005 First-Year MVP backend regression tests."""
import os
import uuid
import pathlib

import pytest
import requests
from dotenv import load_dotenv

load_dotenv(pathlib.Path(__file__).resolve().parents[1] / ".env")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or os.environ.get("BACKEND_URL")
assert BASE_URL, "REACT_APP_BACKEND_URL not set"
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]

# Map short_code -> course_code (subject.code from admin API)
EXPECTED_SEM1 = {"DCVC": "U25BSN02MT", "PPS-C": "U25ESN01CS", "BEE": "U25ESN01EE", "CHEM": "U25BSN01CH"}
EXPECTED_SEM2 = {"MODE": "U25BSN01MT", "PHY": "U25BSN01PH", "PPS-PY": "U25ESN02CS", "ENG": "U25HSN01EG"}
EXPECTED_BRANCHES = {"CSE-DS", "EEE", "ECE", "CIVIL", "MECHANICAL", "CSE", "AIML"}
EXPECTED_PER_SUBJECT = {
    "DCVC": (4, 2, 1),
    "PPS-C": (4, 2, 0),
    "BEE": (3, 2, 0),
    "CHEM": (5, 2, 0),
    "MODE": (7, 2, 0),
    "PHY": (5, 2, 0),
    "PPS-PY": (0, 2, 0),
    "ENG": (4, 2, 0),
}


def _register(name="p005"):
    email = f"TEST_p005_{name}_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/auth/register",
                      json={"email": email, "password": "Password123!", "name": name})
    assert r.status_code in (200, 201), r.text
    return {"email": email, "token": r.json()["token"], "user": r.json()["user"],
            "headers": {"Authorization": f"Bearer {r.json()['token']}"}}


@pytest.fixture(scope="session")
def admin_headers():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def admin_subjects(admin_headers):
    r = requests.get(f"{API}/admin/subjects", headers=admin_headers)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="session")
def short_to_id(admin_subjects, admin_headers):
    # get short_code mapping from summary endpoint
    r = requests.get(f"{API}/admin/question-papers/summary", headers=admin_headers)
    summary = r.json()
    mapping = {row["short_code"]: row["subject_id"] for row in summary}
    return mapping


@pytest.fixture(scope="session")
def student():
    return _register("session")


@pytest.fixture(scope="session")
def hierarchy(student):
    h = student["headers"]
    unis = requests.get(f"{API}/onboarding/universities", headers=h).json()
    ou = next(u for u in unis if u["code"] == "OU")
    colls = requests.get(f"{API}/onboarding/universities/{ou['id']}/colleges", headers=h).json()
    mrec = next(c for c in colls if c["code"] == "MREC")
    depts = requests.get(f"{API}/onboarding/colleges/{mrec['id']}/departments", headers=h).json()
    branches = {d["code"]: d for d in depts}
    sems = {}
    for code, d in branches.items():
        payload = requests.get(f"{API}/onboarding/departments/{d['id']}/semesters", headers=h).json()
        sems[code] = payload
    return {
        "university_id": ou["id"],
        "college_id": mrec["id"],
        "colleges_count": len(colls),
        "depts": depts,
        "branches": {k: v["id"] for k, v in branches.items()},
        "sems": sems,
        "unis": unis,
    }


def _sem(hierarchy, branch, number):
    payload = hierarchy["sems"][branch]
    return next(s for s in payload["semesters"] if s["number"] == number)


def _onboard(hierarchy, branch, number):
    stu = _register(f"onb_{branch}_{number}")
    r = requests.put(f"{API}/me/context", headers=stu["headers"], json={
        "university_id": hierarchy["university_id"],
        "college_id": hierarchy["college_id"],
        "department_id": hierarchy["branches"][branch],
        "semester_id": _sem(hierarchy, branch, number)["id"],
    })
    assert r.status_code == 200, r.text
    return stu


# ---------------- Admin: subjects & totals ----------------
class TestAdminSubjects:
    def test_list_8_subjects(self, admin_subjects):
        codes = {s["code"] for s in admin_subjects}
        expected = set(EXPECTED_SEM1.values()) | set(EXPECTED_SEM2.values())
        assert codes == expected, codes - expected

    def test_no_legacy(self, admin_subjects):
        codes = {s["code"] for s in admin_subjects}
        for legacy in {"CSD", "CS201", "CS205", "CS210", "CS 201", "CS 205", "CS 210"}:
            assert legacy not in codes
        # No subject should be tied to CSD anywhere
        for s in admin_subjects:
            assert "CSD" not in (s.get("name") or "")

    def test_sem_split(self, admin_subjects):
        by_code = {s["code"]: s for s in admin_subjects}
        for cc in EXPECTED_SEM1.values():
            assert by_code[cc]["semester"]["number"] == 1
        for cc in EXPECTED_SEM2.values():
            assert by_code[cc]["semester"]["number"] == 2

    def test_shared_program(self, admin_subjects):
        programs = {s["program"]["id"] for s in admin_subjects}
        assert len(programs) == 1, programs
        codes = {s["program"]["code"] for s in admin_subjects}
        assert codes == {"MREC-FY-R25"}


# ---------------- Regime summary ----------------
class TestRegimeSummary:
    def test_totals_and_split(self, admin_headers):
        r = requests.get(f"{API}/admin/question-papers/summary", headers=admin_headers)
        assert r.status_code == 200
        data = r.json()
        ou_p = sum(row["OU"]["papers"] for row in data)
        ou_q = sum(row["OU"]["questions"] for row in data)
        aut_p = sum(row["AUT"]["papers"] for row in data)
        aut_q = sum(row["AUT"]["questions"] for row in data)
        rev_p = sum(row["REV"]["papers"] for row in data)
        rev_q = sum(row["REV"]["questions"] for row in data)
        assert (ou_p, aut_p, rev_p) == (32, 16, 1), (ou_p, aut_p, rev_p)
        assert (ou_q, aut_q, rev_q) == (874, 404, 14), (ou_q, aut_q, rev_q)
        assert ou_p + aut_p + rev_p == 49
        assert ou_q + aut_q + rev_q == 1292

    def test_per_subject(self, admin_headers):
        data = requests.get(f"{API}/admin/question-papers/summary", headers=admin_headers).json()
        by_short = {row["short_code"]: row for row in data}
        assert set(by_short.keys()) == set(EXPECTED_PER_SUBJECT.keys())
        for code, (ou, aut, rev) in EXPECTED_PER_SUBJECT.items():
            row = by_short[code]
            assert row["OU"]["papers"] == ou, (code, row["OU"])
            assert row["AUT"]["papers"] == aut, (code, row["AUT"])
            assert row["REV"]["papers"] == rev, (code, row["REV"])


# ---------------- Idempotent ingest ----------------
class TestIdempotentIngest:
    def test_ingest_no_dup(self, admin_headers):
        r = requests.post(f"{API}/admin/ingest/pyqs", headers=admin_headers)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("papers_created", 0) == 0, d
        assert d.get("papers_skipped", 0) >= 49, d


# ---------------- Papers filter ----------------
class TestPapersFilter:
    def test_chem_ou(self, admin_headers, short_to_id):
        r = requests.get(f"{API}/admin/question-papers", headers=admin_headers,
                         params={"subject_id": short_to_id["CHEM"],
                                 "regime": "Osmania University affiliated"})
        assert r.status_code == 200
        papers = r.json()
        assert len(papers) == 5
        assert all(p["regime"] == "Osmania University affiliated" for p in papers)


# ---------------- Student auth ----------------
class TestStudentAuth:
    def test_me_initial(self):
        stu = _register("me")
        r = requests.get(f"{API}/auth/me", headers=stu["headers"])
        assert r.status_code == 200
        me = r.json()
        assert me["role"] == "student"
        assert me["context_complete"] is False


# ---------------- Onboarding hierarchy ----------------
class TestOnboarding:
    def test_only_ou(self, hierarchy):
        codes = {u["code"] for u in hierarchy["unis"]}
        names = {u["name"] for u in hierarchy["unis"]}
        assert codes == {"OU"}
        assert "Pilot University" not in names

    def test_single_college(self, hierarchy):
        assert hierarchy["colleges_count"] == 1

    def test_7_branches(self, hierarchy):
        assert set(hierarchy["branches"].keys()) == EXPECTED_BRANCHES
        for d in hierarchy["depts"]:
            assert d.get("is_pilot") is True
        assert set(hierarchy["branches"]).isdisjoint({"CSD", "CE", "ME", "IT"})

    def test_shared_program_across_branches(self, hierarchy):
        program_ids = set()
        for code in EXPECTED_BRANCHES:
            p = hierarchy["sems"][code]
            assert p["is_pilot"] is True
            assert len(p["semesters"]) == 2
            nums = sorted(s["number"] for s in p["semesters"])
            assert nums == [1, 2]
            program_ids.add(p["program_id"])
            for s in p["semesters"]:
                program_ids.add(s["program_id"])
        assert len(program_ids) == 1, program_ids


# ---------------- Context update for all branches ----------------
class TestContextAllBranches:
    @pytest.mark.parametrize("branch", sorted(EXPECTED_BRANCHES))
    def test_put_context_sem1(self, branch, hierarchy):
        stu = _onboard(hierarchy, branch, 1)
        me = requests.get(f"{API}/auth/me", headers=stu["headers"]).json()
        assert me["context_complete"] is True
        assert me["context"]["program_id"] == hierarchy["sems"][branch]["program_id"]

    def test_put_context_sem2(self, hierarchy):
        stu = _onboard(hierarchy, "ECE", 2)
        me = requests.get(f"{API}/auth/me", headers=stu["headers"]).json()
        assert me["context_complete"] is True
        assert me["context"]["semester_id"] == _sem(hierarchy, "ECE", 2)["id"]


class TestContextValidation:
    def test_mismatched_university_college(self, hierarchy):
        stu = _register("chain_uc")
        r = requests.put(f"{API}/me/context", headers=stu["headers"], json={
            "university_id": "0" * 24,
            "college_id": hierarchy["college_id"],
            "department_id": hierarchy["branches"]["CSE"],
            "semester_id": _sem(hierarchy, "CSE", 1)["id"],
        })
        assert r.status_code == 400, r.status_code

    def test_mismatched_college_dept(self, hierarchy):
        stu = _register("chain_cd")
        r = requests.put(f"{API}/me/context", headers=stu["headers"], json={
            "university_id": hierarchy["university_id"],
            "college_id": "0" * 24,
            "department_id": hierarchy["branches"]["CSE"],
            "semester_id": _sem(hierarchy, "CSE", 1)["id"],
        })
        assert r.status_code == 400

    def test_missing_semester(self, hierarchy):
        stu = _register("chain_sem")
        r = requests.put(f"{API}/me/context", headers=stu["headers"], json={
            "university_id": hierarchy["university_id"],
            "college_id": hierarchy["college_id"],
            "department_id": hierarchy["branches"]["CSE"],
        })
        assert r.status_code == 400

    def test_semester_not_in_program(self, hierarchy):
        # bogus semester id
        stu = _register("chain_bad_sem")
        r = requests.put(f"{API}/me/context", headers=stu["headers"], json={
            "university_id": hierarchy["university_id"],
            "college_id": hierarchy["college_id"],
            "department_id": hierarchy["branches"]["CSE"],
            "semester_id": "0" * 24,
        })
        assert r.status_code in (400, 404), r.status_code


# ---------------- Academic content ----------------
class TestAcademic:
    def test_sem1_pool(self, hierarchy):
        stu = _onboard(hierarchy, "CSE-DS", 1)
        subs = requests.get(f"{API}/academic/subjects", headers=stu["headers"]).json()
        assert {s["code"] for s in subs} == set(EXPECTED_SEM1.values())

    def test_sem2_pool(self, hierarchy):
        stu = _onboard(hierarchy, "AIML", 2)
        subs = requests.get(f"{API}/academic/subjects", headers=stu["headers"]).json()
        assert {s["code"] for s in subs} == set(EXPECTED_SEM2.values())

    def test_units_and_topics(self, hierarchy):
        stu1 = _onboard(hierarchy, "MECHANICAL", 1)
        stu2 = _onboard(hierarchy, "MECHANICAL", 2)
        seen = []
        for stu in (stu1, stu2):
            subs = requests.get(f"{API}/academic/subjects", headers=stu["headers"]).json()
            for s in subs:
                d = requests.get(f"{API}/academic/subjects/{s['id']}", headers=stu["headers"]).json()
                units = d.get("units", [])
                assert len(units) == 5, (s["code"], len(units))
                orders = sorted(u["order"] for u in units)
                assert orders == [1, 2, 3, 4, 5], (s["code"], orders)
                for u in units:
                    assert len(u.get("topics") or []) >= 1, (s["code"], u["name"])
                seen.append(s["code"])
        assert set(seen) == set(EXPECTED_SEM1.values()) | set(EXPECTED_SEM2.values())

    def test_papers_endpoint(self, hierarchy, short_to_id):
        stu = _onboard(hierarchy, "CIVIL", 1)
        r = requests.get(f"{API}/academic/subjects/{short_to_id['CHEM']}/papers", headers=stu["headers"])
        assert r.status_code == 200
        papers = r.json()
        assert len(papers) == 7
        assert all(p.get("regime") for p in papers)
        # DCVC 7 with 1 REV
        r = requests.get(f"{API}/academic/subjects/{short_to_id['DCVC']}/papers", headers=stu["headers"])
        dcvc = r.json()
        assert len(dcvc) == 7
        rev = [p for p in dcvc if p.get("regime") == "Needs Review"]
        assert len(rev) == 1, [p.get("regime") for p in dcvc]

    def test_papers_summary_endpoint(self, hierarchy, short_to_id):
        stu = _onboard(hierarchy, "CIVIL", 1)
        r = requests.get(f"{API}/academic/subjects/{short_to_id['CHEM']}/papers/summary",
                         headers=stu["headers"])
        assert r.status_code == 200
        s = r.json()
        assert s["OU"]["papers"] == 5 and s["OU"]["questions"] == 129
        assert s["AUT"]["papers"] == 2
        assert s["REV"]["papers"] == 0
        assert s["total_papers"] == 7
        assert isinstance(s["OU"]["years"], list) and len(s["OU"]["years"]) > 0

    def test_dcvc_papers_summary_needs_review(self, hierarchy, short_to_id):
        stu = _onboard(hierarchy, "CIVIL", 1)
        s = requests.get(f"{API}/academic/subjects/{short_to_id['DCVC']}/papers/summary",
                         headers=stu["headers"]).json()
        assert s["REV"]["papers"] == 1
        assert s["total_papers"] == 7

    def test_sources(self, hierarchy, short_to_id):
        stu = _onboard(hierarchy, "EEE", 1)
        for code, sid in short_to_id.items():
            r = requests.get(f"{API}/academic/subjects/{sid}/sources", headers=stu["headers"])
            assert r.status_code == 200, (code, r.status_code)
            arr = r.json()
            assert len(arr) >= 2, (code, len(arr))
            for src in arr:
                assert src["trust_level"] == 2, (code, src)
                assert src["priority"] in {"primary", "secondary"}, src


# ---------------- RBAC ----------------
class TestRBAC:
    def test_student_forbidden(self):
        stu = _register("rbac")
        for path in ("/admin/subjects", "/admin/question-papers/summary"):
            r = requests.get(f"{API}{path}", headers=stu["headers"])
            assert r.status_code == 403, (path, r.status_code)
        r = requests.post(f"{API}/admin/ingest/pyqs", headers=stu["headers"])
        assert r.status_code == 403


# ---------------- Tutor ----------------
class TestTutor:
    def test_start_and_isolation(self, hierarchy):
        stu1 = _onboard(hierarchy, "CSE-DS", 1)
        subs = requests.get(f"{API}/academic/subjects", headers=stu1["headers"]).json()
        detail = requests.get(f"{API}/academic/subjects/{subs[0]['id']}", headers=stu1["headers"]).json()
        topic_id = detail["units"][0]["topics"][0]["id"]
        r = requests.post(f"{API}/tutor/sessions", json={"topic_id": topic_id}, headers=stu1["headers"])
        assert r.status_code in (200, 201), r.text
        sess = r.json()
        session_id = sess.get("id") or sess.get("session_id") or sess.get("session", {}).get("id")
        assert session_id, sess
        # follow-up message
        r = requests.post(f"{API}/tutor/sessions/{session_id}/messages",
                          json={"content": "Explain deeper please."}, headers=stu1["headers"])
        assert r.status_code in (200, 201), r.text
        # student2 access denied
        stu2 = _register("tutor2")
        r = requests.get(f"{API}/tutor/sessions/{session_id}", headers=stu2["headers"])
        assert r.status_code == 404, r.status_code


# ---------------- Regime evidence & verification status ----------------
class TestEvidence:
    def test_regime_evidence_non_empty(self, admin_headers, short_to_id):
        for code in ("CHEM", "DCVC", "MODE"):
            r = requests.get(f"{API}/admin/question-papers", headers=admin_headers,
                             params={"subject_id": short_to_id[code]})
            for p in r.json():
                ev = p.get("regime_evidence") or ""
                if p["regime"] != "Needs Review":
                    assert isinstance(ev, str) and len(ev) > 0, p
                if p["regime"] == "Osmania University affiliated":
                    up = ev.upper()
                    assert any(k in up for k in ("FACULTY", "OSMANIA", "OU ", "AICTE")), p

    def test_needs_review_marker(self, admin_headers, short_to_id):
        papers = requests.get(f"{API}/admin/question-papers", headers=admin_headers,
                              params={"subject_id": short_to_id["DCVC"]}).json()
        rev = [p for p in papers if p["regime"] == "Needs Review"]
        assert len(rev) == 1
        assert rev[0]["verification_status"] == "NEEDS_REVIEW"
        for p in papers:
            if p["regime"] != "Needs Review":
                assert p["verification_status"] == "OFFICIAL", p


# ---------------- DB indexes ----------------
class TestIndexes:
    def test_unique_indexes(self):
        import pymongo
        cli = pymongo.MongoClient(os.environ["MONGO_URL"])
        db = cli[os.environ["DB_NAME"]]

        def _has_unique(coll, fields):
            for _, info in db[coll].index_information().items():
                keys = [k[0] for k in info["key"]]
                if keys == fields and info.get("unique"):
                    return True
            return False

        for coll, field in [("question_papers_v2", "dedup_key"),
                            ("questions_v2", "dedup_key"),
                            ("programs", "code")]:
            assert _has_unique(coll, [field]), f"{coll}.{field} missing unique index"

        assert _has_unique("source_documents", ["filename", "kind"])
        assert _has_unique("departments", ["college_id", "code"])
