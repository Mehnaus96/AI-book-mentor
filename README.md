# BookMentor AI — Full-Stack AI Learning Platform

> **Read Less Passively. Understand More Deeply.**

BookMentor AI is a full-stack RAG-powered reading companion, adaptive AI tutor, hybrid recommendation engine, knowledge explorer, learning analytics dashboard, and isolated AI Security Lab.

## Key Capabilities

1. **My Library** — Upload real `PDF`, `EPUB`, `TXT`, and `Markdown` books (up to 30 MB). Extracts real text, preserves PDF TOC chapters & exact page numbers (never fabricates page numbers for reflowable EPUB/TXT/MD), chunks text with overlap, computes vector embeddings, and extracts core concepts.
2. **AI Book Assistant** — Multi-thread RAG chat scoped to a single book, multiple books, or your entire library. Supports SSE streaming, relevance checks, clickable inline citations, and expandable retrieved passages.
3. **Teach Me Mode** — Five-stage adaptive tutoring (`Simple Explanation` → `Deep Explanation` → `Real-World Example` → `Test Your Understanding` interactive quiz + evaluator → `Practical Application`).
4. **Summarization Engine** — Generates short, detailed, chapter-wise, key takeaways, arguments, practical lessons, **strictly verbatim verified quotations**, and interactive flip flashcards. Exports directly to **Markdown** and **PDF** (ReportLab).
5. **Hybrid Recommendations** — Combines embedding cosine similarity, category metadata matching, explored concepts, and explicit feedback (like/dislike/save/mark read/1–5 rating). Honestly reports when collaborative filtering lacks sufficient multi-user interaction data.
6. **Knowledge Explorer** — Interactive SVG concept graph linking books, categories, and extracted concepts with cross-book shared-concept detection and multi-author perspective comparison.
7. **Learning Analytics** — Real metrics & Recharts visualizations queried strictly from persisted SQLite/PostgreSQL events.
8. **AI Security Lab** — Isolated red-team testing sandbox separated from production user data. Evaluates Prompt Injection, RAG Poisoning, Cross-Account Data Leakage, and Hallucination/Citation defenses in Vulnerable vs Hardened side-by-side comparison mode.
9. **Modular AI Providers & Privacy** — Works offline out of the box with local 384-d feature-hashed TF-IDF vector embeddings and Local Extractive Mode, and supports **Local Ollama** and any **OpenAI-compatible API** with server-side encrypted API keys and an explicit external data consent gate.

## Architecture Overview

```mermaid
flowchart LR
    UI["React + TypeScript + Tailwind + Recharts"] --> API["FastAPI REST + SSE Backend"]
    API --> AUTH["JWT + bcrypt + Rate Limit"]
    API --> ING["Ingestion Service (PyMuPDF / ebooklib / MD / TXT)"]
    ING --> VEC["Vector Store (ChromaDB / SQLite+NumPy Cosine)"]
    API --> RAG["RAG Pipeline + Citation Verifier"]
    RAG --> VEC
    RAG --> LLM["Modular LLM Layer (Extractive / Ollama / OpenAI-Compatible)"]
    API --> DB["SQLAlchemy ORM (SQLite dev / PostgreSQL prod)"]
    API --> SEC["Isolated AI Security Lab Sandbox"]
```

## Project Structure

```text
bookmentor-ai/
├── backend/
│   ├── app/
│   │   ├── api/routes/       # Auth, preferences, dashboard, books, assistant, teach, summaries, discovery, security
│   │   ├── core/             # Settings, JWT/bcrypt/secret encryption, rate limiting, logging
│   │   ├── db/               # SQLAlchemy Base & Session
│   │   ├── models/           # 18 relational ORM models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # Business logic: ingestion, embeddings, vector store, LLM, RAG, teach, summary, rec, knowledge, security lab
│   │   └── main.py           # FastAPI application entrypoint
│   ├── tests/test_api.py     # End-to-end pytest suite covering Phases 1-6
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/       # Layout sidebar & safe Markdown renderer
│   │   ├── context/          # AuthContext
│   │   ├── lib/api.ts        # Authenticated fetch & export helpers
│   │   ├── pages/            # All 10 platform sections + Auth page
│   │   └── App.tsx
│   └── package.json
├── .env.example
└── docker-compose.yml
```

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API docs: http://127.0.0.1:8000/docs  
Health check: http://127.0.0.1:8000/api/v1/health

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, register an account, and upload a book — or click **Import Starter Guides** inside **My Library** to ingest 3 real Markdown study guides through the full processing pipeline.

### 3. Running Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 4. Production Deployment Notes

- Set a strong random `SECRET_KEY` and point `DATABASE_URL` to PostgreSQL (`postgresql+psycopg://user:pass@host:5432/bookmentor`).
- On Python 3.11–3.13 environments, `chromadb` installs natively as the primary vector engine; on Python 3.14 environments without a prebuilt ChromaDB wheel, BookMentor AI automatically uses its mathematically equivalent NumPy cosine vector index persisted in SQLite (`embeddings_meta.vector_json`) and reports the active engine transparently via `/api/v1/health`.
- Configure `OLLAMA_BASE_URL` or `OPENAI_API_KEY` via `.env` or per-user inside **Settings**.
