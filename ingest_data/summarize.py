"""Compute validation summary from the extracted PDF JSONs — nothing is persisted."""
import json
from collections import defaultdict, Counter
from pathlib import Path

BASE = Path("/app/ingest_data")

syl = json.loads((BASE / "pdf3_syllabus.json").read_text())
pyq1 = json.loads((BASE / "pdf1_pyqs.json").read_text())
pyq2 = json.loads((BASE / "pdf2_pyqs.json").read_text())

all_papers = pyq1["papers"] + pyq2["papers"]

# --- Subjects table (from syllabus) ---
subj_by_code = {s["short_code"]: s for s in syl["subjects"]}

# --- Paper aggregation by subject + regime ---
stats = defaultdict(lambda: {"OU": 0, "AUT": 0, "REVIEW": 0,
                             "q_OU": 0, "q_AUT": 0, "q_REVIEW": 0,
                             "years": set(), "papers": []})
for p in all_papers:
    sc = p["subject_code"]
    reg = p["regime"]
    key = "OU" if reg == "Osmania University affiliated" else \
          "AUT" if reg == "Matrusri Autonomous" else "REVIEW"
    stats[sc][key] += 1
    stats[sc][f"q_{key}"] += p["question_count"]
    if p["year"]:
        stats[sc]["years"].add(p["year"])
    stats[sc]["papers"].append(p)

# Ordering
order = ["DCVC", "PPS-C", "BEE", "CHEM", "MODE", "PHYSICS", "PPS-PY", "ENGLISH"]

print("=" * 80)
print("UNIMIND AI — EXTRACTION VALIDATION SUMMARY (pre-ingestion)")
print("Matrusri Engineering College — Regulation R25 (2025-26)")
print("First-Year BTech (Common to CSE-DS, EEE, ECE, CIVIL, MECHANICAL, CSE, AIML)")
print("=" * 80)

print(f"\nSyllabus PDF          : {syl['source_pdf']}")
print(f"PYQ PDF 1             : {pyq1['source_pdf']}")
print(f"PYQ PDF 2             : {pyq2['source_pdf']}")
print(f"\nApproved theory subjects : 8")
print(f"Excluded courses         : {len(syl['excluded_courses'])} (labs + Design Thinking + Universal Human Values)")

print("\n" + "-" * 80)
print("SECTION A — 8 APPROVED THEORY SUBJECTS (from syllabus PDF)")
print("-" * 80)
print(f"{'#':>2}  {'Code':<12} {'ShortCode':<9} {'Sem':>3}  {'Cr':>2}  {'Units':>5}  {'Name'}")
for i, code in enumerate(order, 1):
    s = subj_by_code[code]
    print(f"{i:>2}. {s['code']:<12} {s['short_code']:<9} {s['semester']:>3}  {s['credits']:>2}  {s['unit_count']:>5}  {s['name']}")

print("\n" + "-" * 80)
print("SECTION B — SYLLABUS UNIT COVERAGE PER SUBJECT")
print("-" * 80)
for code in order:
    s = subj_by_code[code]
    print(f"\n[{code}] {s['name']}  — Sem {s['semester']} — {s['unit_count']} Units")
    for i, u in enumerate(s["units"], 1):
        print(f"    Unit {i}: {u}")

print("\n" + "-" * 80)
print("SECTION C — PYQ COUNTS BY SUBJECT × REGIME")
print("-" * 80)
print(f"{'Subject':<10} {'#Papers':>7} {'OU':>4} {'AUT':>4} {'Rev':>4}  {'#Qs':>5}  {'OU_Q':>5} {'AUT_Q':>5} {'Rev_Q':>5}  {'Years covered'}")

total_papers = total_qs = total_ou = total_aut = total_rev = 0
total_ou_q = total_aut_q = total_rev_q = 0

for code in order:
    d = stats[code]
    tp = d["OU"] + d["AUT"] + d["REVIEW"]
    tq = d["q_OU"] + d["q_AUT"] + d["q_REVIEW"]
    years = sorted(d["years"])
    yrange = f"{min(years)}-{max(years)}" if years else "-"
    print(f"{code:<10} {tp:>7} {d['OU']:>4} {d['AUT']:>4} {d['REVIEW']:>4}  {tq:>5}  {d['q_OU']:>5} {d['q_AUT']:>5} {d['q_REVIEW']:>5}  {yrange}")
    total_papers += tp; total_qs += tq
    total_ou += d["OU"]; total_aut += d["AUT"]; total_rev += d["REVIEW"]
    total_ou_q += d["q_OU"]; total_aut_q += d["q_AUT"]; total_rev_q += d["q_REVIEW"]

print("-" * 80)
print(f"{'TOTAL':<10} {total_papers:>7} {total_ou:>4} {total_aut:>4} {total_rev:>4}  {total_qs:>5}  {total_ou_q:>5} {total_aut_q:>5} {total_rev_q:>5}")

print("\n" + "-" * 80)
print("SECTION D — REGIME BREAKDOWN")
print("-" * 80)
ou_years = sorted({p["year"] for p in all_papers if p["regime"] == "Osmania University affiliated" and p["year"]})
aut_years = sorted({p["year"] for p in all_papers if p["regime"] == "Matrusri Autonomous" and p["year"]})
print(f"Osmania University affiliated papers   : {total_ou}  (years: {ou_years})")
print(f"Matrusri Autonomous papers             : {total_aut}  (years: {aut_years})")
print(f"Needs Review                           : {total_rev}")

print("\n" + "-" * 80)
print("SECTION E — QUESTION-TO-TOPIC MAPPING STATUS")
print("-" * 80)
print("Not yet performed. All questions were extracted with paper metadata + text,")
print("but NO topic/unit auto-mapping was done in this pass. Ingestion phase will")
print("apply a keyword-based unit mapping heuristic per subject; unmapped questions")
print("will be stored with mapping_status='unmapped' for admin review.")

print("\n" + "-" * 80)
print("SECTION F — AMBIGUITIES / OCR ISSUES / NEEDS REVIEW")
print("-" * 80)
review = [p for p in all_papers if p["regime"] == "Needs Review"]
if review:
    for p in review:
        print(f"  • [{p['subject_code']}] pages {p['source_page_start']}-{p['source_page_end']}: "
              f"code='{p['course_code_as_printed']}' — {p['regime_evidence']}")
else:
    print("  • None")

print("\nMinor extraction issues to flag:")
print("  • Chemistry Semester 2 in OU papers (e.g., 'Chemistry' 2020 Dec, 'Engineering Chemistry-II' 2018)")
print("    — under R25, Chemistry has been moved to Sem 1 only. Still counted, but subject-level PYQ")
print("    stats mix Sem 1 & Sem 2 exam sessions from the OU era. Recommended: normalize all to R25 Sem 1.")
print("  • Physics — same pattern: OU had Physics-I (Sem 1) and Physics-II (Sem 2). R25 has one Physics")
print("    in Sem 2. All historical Physics questions will be preserved regardless of original semester.")
print("  • MODE — OU 'Mathematics-II' was Semester 2. R25 has 'Matrices and ODE (MODE)' in Sem 2 also.")
print("    Note: two Autonomous MODE papers exist for Feb 2026 (Sem 1) and July 2026 (Sem 2) — Feb")
print("    is likely a make-up/repeat paper. Kept as-is with the printed semester from paper header.")
print("  • Some question text (DCVC 2022, 2023) contains OCR artifacts in mathematical symbols.")

print("\n" + "-" * 80)
print("SECTION G — REGIME EMPIRICAL BOUNDARY (from headers)")
print("-" * 80)
print("Latest OU-affiliated paper : Sept/October 2023")
print("Earliest Matrusri Autonomous paper : February 2026 (regulation R25)")
print("Gap 2024-2025 : no papers uploaded (Matrusri went autonomous ~2023 per user directive,")
print("                but first PYQ under the new regulation is Feb 2026 in these uploads).")

print("\n" + "-" * 80)
print("SECTION H — WHAT WILL BE STORED (after your approval)")
print("-" * 80)
print("Collections that will be populated idempotently:")
print("  • programs           : 7 branches (CSE-DS, EEE, ECE, CIVIL, MECHANICAL, CSE, AIML)")
print("  • semesters          : Sem 1 and Sem 2 (shared common first year)")
print("  • subjects           : 8 theory subjects (SHARED — referenced by all 7 programs)")
print("  • units              : 40 units total (5 per subject × 8)")
print("  • topics             : 100+ topics (parsed from syllabus unit text)")
print("  • source_documents   : 3 (syllabus + 2 PYQ bundles)")
print("  • question_papers    : 49")
print("  • questions          : ~1,050 (paper + subject + unit + regime + verification_status)")
print("  • syllabus_versions  : 1 (Matrusri R25 2025-26)")
print("  • subject_sources    : preserved (NPTEL/IIT/SWAYAM already seeded)")

print("\n" + "=" * 80)
print("APPROVAL GATE: Awaiting user confirmation to persist the above into MongoDB.")
print("=" * 80)
