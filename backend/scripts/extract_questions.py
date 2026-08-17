"""Hybrid deep-question extractor for the 2 PYQ PDFs.

Pipeline (per paper, using page ranges from /app/ingest_data/pdf{1,2}_pyqs.json):
  1. OCR each page via Tesseract (cached on disk at /app/ingest_data/ocr_cache/).
  2. Concatenate the paper's pages into one text blob.
  3. Regex-parse questions: main numbers 1-N, sub-parts a-g.
  4. If parse yields < 6 questions or fewer than 60% of expected count, LLM fallback
     restructures the noisy OCR text into JSON questions.
  5. Emit per-PDF JSON at /app/ingest_data/questions_pdf{1,2}.json compatible with
     ingest.store_questions_from_json.

Idempotent: re-runs skip papers already present in questions_v2.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
import pytesseract
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("extract_questions")

ROOT = Path(__file__).resolve().parent.parent.parent
INGEST_DIR = ROOT / "ingest_data"
OCR_CACHE = INGEST_DIR / "ocr_cache"
OCR_CACHE.mkdir(parents=True, exist_ok=True)

PDFS = {
    "pdf1": INGEST_DIR / "pdfs" / "pdf1.pdf",
    "pdf2": INGEST_DIR / "pdfs" / "pdf2.pdf",
}
META = {
    "pdf1": INGEST_DIR / "pdf1_pyqs.json",
    "pdf2": INGEST_DIR / "pdf2_pyqs.json",
}


# ---------------------------- OCR --------------------------------------------
def ocr_page(pdf_key: str, page_number_1indexed: int) -> str:
    cache_path = OCR_CACHE / f"{pdf_key}_p{page_number_1indexed:03d}.txt"
    if cache_path.exists() and cache_path.stat().st_size > 20:
        return cache_path.read_text()
    pdf_path = PDFS[pdf_key]
    doc = fitz.open(pdf_path)
    try:
        page = doc[page_number_1indexed - 1]
        # native text first (pdf2 has some text)
        native = page.get_text("text") or ""
        if len(native.strip()) > 200:
            cache_path.write_text(native)
            return native
        pix = page.get_pixmap(dpi=240)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img)
        cache_path.write_text(text)
        return text
    finally:
        doc.close()


def ocr_paper(pdf_key: str, page_start: int, page_end: int) -> str:
    parts = []
    for pn in range(page_start, page_end + 1):
        parts.append(f"\n--- PAGE {pn} ---\n" + ocr_page(pdf_key, pn))
    return "\n".join(parts)


# ---------------------------- Regex parse ------------------------------------
# Matches lines like "1. ", "2.", "3) " at start (main question)
MAIN_Q_RE = re.compile(r"(?m)^\s*(\d{1,2})\s*[\.\)]\s+")
# Matches sub-parts: (a) a) (b) b) at line start (allowing OCR noise like \a)
SUBPART_RE = re.compile(r"(?m)^\s*[\\/]*[\(\[]?([a-jA-J])[\)\]\.]\s+")


def _clean(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    # strip trailing OCR watermark
    s = re.sub(r"https?://\S+", "", s)
    return s.strip(" .,\t\n")


def regex_parse(text: str) -> list[dict]:
    """Return a flat list of {question_number, part, text}. Best-effort.

    Approach: find main question markers, then within each main block split by sub-parts.
    Skip preamble (Time/Marks/Note).
    """
    # Trim leading preamble
    lower = text.lower()
    start_idx = 0
    m = MAIN_Q_RE.search(text)
    if m:
        # Ensure we skip the "Marks: 70" / "Time: 3 Hours" preamble by requiring
        # the first match is after those markers if present.
        pre_end = max(lower.find("carries 14 marks"), lower.find("may be suitably assumed"), lower.find("marks: 70"), 0)
        # Find first MAIN_Q_RE after pre_end
        for mm in MAIN_Q_RE.finditer(text):
            if mm.start() >= pre_end:
                start_idx = mm.start()
                break
    body = text[start_idx:]

    # Split body by main question numbers
    matches = list(MAIN_Q_RE.finditer(body))
    if not matches:
        return []
    questions: list[dict] = []
    for i, m in enumerate(matches):
        qnum = int(m.group(1))
        seg_start = m.end()
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        segment = body[seg_start:seg_end]
        # Detect sub-parts
        subs = list(SUBPART_RE.finditer(segment))
        if subs:
            # Text before first sub-part is either stem or part (a) content
            for j, sm in enumerate(subs):
                p_letter = sm.group(1).lower()
                p_start = sm.end()
                p_end = subs[j + 1].start() if j + 1 < len(subs) else len(segment)
                qtext = _clean(segment[p_start:p_end])
                if qtext and len(qtext) > 4:
                    questions.append({
                        "question_number": f"{qnum}{p_letter}",
                        "part": p_letter,
                        "text": qtext,
                    })
        else:
            qtext = _clean(segment)
            if qtext and len(qtext) > 4:
                questions.append({
                    "question_number": str(qnum),
                    "part": None,
                    "text": qtext,
                })
    # Filter: drop absurdly long segments (parser leakage) by truncating at first
    # "https" or 800 chars
    for q in questions:
        if len(q["text"]) > 800:
            q["text"] = q["text"][:800]
    return questions


# ---------------------------- LLM fallback -----------------------------------
async def llm_structure(subject_name: str, ocr_text: str, expected_count: int) -> list[dict]:
    api_key = os.environ.get("EMERGENT_LLM_KEY") or os.environ.get("LLM_API_KEY")
    if not api_key:
        log.warning("No EMERGENT_LLM_KEY; skipping LLM fallback")
        return []
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage  # type: ignore
    except Exception as e:
        log.warning("emergentintegrations unavailable: %s", e)
        return []

    provider = os.environ.get("LLM_MODEL_PROVIDER", "openai")
    model = os.environ.get("LLM_MODEL_NAME", "gpt-5.4")

    chat = (
        LlmChat(
            api_key=api_key,
            session_id=f"extract-{subject_name}",
            system_message=(
                "You extract structured exam questions from noisy OCR text of Indian "
                "engineering university question papers. Return ONLY a JSON array. "
                "Each element: {\"question_number\": string like '1a','2','3b', "
                "\"part\": string or null (e.g. 'a','b'), \"text\": string}. "
                "Preserve the exact question wording; fix only obvious OCR typos. "
                "Skip preamble/instructions/marks/time. No commentary, no code fences."
            ),
        )
        .with_model(provider, model)
        .with_params(max_tokens=4000)
    )

    prompt = (
        f"Subject: {subject_name}\n"
        f"Expected question count (approximate): {expected_count}\n\n"
        "OCR text follows (truncated to fit):\n"
        f"----\n{ocr_text[:14000]}\n----\n\n"
        "Return the JSON array now."
    )
    try:
        resp = await chat.send_message(UserMessage(text=prompt))
        raw = resp if isinstance(resp, str) else getattr(resp, "content", str(resp))
    except Exception as e:
        log.warning("LLM call failed: %s", e)
        return []

    # strip code fences if any
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?", "", raw).rstrip("`").strip()
    # locate the first '[' and last ']'
    l, r = raw.find("["), raw.rfind("]")
    if l == -1 or r == -1 or r < l:
        return []
    try:
        arr = json.loads(raw[l : r + 1])
    except Exception:
        # try trimming trailing commas
        try:
            arr = json.loads(re.sub(r",\s*([\]\}])", r"\1", raw[l : r + 1]))
        except Exception as e:
            log.warning("JSON parse failed: %s", e)
            return []

    out = []
    for it in arr:
        if not isinstance(it, dict):
            continue
        qn = str(it.get("question_number") or "").strip()
        txt = _clean(it.get("text") or "")
        if not qn or not txt or len(txt) < 4:
            continue
        out.append({
            "question_number": qn,
            "part": (it.get("part") or None),
            "text": txt[:800],
        })
    return out


# ---------------------------- Orchestrator -----------------------------------
async def process_paper(pdf_key: str, paper_meta: dict) -> dict:
    ps = int(paper_meta["source_page_start"])
    pe = int(paper_meta["source_page_end"])
    subject_name = paper_meta.get("subject_full_name_as_printed") or paper_meta.get("subject_code")
    expected = int(paper_meta.get("question_count") or 0)

    text = ocr_paper(pdf_key, ps, pe)
    if not text.strip():
        log.warning("Empty OCR for %s p%s-%s", pdf_key, ps, pe)
        return {**paper_meta, "questions": [], "extraction_method": "empty"}

    regex_qs = regex_parse(text)
    method = "regex"

    # Fallback conditions
    weak = (
        len(regex_qs) < 6
        or (expected and len(regex_qs) < 0.6 * expected)
    )
    if weak:
        log.info("LLM fallback for %s %s (regex=%d, expected=%d)",
                 pdf_key, paper_meta.get("subject_code"), len(regex_qs), expected)
        llm_qs = await llm_structure(subject_name or "Unknown", text, expected or 25)
        if len(llm_qs) >= max(len(regex_qs), 6):
            regex_qs = llm_qs
            method = "llm"
        else:
            method = "regex_weak"

    return {**paper_meta, "questions": regex_qs, "extraction_method": method}


async def process_pdf(pdf_key: str, only_subject: Optional[str] = None) -> dict:
    meta = json.loads(META[pdf_key].read_text())
    out_path = INGEST_DIR / f"questions_{pdf_key}.json"
    existing = {}
    if out_path.exists():
        try:
            existing = json.loads(out_path.read_text())
        except Exception:
            existing = {}
    existing_papers_by_key = {}
    for p in existing.get("papers", []):
        k = (p.get("subject_code"), p.get("year"), p.get("month"),
             p.get("course_code_as_printed"), p.get("source_page_start"))
        existing_papers_by_key[k] = p

    new_papers = []
    for pm in meta.get("papers", []):
        if only_subject and pm.get("subject_code") != only_subject:
            continue
        k = (pm.get("subject_code"), pm.get("year"), pm.get("month"),
             pm.get("course_code_as_printed"), pm.get("source_page_start"))
        if k in existing_papers_by_key and existing_papers_by_key[k].get("questions"):
            log.info("Skip already-extracted paper %s", pm.get("subject_code"))
            new_papers.append(existing_papers_by_key[k])
            continue
        res = await process_paper(pdf_key, pm)
        log.info("  -> extracted %d questions (%s)",
                 len(res["questions"]), res["extraction_method"])
        new_papers.append(res)
        # incremental save
        out = {"source_pdf": meta.get("source_pdf"), "papers": new_papers}
        out_path.write_text(json.dumps(out, indent=2))

    total_qs = sum(len(p.get("questions", [])) for p in new_papers)
    log.info("PDF %s: %d papers, %d total questions", pdf_key, len(new_papers), total_qs)
    return {"pdf": pdf_key, "papers": len(new_papers), "questions": total_qs}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", choices=["pdf1", "pdf2", "both"], default="both")
    ap.add_argument("--subject", default=None, help="Only process one subject code (e.g. PPS-C)")
    args = ap.parse_args()
    keys = ["pdf1", "pdf2"] if args.pdf == "both" else [args.pdf]
    for k in keys:
        await process_pdf(k, only_subject=args.subject)


if __name__ == "__main__":
    asyncio.run(main())
