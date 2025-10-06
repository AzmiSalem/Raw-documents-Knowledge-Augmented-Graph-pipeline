# ──────────────────────────────────────────────────────────────
# Dockerfile – Llama-Index / Coreferee / Neo4j pipeline
# Installs German spaCy model *3.5.0* so it stays inside
# Coreferee’s supported range (≤3.5.0).
# ──────────────────────────────────────────────────────────────
FROM python:3.10-slim AS base

# ---- system deps ------------------------------------------------------------
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        git \
        build-essential \
        python3-tk \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# 1️⃣ Pin spaCy 3.5.x
RUN pip install --no-cache-dir "spacy==3.5.4"

# ---- clone & patch Coreferee -------------------------------------------------
RUN git clone https://github.com/richardpaulhudson/coreferee /tmp/coreferee && \
    sed -i '39s/spacy>=3.0.0,<3.6.0/spacy>=3.0.0,<3.8.0/' /tmp/coreferee/setup.cfg && \
    sed -i 's/to_version:             3.3.0/to_version:             3.8.0/g' \
        /tmp/coreferee/coreferee/lang/en/config.cfg && \
    pip install /tmp/coreferee && \
    rm -rf /tmp/coreferee

# ---- Python deps ------------------------------------------------------------
# 1️⃣  Ensure we are on Pydantic v2 *only*
RUN pip uninstall -y pydantic pydantic-core && \
    pip install --no-cache-dir "pydantic>=2.7,<3"

# 2️⃣  LlamaIndex FAMILY – pin every package from the same release train
#     (umbrella ‘llama-index’ already pulls the split-out extras below)
ARG LLAMA_VER=0.12.46
RUN pip install --no-cache-dir \
    "llama-index==$LLAMA_VER" \
    "llama-index-core==$LLAMA_VER" \
    "llama-index-graph-stores-neo4j==0.4.6" \
    "llama-index-instrumentation==0.2.0" \
    "llama-index-llms-openai==0.4.7"

# 3️⃣  spaCy & Coreferee – keep them **both on 3.5**
ARG SPACY_VER=3.5.4          # last 3.5.x patch
ARG MODEL_VER=3.5.0
RUN pip install --no-cache-dir "spacy==$SPACY_VER" && \
    python -m spacy download \
      https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-${MODEL_VER}/en_core_web_lg-${MODEL_VER}-py3-none-any.whl && \
    python -m spacy download \
      https://github.com/explosion/spacy-models/releases/download/de_core_news_lg-${MODEL_VER}/de_core_news_lg-${MODEL_VER}-py3-none-any.whl && \
    python -m coreferee install en && \
    python -m coreferee install de


# ---- workspace --------------------------------------------------------------
WORKDIR /workspace
COPY . /workspace

# ---- runtime env vars -------------------------------------------------------
ENV OPENAI_API_KEY=""
ENV NEO4J_URL=""
ENV NEO4J_PASSWORD=""

CMD ["bash"]

