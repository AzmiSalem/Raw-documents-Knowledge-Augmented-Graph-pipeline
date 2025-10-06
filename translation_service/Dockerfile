# ──────────────────────────────────────────
# Translation service – will eventually call a local LLM
# ──────────────────────────────────────────
FROM python:3.10-slim

WORKDIR /app

RUN pip install --no-cache-dir \
        fastapi \
        python-multipart \
        uvicorn[standard] \
        openai

COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

