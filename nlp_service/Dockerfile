# ──────────────────────────────────────────
# NLP service – spaCy 3.5 + Coreferee, pydantic v1
# ──────────────────────────────────────────
FROM python:3.10-slim

ARG SPACY_VER=3.5.4           # must stay <3.7 until Coreferee adds support
ARG MODEL_VER=3.5.0           # matching language-model wheel

WORKDIR /app

# system libs needed by spaCy / coreferee
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc g++ build-essential curl && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "numpy<2.0.0"

# pydantic-v1 stack + FastAPI
RUN pip install --no-cache-dir \
        "pydantic<2.0" \
        fastapi \
        python-multipart \
        uvicorn[standard]

# spaCy & Coreferee
RUN pip install --no-cache-dir \
        "spacy==$SPACY_VER" \
        coreferee && \
    python -m spacy download en_core_web_lg && \
    python -m coreferee install en

COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

