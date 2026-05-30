# HDA Image Intelligence System

**Intelligent archive image engine** for the HDA (Historical Document Archive) platform. Upload photos, detect faces, store embeddings, label people, cluster unknown faces, and search by person or metadata.

**Version:** 2.0.0  
**Status:** Verified working (12/12 system checks)

---

## Table of contents

1. [What this system does](#what-this-system-does)
2. [Features completed](#features-completed)
3. [Software & technology stack](#software--technology-stack)
4. [System requirements](#system-requirements)
5. [Project structure](#project-structure)
6. [Installation](#installation)
7. [Running the application](#running-the-application)
8. [Configuration (.env)](#configuration-env)
9. [API reference](#api-reference)
10. [User interface screens](#user-interface-screens)
11. [AI pipeline](#ai-pipeline)
12. [Verification & testing](#verification--testing)
13. [Planned future work](#planned-future-work)
14. [Troubleshooting](#troubleshooting)

---

## What this system does

| Capability | Description |
|------------|-------------|
| **Image archive** | Upload JPG/PNG/TIFF/BMP; organized under `storage/images/YYYY/MM/` |
| **Duplicate control** | SHA-256 exact match + perceptual hash near-duplicate detection |
| **Face detection** | Finds faces with bounding boxes and confidence scores |
| **Face embeddings** | 512-dimensional vectors stored in Qdrant for similarity search |
| **Person labeling** | Manually assign faces to named persons |
| **AI suggestions** | After one label, suggests similar unlabeled faces |
| **Auto clustering** | Groups unknown faces into suggested person clusters |
| **Search** | By person, multi-person, metadata, combined free text, similar face |
| **Metadata** | Year, event, place, description, notes, tags |
| **Batch queue** | Optional Celery + Redis for background processing |

---

## Features completed

Aligned with the HDA development plan:

| Phase | Feature | Status |
|-------|---------|--------|
| 1 | Project foundation (FastAPI + React) | Done |
| 2 | Database schema (images, persons, faces, tags) | Done |
| 3 | Image storage + thumbnails + dedupe | Done |
| 4 | Face detection | Done |
| 5 | Face embeddings in Qdrant | Done |
| 6 | Person clustering | Done |
| 7 | Manual labeling + suggestions | Done |
| 8 | Search engine | Done |
| 9 | Metadata system | Done |
| 10 | Celery + Redis batch processing | Done (optional) |
| 11 | GPU acceleration | Config ready (`USE_GPU=true`) |
| 12 | Frontend UI (6 screens) | Done |
| 13 | Electron desktop app | Not started |
| 14 | Advanced AI (captioning, semantic search) | Not started |
| 15 | HDA module integration | Not started |

### Recent improvements (v3.0 - Premium Archival Features)

- **🪄 Local AI Face Restoration**: Built-in OpenCV-based face restoration pipeline (2x Super-Resolution interpolation + Bilateral Skin Artifact Smoothing + High-Pass Gaussian Sharpening) with 1-click sparkles trigger to repair old blurry photo scans instantly.
- **🗂️ Batch Archival Operations**: Glassmorphic sliding bottom drawer in the Image Gallery with multi-select overlay to batch update tags, event, location, and approximate year across 50+ photos at once.
- **🖥️ Docked, Zero-Page-Scroll Person Explorer**: Redesigned Person Explorer page with scroll-locked docked lists, horizontal sliding tab selectors (Verified Faces vs. AI Suggestions), and sidebar-docked Unlabeled Clusters to maximize screen space.
- **🖼️ Real Photo Avatars**: Dynamic avatar serving in the sidebar list of people showing their actual face photo crop, with a graceful letter fallback.
- **⚙️ Dynamic Coordinate Crop Pipeline**: Fully coordinate-driven dynamic serving endpoint (`GET /api/v1/images/face-crop/{face_id}`) making image displays lightning-fast and structurally bulletproof on all mobile/desktop formats.
- **🧹 Architecture Cleanup**: Removed deprecated fake pixel-hash pipelines and obsolete experimental visual network files.

---

## Software & technology stack

### Backend (Python)

| Software | Purpose | Version (min) |
|----------|---------|----------------|
| **Python** | Runtime | 3.10+ (tested on 3.12) |
| **FastAPI** | REST API framework | 0.110+ |
| **Uvicorn** | ASGI server | 0.27+ |
| **SQLAlchemy** | ORM / database access | 2.0+ |
| **PostgreSQL** | Production database (optional) | 14+ |
| **SQLite** | Default dev database | built-in |
| **Qdrant Client** | Vector database (face embeddings) | 1.7+ |
| **OpenCV** | Image I/O (via InsightFace dependency stack) | 4.8+ |
| **ONNX Runtime** | Inference backend used by InsightFace | 1.16+ |
| **InsightFace** | Face detection + 512-d embeddings (**required**) | 0.7.3 |
| **Pillow** | Thumbnails | 10+ |
| **ImageHash** | Perceptual duplicate detection | 4.3+ |
| **Celery** | Background task queue | 5.3+ |
| **Redis** | Celery broker/result backend | 5.0+ |
| **Pydantic** | Settings & validation | 2.0+ |
| **psycopg2-binary** | PostgreSQL driver | 2.9+ |

### Frontend (JavaScript)

| Software | Purpose | Version |
|----------|---------|---------|
| **Node.js** | Runtime | 18+ |
| **React** | UI framework | 19.x |
| **Vite** | Build tool / dev server | 8.x |
| **Axios** | HTTP client | 1.16+ |
| **react-dropzone** | Drag-and-drop upload | 15+ |
| **lucide-react** | Icons | 1.16+ |

### AI models (InsightFace pack under `/models`)

| Path | Purpose | Size |
|------|---------|------|
| `models/models/buffalo_l/` | Detector + recognition ONNX pack (auto-download) | ~300 MB |

Run `scripts/download_models.py` after InsightFace is installed; first run downloads this pack.

### Optional infrastructure

| Software | When needed |
|----------|-------------|
| **PostgreSQL** | Production / multi-user |
| **Qdrant Server** | When `QDRANT_MODE=server` |
| **Redis** | When `USE_ASYNC_PROCESSING=true` |
| **NVIDIA CUDA** | When `USE_GPU=true` |
| **Visual C++ Build Tools** | Only if not using `scripts/install_insightface.py` wheel on Windows |

---

## System requirements

### Minimum (development)

- Windows 10/11, Linux, or macOS
- 8 GB RAM
- 2 GB free disk (models + storage)
- Python 3.10+
- Node.js 18+

### Recommended (production archive)

- 16 GB+ RAM
- NVIDIA GPU + CUDA (optional, faster batch processing)
- PostgreSQL 14+
- Redis 6+
- SSD storage for images

---

## Project structure

```
Image Intelligence System/
├── backend/                 # FastAPI application
│   ├── main.py              # App entry point
│   ├── requirements.txt     # Python dependencies
│   ├── api/routes/          # upload, images, persons, search, clustering
│   ├── core/                # config, database, schema upgrades
│   ├── models/domain.py     # SQLAlchemy tables
│   ├── services/            # face AI, Qdrant, clustering, duplicates
│   └── worker/              # Celery tasks
├── frontend/                # React + Vite SPA
│   └── src/pages/           # Dashboard, Upload, Gallery, Detail, Persons, Search
├── models/                  # AI model files
├── storage/                 # Runtime data (images, DB, Qdrant)
│   ├── images/
│   ├── thumbnails/
│   ├── face_crops/
│   ├── hda_archive.db       # SQLite (default)
│   └── qdrant_data/
├── logs/                    # Application logs (created on start)
├── scripts/
│   ├── install_insightface.py   # InsightFace pip / Windows wheel
│   ├── download_models.py       # buffalo_l pack (InsightFace)
│   ├── verify_system.py         # Health checks
│   ├── start_backend.ps1
│   ├── start_frontend.ps1
│   └── start_celery_worker.ps1
├── .env.example             # Configuration template
└── README.md                # This file
```

---

## Installation

### 1. Clone / open project

```powershell
cd "J:\Image Intelligence System"
```

### 2. Backend setup

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
cd ..
```

### 3. Install InsightFace + download model pack

**Windows (no MSVC):** use the helper script (downloads a pre-built wheel for Python 3.10–3.12):

```powershell
backend\venv\Scripts\python.exe scripts\install_insightface.py
```

Stop **uvicorn** and other Python processes using this venv first — otherwise you may see `Access is denied` on `cv2.pyd`.

Then download the **buffalo_l** pack:

```powershell
backend\venv\Scripts\python.exe scripts\download_models.py
```

**Linux / macOS** (or Windows with MSVC): `pip install -r requirements.txt` usually installs InsightFace from PyPI; still run `download_models.py` for weights.

### 4. Configuration

```powershell
copy .env.example .env
# Edit .env if using PostgreSQL, Redis, or GPU
```

### 5. Frontend setup

```powershell
cd frontend
npm install
copy .env.example .env
cd ..
```

### 6. Verify installation

```powershell
backend\venv\Scripts\python.exe scripts\verify_system.py
```

Expected: **12/12 checks passed**

---

## Running the application

### Terminal 1 — Backend (port 8000)

```powershell
.\scripts\start_backend.ps1
```

Or manually:

```powershell
cd backend
..\backend\venv\Scripts\uvicorn.exe main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://localhost:8000/docs  
- Health: http://localhost:8000/

### Terminal 2 — Frontend (port 5173)

```powershell
.\scripts\start_frontend.ps1
```

Open: **http://localhost:5173**

### Optional — Celery worker (batch AI)

Requires Redis running, and `USE_ASYNC_PROCESSING=true` in `.env`:

```powershell
.\scripts\start_celery_worker.ps1
```

Upload with background processing:

```
POST /api/v1/upload/single?async_process=true
```

Poll task status:

```
GET /api/v1/upload/task/{task_id}
```

---

## Configuration (.env)

Copy `.env.example` to `.env` in the project root.

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | SQLite path | Use `postgresql://user:pass@host/db` for production |
| `QDRANT_MODE` | `local` | `local` or `server` |
| `QDRANT_URL` | `http://localhost:6333` | Remote Qdrant URL |
| `INSIGHTFACE_MODEL` | `buffalo_l` | InsightFace model pack |
| `MIN_FACE_CONFIDENCE` | `0.5` | Detection threshold |
| `USE_GPU` | `false` | Enable CUDA for InsightFace/ONNX |
| `USE_PERCEPTUAL_HASH` | `true` | Near-duplicate detection |
| `USE_ASYNC_PROCESSING` | `false` | Queue uploads to Celery |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker |
| `CLUSTER_SIMILARITY_THRESHOLD` | `0.55` | Clustering sensitivity |

Frontend (`frontend/.env`):

| Variable | Default |
|----------|---------|
| `VITE_API_URL` | `http://localhost:8000/api/v1` |

---

## API reference

Base URL: `http://localhost:8000/api/v1`

### Upload

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/upload/health` | AI model status |
| POST | `/upload/single` | Upload one image |
| POST | `/upload/batch` | Upload multiple images |
| GET | `/upload/task/{id}` | Celery task status |

### Images

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/images/` | List images (paginated) |
| GET | `/images/{id}` | Image detail + faces |
| PUT | `/images/{id}/metadata` | Update metadata/tags |
| GET | `/images/{id}/file` | Full image file |
| GET | `/images/{id}/thumbnail` | Thumbnail |
| DELETE | `/images/{id}` | Delete image |
| GET | `/images/stats/dashboard` | Dashboard statistics |

### Persons

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/persons/` | List all persons |
| POST | `/persons/` | Create person |
| PUT | `/persons/{id}` | Update person |
| POST | `/persons/label` | Label face → person |
| GET | `/persons/{id}/suggestions` | Similar unlabeled faces |
| GET | `/persons/{id}/faces` | Faces for a person |

### Search

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/search/person?name=` | Images containing person |
| GET | `/search/multi-person?names=` | Multi-person (comma-separated) |
| GET | `/search/metadata` | Filter by place/event/year/tag |
| GET | `/search/combined?q=` | Free-text combined search |
| GET | `/search/similar-face?face_id=` | Vector similarity search |

### Clustering

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/clustering/unlabeled` | Auto-grouped unknown faces |
| POST | `/clustering/assign` | Label cluster as person |

---

## User interface screens

| Screen | Route (in-app) | Functions |
|--------|----------------|-----------|
| **Dashboard** | dashboard | Stats, recent images |
| **Upload** | upload | Drag-and-drop single/batch upload |
| **Gallery** | gallery | Browse all images |
| **Image Detail** | detail | View image, edit metadata, label faces |
| **Person Explorer** | persons | Persons list, suggestions, unknown clusters |
| **Smart Search** | search | Person, metadata, combined queries |

---

## AI pipeline

```
Upload image
    ↓
Save to storage/images/YYYY/MM/
    ↓
SHA-256 + perceptual hash duplicate check
    ↓
Generate thumbnail (Pillow)
    ↓
Face AI (InsightFace — detection + embeddings)
    ↓
Crop faces → storage/face_crops/
    ↓
512-d embedding → Qdrant (cosine similarity)
    ↓
Face rows → SQLite/PostgreSQL
```

**Important:** InsightFace must be installed and **buffalo_l** prepared (`scripts/download_models.py`). There is no alternate detector/embedder in this codebase.

If InsightFace or weights are missing, upload returns HTTP 503 with instructions.

---

## Verification & testing

### Automated check

```powershell
backend\venv\Scripts\python.exe scripts\verify_system.py
```

Checks: config, database, InsightFace + buffalo_l folder, Qdrant, API routes.

### Manual API test

```powershell
# Health
curl http://localhost:8000/

# Upload test image
curl -X POST http://localhost:8000/api/v1/upload/single -F "file=@photo.jpg"
```

### Frontend production build

```powershell
cd frontend
npm run build
```

### Verified results

| Check | Result |
|-------|--------|
| Backend API `/` | `"ai": { "backend": "insightface", ... }` when ready |
| Upload endpoint | Works after InsightFace + buffalo_l |
| Frontend `npm run build` | Success |
| verify_system.py | All checks including InsightFace pack directory |

---

## Planned future work

- **Electron** desktop app (`HDA Archive.exe`)
- **PostgreSQL** migration for production
- **Image captioning** (BLIP / Florence-2)
- **Semantic search** (natural language queries)
- **Relationship graph** (people ↔ documents ↔ events)
- **HDA integration** (OCR, audio, translation modules)

---

## Troubleshooting

### `AI models not loaded` or InsightFace errors on upload

1. Install InsightFace:

```powershell
backend\venv\Scripts\python.exe scripts\install_insightface.py
```

2. Download **buffalo_l**:

```powershell
backend\venv\Scripts\python.exe scripts\download_models.py
```

Confirm folder exists: `models/models/buffalo_l/` (created when InsightFace prepares the pack).

### `Access is denied` / `WinError 5` on `cv2.pyd` during install

Another process has OpenCV locked (often **uvicorn** or a terminal running the backend). Stop those processes, then run `install_insightface.py` again. The wheel is cached under `scripts/_wheel_cache/` if you need to retry manually.

### InsightFace won't install on Windows

Use **`scripts/install_insightface.py`** (pre-built wheel for Python 3.10–3.12 x64). Alternatively install [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/), then:

```powershell
pip install insightface==0.7.3
```

### Wrong person matches / bad search

Delete old test data (may contain pre-v2 fake embeddings):

```powershell
Remove-Item storage\hda_archive.db
Remove-Item -Recurse storage\qdrant_data
```

Restart backend (tables recreated automatically).

### Celery / async upload fails

1. Install and start **Redis**
2. Set `USE_ASYNC_PROCESSING=true` in `.env`
3. Run `.\scripts\start_celery_worker.ps1`

### Frontend can't reach API

Check `frontend/.env`:

```
VITE_API_URL=http://localhost:8000/api/v1
```

### Qdrant lock error on Windows

Stop all backend/uvicorn processes, delete `storage/qdrant_data/.lock`, restart.

---

## License & project

Part of the **HDA (Historical Document Archive)** platform.  
Core intelligence layer for archive images, people relationships, and historical photo search.

---

*Document generated for HDA Image Intelligence System v2.0.0*
