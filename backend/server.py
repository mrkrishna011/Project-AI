"""UniMind AI backend entry point.

Load env first, then wire routers, middleware, and startup tasks.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import APIRouter, FastAPI  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from db import close_client, get_db  # noqa: E402
from ingest import ingest_all, store_questions_from_json  # noqa: E402
from routes_academic import router as academic_router  # noqa: E402
from routes_admin import router as admin_router  # noqa: E402
from routes_auth import router as auth_router  # noqa: E402
from routes_learning import router as learning_router  # noqa: E402
from routes_onboarding import router as onboarding_router  # noqa: E402
from routes_prediction import router as prediction_router  # noqa: E402
from routes_tutor import router as tutor_router  # noqa: E402
from seed import ensure_indexes, seed_pilot  # noqa: E402


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("unimind")

app = FastAPI(title="UniMind AI API", version="0.2.0")

api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root():
    return {"service": "UniMind AI API", "status": "ok"}


@api_router.get("/health")
async def health():
    return {"status": "ok"}


api_router.include_router(auth_router)
api_router.include_router(academic_router)
api_router.include_router(onboarding_router)
api_router.include_router(tutor_router)
api_router.include_router(learning_router)
api_router.include_router(admin_router)
api_router.include_router(prediction_router)

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    try:
        await ensure_indexes()
        ctx = await seed_pilot()
        logger.info("Seeded pilot academic context: %s", ctx)
        ing = await ingest_all()
        logger.info("Ingested PYQs: papers_created=%s papers_skipped=%s needs_review=%s",
                    ing.get("papers_created"), ing.get("papers_skipped"), ing.get("needs_review_papers"))
        # Deep-question ingestion (idempotent; safe re-run)
        from pathlib import Path as _P
        deep_totals = {"created": 0, "skipped": 0, "unmapped": 0}
        for pk in ("pdf1", "pdf2"):
            p = _P("/app/ingest_data") / f"questions_{pk}.json"
            if p.exists():
                r = await store_questions_from_json(p)
                for k in deep_totals:
                    deep_totals[k] += r.get(k, 0)
        logger.info("Deep-question ingest: %s", deep_totals)
    except Exception:  # noqa: BLE001
        logger.exception("Startup seed/ingest failed")


@app.on_event("shutdown")
async def _shutdown() -> None:
    await close_client()
