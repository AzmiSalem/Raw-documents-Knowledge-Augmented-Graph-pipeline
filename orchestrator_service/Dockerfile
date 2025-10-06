# ──────────────────────────────────────────
# Orchestrator: light, no ML libraries
# ──────────────────────────────────────────
FROM python:3.10-slim

WORKDIR /app

# only pydantic-v2 ecosystem needed
RUN pip install --no-cache-dir \
        fastapi \
        python-multipart \
        uvicorn[standard] \
        httpx

COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

