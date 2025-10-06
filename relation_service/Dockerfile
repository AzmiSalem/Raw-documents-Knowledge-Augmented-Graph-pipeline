# ──────────────────────────────────────────
# Relation extraction + Neo4j insert
# ──────────────────────────────────────────
FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
        fastapi \
        python-multipart \
        uvicorn[standard] \
        httpx \
        openai \
        neo4j \
        llama-index-core \
        llama-index \
        llama-index-llms-openai \
        llama-index-graph-stores-neo4j \
        llama-index-extractors-relik

COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

