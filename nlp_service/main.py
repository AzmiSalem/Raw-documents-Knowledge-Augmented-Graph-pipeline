#!/usr/bin/env python
# coding: utf-8
"""
NLP-Service
===========

Exposes:
    POST /extract   →  { resolved_text: str, entities: [ {text,label,start_char,end_char}, … ] }

Runs on spaCy 3.5 + Coreferee (pydantic-v1 stack).
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Dict, Literal, Optional

import spacy
import coreferee                         # noqa: F401 – registers the pipe
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# ─────────────────────────── FastAPI app ────────────────────────────
app = FastAPI(title="NLP-Service", version="0.1.0")


# ──────────────────────── Data-model schemas ────────────────────────
class ExtractRequest(BaseModel):
    text: str
    language: Optional[Literal["en", "de"]] = "en"


class Entity(BaseModel):
    text: str
    label: str
    start_char: int
    end_char: int


class ExtractResponse(BaseModel):
    resolved_text: str
    entities: List[Entity]


# ─────────────────── spaCy / Coreferee load helpers ──────────────────
@lru_cache(maxsize=2)
def load_nlp(lang: str = "en"):
    """
    Lazily load a spaCy model with Coreferee for *lang*.
    The cache means each language model loads only once per worker.
    """
    if lang not in {"en", "de"}:
        raise ValueError(f"Unsupported language: {lang!r}")

    model_name = "de_core_news_lg" if lang == "de" else "en_core_web_lg"
    nlp = spacy.load(model_name)
    nlp.add_pipe("coreferee")
    return nlp


def coref_resolve(doc: "spacy.tokens.Doc") -> str:
    """
    Re-implementation of your coref_text() that works on a spaCy Doc.
    """
    pieces: List[str] = []
    for token in doc:
        reps = doc._.coref_chains.resolve(token)
        if reps:
            # Prefer entity span text if token is part of an entity
            pieces.append(
                " and ".join(
                    t.text
                    if t.ent_type_ == ""
                    else next(e.text for e in doc.ents if t in e)
                    for t in reps
                )
            )
        else:
            pieces.append(token.text)
    return " ".join(pieces)


# ───────────────────────────—  Endpoints  —───────────────────────────
@app.post("/extract", response_model=ExtractResponse)
async def extract(req: ExtractRequest):
    """
    • Resolves coreferences with Coreferee  
    • Returns the rewritten text + plain spaCy entities
    """
    try:
        nlp = load_nlp(req.language)
    except (OSError, ValueError) as e:
        raise HTTPException(422, f"Model load failed: {e}") from e

    doc = nlp(req.text)

    resolved_text = coref_resolve(doc)

    entities: List[Dict] = [
        dict(
            text=ent.text,
            label=ent.label_,
            start_char=ent.start_char,
            end_char=ent.end_char,
        )
        for ent in doc.ents
    ]

    return ExtractResponse(resolved_text=resolved_text, entities=entities)


@app.get("/healthz")
async def health():
    """
    Simple liveness / readiness probe.
    """
    return {"status": "ok"}


# ───────────────────────────—  Uvicorn  —────────────────────────────
if __name__ == "__main__":
    # Allow overriding host/port via env vars (useful in Docker).
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    import uvicorn

    uvicorn.run("main:app", host=host, port=port, reload=False)

