#!/usr/bin/env python
# coding: utf-8
"""
Query-Service
=============

GET /query?question=…        →  { "answer": "<LLM-formatted answer>" }

Resources created once at startup:
    • Neo4j property-graph store (read-only)
    • PropertyGraphIndex  (wrapping existing KG)
    • Retrieval-oriented QueryEngine
"""

from __future__ import annotations

import os
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

# Llama-Index & friends
from llama_index.graph_stores.neo4j import Neo4jPGStore
from llama_index.core import PropertyGraphIndex
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.llms.openai import OpenAI
from llama_index.embeddings.openai import OpenAIEmbedding
import logging

logger = logging.getLogger(__name__)


# ─────────────────────────── FastAPI app ────────────────────────────
app = FastAPI(title="Query-Service", version="0.1.0")

# ─────────────────────── Global singletons ──────────────────────────
_graph_store: Neo4jPGStore | None = None
_query_engine: RetrieverQueryEngine | None = None


# ──────────────────── Pydantic response model ───────────────────────
class QueryResponse(BaseModel):
    answer: str


# ─────────────────────  Lazy init helpers  ──────────────────────────
@lru_cache(maxsize=1)
def get_graph_store() -> Neo4jPGStore:
    return Neo4jPGStore(
        url=os.environ["NEO4J_URL"],
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.environ["NEO4J_PASSWORD"],
        refresh_schema=False,
    )


@lru_cache(maxsize=1)
def get_query_engine() -> RetrieverQueryEngine:
    # OpenAI-compatible local model & embedder respect OPENAI_* env-vars
    from llama_index.llms.openai import OpenAI
    llm = OpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-nano"),
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "http://localhost:8008/v1")
    )

    embed_model = OpenAIEmbedding(
        model_name=os.getenv("EMBED_MODEL", "text-embedding-3-small")
    )

    graph_store = get_graph_store()

    # Wrap existing KG – no documents needed
    index = PropertyGraphIndex.from_existing(
        property_graph_store=graph_store,
        llm=llm,
        embed_model=embed_model,
    )


    # `include_text=True` lets the engine generate richer answers
    return index.as_query_engine(include_text=True)


# ─────────────────────────  FastAPI hooks  ─────────────────────────
@app.on_event("startup")
def _startup():
    global _graph_store, _query_engine
    try:
        _graph_store = get_graph_store()
        _query_engine = get_query_engine()
    except Exception as exc:  # pragma: no cover – impossible to unit-test here
        logger.error("Query-Service startup failed: %s", exc)
        raise


# ─────────────────────────── Endpoints ─────────────────────────────
@app.get("/query", response_model=QueryResponse)
def query(question: str = Query(..., min_length=3)):
    """
    Natural-language QA over the Neo4j knowledge-graph.
    """
    if _query_engine is None:
        raise HTTPException(500, "Query engine not initialised")

    try:
        answer_obj = _query_engine.query(question)
        # Llama-Index returns a Response object that casts to str
        answer_text = str(answer_obj)
    except Exception as exc:
        raise HTTPException(502, f"Query failed: {exc}") from exc

    return QueryResponse(answer=answer_text)


@app.get("/healthz")
def health():
    return {"status": "ok"}


# ────────────────────────── Local launch  ──────────────────────────
if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=False)

