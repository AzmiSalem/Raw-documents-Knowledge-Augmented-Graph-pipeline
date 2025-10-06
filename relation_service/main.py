#!/usr/bin/env python
# coding: utf-8
"""
Relation-Service
================
POST  /insert   –  Accepts coref-resolved text (+ optional entity list),
                   extracts relations with Relik, and writes them to Neo4j.

The heavy objects (Relik, LLM, Embedder, Neo4j store) are initialised once
at startup so every request is lightweight.

Environment variables expected
------------------------------
NEO4J_URL          bolt://neo4j:7687
NEO4J_USER         neo4j
NEO4J_PASSWORD     password
OPENAI_API_KEY     sk-...
OPENAI_BASE_URL    http://local-llm:8008/v1      (if using a self-hosted model)
"""

from __future__ import annotations

import os
from typing import List, Dict, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

# --- Llama-Index bits --------------------------------------------------------
from llama_index.core import Document, PropertyGraphIndex
from llama_index.extractors.relik.base import RelikPathExtractor
from llama_index.graph_stores.neo4j import Neo4jPGStore
from llama_index.llms.openai import OpenAI
from llama_index.embeddings.openai import OpenAIEmbedding


# ─────────────────────────── FastAPI app ────────────────────────────
app = FastAPI(title="Relation-Service", version="0.1.0")

# ──────────────────────── Pydantic schemas ──────────────────────────
class Entity(BaseModel):
    text: str
    label: str
    start_char: int
    end_char: int


class InsertRequest(BaseModel):
    resolved_text: str = Field(..., description="Text after coreference resolution")
    entities: List[Entity] = Field(default_factory=list)
    document_id: Optional[str] = Field(
        None, description="Optional identifier to upsert/reindex the same doc"
    )


class InsertResponse(BaseModel):
    status: str
    nodes_added: int | None = None
    relationships_added: int | None = None


# ─────────────────── Global (lazy-loaded) resources ──────────────────
graph_store: Neo4jPGStore | None = None
relik: RelikPathExtractor | None = None
llm: OpenAI | None = None
embed_model: OpenAIEmbedding | None = None


@app.on_event("startup")
def _init_components() -> None:
    """
    Connect to Neo4j & load Relik / LLM only once.
    Uses env-vars, so there's **no hard-coded secrets**.
    """
    global graph_store, relik, llm, embed_model

    # 1. Graph store -------------------------------------------------
    graph_store = Neo4jPGStore(
        url=os.environ["NEO4J_URL"],
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ["NEO4J_PASSWORD"],
        refresh_schema=False,
    )

    # 2. Relik relation extractor ------------------------------------
    # Keep config minimal – customise if you need metadata etc.
    relik = RelikPathExtractor(
        model="relik-ie/relik-relation-extraction-large",
        model_config={"skip_metadata": True},
    )

    # 3. LLM & embedding model ---------------------------------------
    # These honour OPENAI_API_KEY and OPENAI_BASE_URL automatically.
    llm = OpenAI(model="gpt-4.1-nano", temperature=0.0)
    embed_model = OpenAIEmbedding(model_name="text-embedding-3-small")

    app.logger.info("Relation-Service startup ✓")


# ───────────────────────────── Helpers ───────────────────────────────
def _index_into_graph(text: str) -> PropertyGraphIndex:
    """
    Build/extend the property-graph index in Neo4j from *text*.
    Returns the (possibly existing) index object so the caller can inspect it.
    """
    # Wrap text in a Llama-Index Document
    doc = Document(text=text)

    # Build or merge into the PG index (duplicate nodes are deduped by Neo4j)
    index = PropertyGraphIndex.from_documents(
        [doc],
        kg_extractors=[relik],          # type: ignore[arg-type]
        llm=llm,
        embed_model=embed_model,
        property_graph_store=graph_store,
        show_progress=False,
    )
    return index


# ─────────────────────────── Endpoints ──────────────────────────────
@app.post("/insert", response_model=InsertResponse)
def insert(req: InsertRequest):
    """
    • Accepts resolved text & entity list (entity list optional – Relik can recreate).  
    • Inserts nodes & relationships into Neo4j.  
    • Responds with basic counts (if available).
    """
    if graph_store is None:  # pragma: no cover – Startup failed
        raise HTTPException(500, "Graph store not initialised")

    try:
        index = _index_into_graph(req.resolved_text)
    except Exception as exc:
        raise HTTPException(502, f"Relation extraction failed: {exc}") from exc

    # Basic feedback – Neo4jPGStore exposes stats on the session object
    stats = getattr(graph_store, "last_query_stats", {})  # Not guaranteed
    return InsertResponse(
        status="ok",
        nodes_added=stats.get("nodes_created"),
        relationships_added=stats.get("relationships_created"),
    )


@app.get("/healthz")
def health():
    return {"status": "ok"}


# ─────────────────────────── Uvicorn boot ───────────────────────────
if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=False)

