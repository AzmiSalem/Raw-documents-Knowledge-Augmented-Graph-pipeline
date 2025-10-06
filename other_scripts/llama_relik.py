#!/usr/bin/env python
# coding: utf-8
"""
Coreference, relation-extraction and Neo4j graph build pipeline.

All runtime dependencies must already be installed (see list above).
"""

import pydantic
print("Pydantic:", pydantic.__version__)
import llama_index
print("LlamaIndex core:", llama_index.__version__)
from llama_index.graph_stores.neo4j.base import Neo4jGraphStore
print("Neo4jGraphStore import ✅")


import json
from pathlib import Path
from datetime import datetime
import os

# ─── Configuration ────────────────────────────────────────────────────────────
language = "en"  # or "en"
file_path = "HarmonicOscillatorWikipedia.txt"
filename = "HarmonicOscillatorWikipedia.txt"

question = (
    "What ist the Steady-state solution?"
)


parent_dir = Path.cwd()
config_path = os.path.join(parent_dir, "config", "config.json")

with open(config_path, encoding="utf-8") as f:
    config = json.load(f)

print("Selected:", file_path)

# ─── Async patching for nested loops ──────────────────────────────────────────
import nest_asyncio
nest_asyncio.apply()

# ─── Neo4j connection ─────────────────────────────────────────────────────────
from llama_index.graph_stores.neo4j import Neo4jPGStore

graph_store = Neo4jPGStore(
    username=config["USER_NAME"],
    password=config["NEO4J_PASSWORD"],
    url=config["NEO4J_URL"],
    refresh_schema=False,
)

# ─── NLP: spaCy + Coreferee load (expects models pre-installed) ───────────────
import spacy
import coreferee  # noqa: F401  (import needed for spaCy pipeline registration)

if language == "de":
    spacy_model = "de_core_news_lg"
else:
    spacy_model = "en_core_web_lg"

coref_nlp = spacy.load(spacy_model)
coref_nlp.add_pipe("coreferee")

def coref_text(text: str) -> str:
    """Resolve coreferences in *text* and return the rewritten string."""
    doc = coref_nlp(text)
    resolved = []
    for token in doc:
        reps = doc._.coref_chains.resolve(token)
        if reps:
            resolved.append(" and ".join(
                t.text if t.ent_type_ == "" else next(e.text for e in doc.ents if t in e)
                for t in reps
            ))
        else:
            resolved.append(token.text)
    return " ".join(resolved)

# ─── Read input file and run coreference ──────────────────────────────────────
with open(file_path, encoding="utf-8") as f:
    article_raw = f.read()

article_coref = coref_text(article_raw)

# ─── Wrap in llama-index Document ─────────────────────────────────────────────
from llama_index.core import Document
documents = [Document(text=article_coref)]

# ─── Relation-extractor & OpenAI setup ────────────────────────────────────────
from llama_index.extractors.relik.base import RelikPathExtractor
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.llms.openai import OpenAI

os.environ["OPENAI_API_KEY"] = config["OPENAI_API_KEY"]

relik = RelikPathExtractor(
    model="relik-ie/relik-relation-extraction-large",
    model_config={"skip_metadata": True},
)
llm = OpenAI(model="gpt-4.1-nano", temperature=0.0)
embed_model = OpenAIEmbedding(model_name="text-embedding-3-small")

# ─── Build the property-graph index in Neo4j ──────────────────────────────────
from llama_index.core import PropertyGraphIndex

documents = [d for d in documents if d.text.strip()]
index = PropertyGraphIndex.from_documents(
    documents,
    kg_extractors=[relik],
    llm=llm,
    embed_model=embed_model,
    property_graph_store=graph_store,
    show_progress=True,
)

# ─── Query helpers ────────────────────────────────────────────────────────────

from llama_index.core.query_engine import RetrieverQueryEngine

retriever = index.as_retriever()
nodes = retriever.retrieve(question)
print("\n--- Retrieved Nodes ---")
for i, node in enumerate(nodes, 1):
    print(f"\nNode {i}:")
    print(f"Score: {node.score:.2f}")
    print(f"Snippet: {node.text[:300]}...")

query_engine = index.as_query_engine(include_text=True)
answer = query_engine.query(question)
print("\n--- Final Answer ---")
print(answer)
