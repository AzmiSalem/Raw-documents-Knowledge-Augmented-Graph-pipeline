# **KAG – Knowledge-Augmented Graph pipeline**

> End-to-end micro-service stack that turns **raw documents** (PDF, DOCX, TXT, …) into a searchable **Neo4j knowledge-graph** and answers natural-language questions via a (local) LLM.

---

## ✨ What it does

1. **Upload** – Orchestrator accepts any common document, sends it to **Dockling** and gets plain text back.
2. **Translate** – Text is normalised to English with a tiny GPT-2-derived model.
3. **NLP** – spaCy + Coreferee resolves coreference and extracts entities.
4. **Relation extract** – Relik + Llama-Index writes a property graph into **Neo4j**.
5. **Query** – A RetrieverQueryEngine on top of the graph answers free-form questions.
6. **Local LLM** – All calls go through an *OpenAI-compatible* LocalAI instance, so you can test the whole pipeline on a laptop.

<p align="center">
  <img src="./flowchart.png" alt="Flowchart of service interactions" width="720">
</p>

---

## ⚙️ Project structure

```
kag/
├── orchestrator_service/     # entry-point API, handles pipeline
├── translation_service/      # async OpenAI-compatible MT
├── nlp_service/              # spaCy + Coreferee (pydantic-v1)
├── relation_service/         # Relik, Llama-Index, Neo4j insert
├── query_service/            # NL → KG Q&A
├── gui/                      # small Tk client
│   ├── kg_client_gui.py
│   └── setup_venv.sh         # quick venv for the GUI
├── flowchart.py              # renders docs/flowchart.png
├── models/                   # cached LocalAI weights (git-ignored)
├── docker-compose.yml
├── .env                      # root env-vars (git-ignored)
└── README.md
```

---

## 🚀 Quick start

### 1  Clone & add secrets

```bash
git clone https://gitlab.lrz.de/didactic-physics-ai/kag.git
cd kag
cp .env.example .env          # fill in OPENAI_API_KEY etc.
```

All `.env*` files are *git-ignored*.

### 2  Build & run the stack

```bash
docker compose pull         # first time: pull LocalAI & Neo4j images
docker compose up --build   # one-liner to run every service
```

### 3  Try it – command-line

```bash
curl -X POST -F file=@sample.pdf http://localhost:8010/documents
# → returns {job_id:"..."}
curl http://localhost:8010/documents/<job_id>
curl "http://localhost:8010/query?question=Who discovered the isotope?"
```

### 4  Try it – desktop GUI

```bash
./scripts/setup_venv.sh
source .venv/bin/activate
python gui/kg_client_gui.py
```

Upload files, watch status live, ask questions – all from a minimal Tk window.

---

## 🛠️ Requirements

* Docker ≥ 24 & docker-compose plugin
* CPU with AVX2 (for LocalAI) – **no GPU required**
* (Optional) Python 3.9+ for the GUI

---

## 🧩 How the services talk

| Step  | Route                                   | Method           | Description              |
| ----- | --------------------------------------- | ---------------- | ------------------------ |
| **1** | `Client → Orchestrator /documents`      | `POST multipart` | Upload document          |
| **2** | `Orchestrator → Dockling /parse`        | `POST multipart` | Extract text             |
| **3** | `Orchestrator → Translation /translate` | `POST JSON`      | Source → English         |
| **4** | `Orchestrator → NLP /extract`           | `POST JSON`      | Coref + entities         |
| **5** | `Orchestrator → Relation /insert`       | `POST JSON`      | Relations → Neo4j        |
| **6** | `Client → Orchestrator /query`          | `GET`            | Ask a question           |
| **7** | `Orchestrator ↔ Query Service /query`   | `GET`            | NL → answer              |
| **8** | `Query Service ↔ Neo4j`                 | bolt             | Graph traversal / Cypher |

---

## 🔧 Configuration

Everything is env-driven.
Most users only touch `OPENAI_API_KEY`, `NEO4J_PASSWORD`, and maybe `MODEL_URL`.

| Var               | Default                    | Used by          | Notes                             |
| ----------------- | -------------------------- | ---------------- | --------------------------------- |
| `OPENAI_BASE_URL` | `http://local-llm:8008/v1` | all services     | Points SDK at LocalAI             |
| `OPENAI_API_KEY`  | `local-key`                | all              | Dummy but required                |
| `NEO4J_URL`       | `bolt://neo4j:7687`        | relation / query | Container hostname                |
| `MODEL_URL`       |                            | local-llm        | change to any GGUF / HF URL < 1 B |

---

## 📚 Usage examples

<details>
<summary>Python one-liner (requests)</summary>

```python
import requests, time, pathlib

doc = pathlib.Path("sample.pdf").read_bytes()
jid = requests.post("http://localhost:8010/documents",
                    files={"file": ("sample.pdf", doc, "application/pdf")}).json()["job_id"]

while True:
    info = requests.get(f"http://localhost:8010/documents/{jid}").json()
    print(info)
    if info["status"] in ("done", "failed"):
        break
    time.sleep(3)

ans = requests.get("http://localhost:8010/query",
                   params={"question": "Summarise the key findings."}).json()["answer"]
print(ans)
```

</details>

---

## 👥 Authors

* **Steffen Steinert**
* **Azmi Salem**

---

## ⚖️ License

MIT – see [`LICENSE`](./LICENSE).

