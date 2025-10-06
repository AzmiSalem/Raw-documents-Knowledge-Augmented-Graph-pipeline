#!/usr/bin/env python
# coding: utf-8
"""
Orchestrator-Service
====================

POST   /documents            (multipart file)  →  202 + {"job_id": …}
GET    /documents/{job_id}                     →  {"status": "...", "error": <optional>}
GET    /query?question=...                    →  {"answer": ...}
GET    /healthz                               →  {"status": "ok"}

Pipeline executed in background task:
    dockling  →  translation-service  →  nlp-service  →  relation-service
"""

from __future__ import annotations

import asyncio
import os
import uuid
from enum import Enum
from typing import Dict, Any, Optional

import httpx
from fastapi import (
    BackgroundTasks,
    FastAPI,
    UploadFile,
    File,
    HTTPException,
    Query,
)
from pydantic import BaseModel, Field


# ─────────────────────────── Config ────────────────────────────────
def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


DOC_LINK_URL = _env("DOCKLING_URL", "http://dockling:8000/parse")
TRANSLATE_URL = _env("TRANSLATE_URL", "http://translation-service:8001/translate")
NLP_URL = _env("NLP_URL", "http://nlp-service:8002/extract")
RELATION_URL = _env("RELATION_URL", "http://relation-service:8003/insert")
QUERY_URL = _env("QUERY_URL", "http://query-service:8004/query")

REQUEST_TIMEOUT = 120  # seconds for each downstream call


# ────────────────────────── Job store ──────────────────────────────
class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class JobInfo(BaseModel):
    status: JobStatus
    error: Optional[str] = None


_JOBS: Dict[str, JobInfo] = {}


def _set_job(job_id: str, status: JobStatus, error: str | None = None):
    _JOBS[job_id] = JobInfo(status=status, error=error)


# ─────────────────────────── FastAPI ───────────────────────────────
app = FastAPI(title="Orchestrator-Service", version="0.2.0")


# ────────────────────────── Background task ────────────────────────
async def _run_pipeline(job_id: str, file_bytes: bytes, filename: str, content_type: str):
    _set_job(job_id, JobStatus.running)
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        try:
            # 1️⃣  PDF / DOCX → plain text via Dockling
            resp = await client.post(
                DOC_LINK_URL,
                files={"file": (filename, file_bytes, content_type)},
            )
            resp.raise_for_status()
            plain_text = resp.json()["text"]

            # 2️⃣  Translate to English
            resp = await client.post(
                TRANSLATE_URL,
                json={"text": plain_text, "source_lang": "auto", "target_lang": "en"},
            )
            resp.raise_for_status()
            english_text = resp.json()["text"]

            # 3️⃣  NLP (coref, entities)
            resp = await client.post(NLP_URL, json={"text": english_text})
            resp.raise_for_status()
            nlp_payload = resp.json()  # {"resolved_text": "...", "entities": [...]}

            # 4️⃣  Relation extraction / KG insert
            resp = await client.post(RELATION_URL, json=nlp_payload)
            resp.raise_for_status()

            _set_job(job_id, JobStatus.done)

        except (httpx.HTTPError, KeyError, ValueError) as exc:
            _set_job(job_id, JobStatus.failed, error=str(exc))


# ───────────────────────────── Models ──────────────────────────────
class UploadResponse(BaseModel):
    job_id: str = Field(..., example="3e1cf77c-9de8-4a73-895b-c8773bf48c50")
    status: JobStatus = Field(..., example="queued")


# ───────────────────────────── Routes ──────────────────────────────
@app.post("/documents", response_model=UploadResponse, status_code=202)
async def ingest_document(
    background_tasks: BackgroundTasks, file: UploadFile = File(...)
):
    """
    Accept a document (pdf/docx/txt).  
    Start the four-step pipeline in a background task.  
    Return 202 + job-id for polling.
    """
    job_id = str(uuid.uuid4())
    _set_job(job_id, JobStatus.queued)

    file_bytes = await file.read()
    background_tasks.add_task(
        _run_pipeline, job_id, file_bytes, file.filename, file.content_type or "application/octet-stream"
    )

    return UploadResponse(job_id=job_id, status=JobStatus.queued)


@app.get("/documents/{job_id}", response_model=JobInfo)
async def job_status(job_id: str):
    """
    Poll the ingestion job’s status.
    """
    info = _JOBS.get(job_id)
    if info is None:
        raise HTTPException(404, "Unknown job_id")
    return info


@app.get("/query")
async def ask(question: str = Query(..., min_length=3)):
    """
    Forward NL question to query-service and relay response verbatim.
    """
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        try:
            resp = await client.get(QUERY_URL, params={"question": question})
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Downstream query failed: {exc}") from exc
    return resp.json()


@app.get("/healthz")
async def health():
    return {"status": "ok"}


# ──────────────────────────── Local run ────────────────────────────
if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=False)

