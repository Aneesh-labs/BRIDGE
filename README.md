# PROJECT BRIDGE

> **Your knowledge. Reconstructed for understanding.**

PROJECT BRIDGE is an AI-native adaptive educational environment built on a three-layer architecture and orchestrated by **BLOL (BRIDGE Learning Operations Language)**. Students upload their own learning materials (PDF, DOCX, Markdown, images), analyze them into structured knowledge, explore formulas and concepts, and practice with grounded MCQs.

---

## Architecture Overview

BRIDGE separates raw sources, structured knowledge, and interactive learning into three layers:

1. **Layer 1 — Original Material Layer:** Immutable source documents, metadata, and user ownership.
2. **Layer 2 — Universal Learning Representation (ULR):** Format-independent structured educational knowledge (sections, concepts, formulas, definitions, summaries) with source provenance.
3. **Layer 3 — Learning Experience Layer:** Explanations, assessments, multi-PDF practice, and concept exploration powered by ULR, Gemini, and BLOL.

### BLOL Compiler & Execution Pipeline

```text
BLOL Source -> Lexer -> Parser -> AST -> Semantic Validator -> Type Resolver -> Typed AST
  -> Execution Planner -> Immutable Execution Plan -> Permission & Capability Checks
  -> Execution Engine -> Registered Handlers -> AIProvider / Deterministic Tools
  -> OutputValidator -> StorageBackend
```

Deep specifications live in [docs/architecture-overview.md](docs/architecture-overview.md) and [docs/bridge-language/language-specification-v0.1.md](docs/bridge-language/language-specification-v0.1.md).

---

## Tech Stack

- **Frontend:** Vue 3, TypeScript, Vite, Pinia, Vue Router, KaTeX (Vercel: `https://aneeshbridge.vercel.app`)
- **Backend:** Python, FastAPI, SQLAlchemy 2.x (async), Alembic, Pydantic (Render: `https://bridge-1-dsz5.onrender.com`)
- **Database:** PostgreSQL on Neon (`asyncpg` with SSL parameter handling)
- **AI:** Google Gemini Developer API (`google-genai`) with dynamic model discovery/qualification, `ThinkingConfig(thinking_budget=0)`, and versioned educational prompt templates

---

## Key Features (Stage 5.5)

- **Authentication & Ownership:** JWT-based registration, login, and session restoration (`/api/v1/auth/*`) with owner-scoped materials and learning records.
- **Material Ingestion:** Upload PDF, DOCX, Markdown, or image notes (`POST /api/v1/materials/upload`) with text extraction and hierarchical sectioning.
- **3-Role Analyse Notes Pipeline (`POST /api/v1/learn/analyze-notes`):** Runs concurrent `asyncio.gather` Gemini calls per material to persist:
  - Structured chapter summary (`MaterialSummary`)
  - Curated LaTeX formulas, definitions, and concepts (`MaterialKnowledge`)
  - 50 grounded MCQs (`MaterialQuizBank`, generated in two parallel 25-question batches)
- **Knowledge Library & Explore Concepts (`GET /api/v1/ulr/concepts`):** Displays Gemini-curated formulas, definitions, summaries, concept prerequisites/links, and an interactive Kinematics SVG plotter.
- **Multi-PDF Practice (`POST /api/v1/learn/practice/session`):** Select 1–3 analyzed PDFs and `10 / 20 / 30 / 50` questions for instant practice drawn from pre-curated PostgreSQL question banks, with zero-error KaTeX math rendering (`KatexFormula` + `RichMathText`).
- **BLOL Runtime:** Supports `EXPLAIN`, `DEFINE`, and `QUIZ` operations through `LearningOrchestrator`, `OutputValidator`, and `DeterministicFakeProvider` (for offline tests) or `GeminiAIProvider` (for live execution).

---

## Repository Structure

```text
backend/
  app/
    ai/               # Gemini provider, model registry, versioned prompt templates
    api/routes/       # FastAPI routes (auth, health, ingestion, learn, ulr, revision, ai_status)
    bridge_language/  # BLOL lexer, parser, AST, validator, planner, execution engine
    core/             # Config, logging, exceptions, performance tracing
    db/               # SQLAlchemy async models, session/SSL config, repositories
    ingestion/        # Document extractors & hierarchical section intelligence
    services/         # DocumentAnalysisService, LearningAPIService, LearningOrchestrator, ULR query
    ulr/              # ULR builder & provenance models
  alembic/            # Database migrations
  tests/              # Backend pytest suite
frontend/
  src/
    components/       # AppShell, KatexFormula, RichMathText, ToastContainer
    services/         # Typed API client (VITE_API_BASE_URL)
    stores/           # Pinia app & auth store
    styles/           # Light/Dark design tokens & global CSS
    views/            # Dashboard, Materials, Library, Explore, Practice, Revision, Settings, Auth
docs/                 # Architecture specs, audits, deployment guides
scripts/              # Health check & utility scripts
```

---

## Local Setup & Verification

### Backend

```bash
pip install -r requirements.txt
cp .env.example .env
# Configure DATABASE_URL, GEMINI_API_KEY, and JWT_SECRET_KEY in .env

uvicorn app.main:app --app-dir backend --reload
python -m pytest -q
python scripts/blol_health_check.py
```

### Frontend

```bash
cd frontend
npm install
npm run dev

# Verification
npm run typecheck
npm run lint
npm run test
npm run build
```

---

## Deployment

- **Frontend (Vercel):** Set Root Directory to `frontend`, Build Command to `npm run build`, Output Directory to `dist`, and `VITE_API_BASE_URL` to `https://bridge-1-dsz5.onrender.com/api/v1`.
- **Backend (Render):** Start command `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT` with `ENVIRONMENT=production`, `DATABASE_URL`, `GEMINI_API_KEY`, and `JWT_SECRET_KEY`.
- **Database (Neon):** PostgreSQL pooled connection string; `backend/app/db/session.py` and `backend/alembic/env.py` handle `asyncpg` SSL parameters automatically.
