"""Vercel serverless entrypoint: M-PESA, crypto and email routes (same code as the old FastAPI backend)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "_lib"))

from fastapi import FastAPI  # noqa: E402
from app_routes import router  # noqa: E402

app = FastAPI()
app.include_router(router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
