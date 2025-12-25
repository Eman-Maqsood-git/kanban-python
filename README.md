Kanban Ideas API (Python)

A simple Kanban-style board API for capturing and organizing project ideas.

Features
- Create, read, update, delete ideas (Backlog → In Progress → Done)
- Tagging, priority
- Aggregation endpoints (ideas per stage, top tags)
- Semantic search backed by Qdrant (vector DB)
- Activity logging to Redis Streams (created, updated, stage_changed, deleted)
- MongoDB for primary storage
- Fully containerized with Docker Compose

Quick start (Docker Compose)

1) Build and start services (API, MongoDB, Qdrant, Redis):

```bash
docker-compose up --build
```

2) The API will be available at http://localhost:8000
- Open interactive docs: http://localhost:8000/docs

Run tests (local/dev environment)

```bash
# from project root
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q tests/test_services.py
```

Environment variables (optional)
- MONGO_URI (default: mongodb://mongo:27017/kanban)
- QDRANT_URL (default: http://qdrant:6333)
- REDIS_HOST (default: redis)
- EMBEDDING_DIM (default: 384 for sentence-transformers model; fallback uses smaller dim)

API Endpoints (summary)

- POST /ideas
  - Body: {"title": str, "description": str (opt), "tags": [str], "priority": int, "stage": str}
  - Returns: created idea with `id`

- GET /ideas
  - Returns: list of ideas (sorted by priority desc)

- GET /ideas/{idea_id}
  - Returns: single idea

- PATCH /ideas/{idea_id}
  - Body: partial fields to update
  - Returns: updated idea

- DELETE /ideas/{idea_id}
  - Returns: {"ok": true}

- GET /search/?q=...&limit=5
  - Semantic search using Qdrant vectors

- GET /stats/stages
  - Returns counts per stage

- GET /stats/top-tags?limit=10
  - Returns top tags

Postman / Example requests

Create idea (POST /ideas)

```json
{
  "title": "AI-powered task suggestions",
  "description": "Use embeddings to suggest related ideas",
  "tags": ["ai","productivity"],
  "priority": 2,
  "stage": "Backlog"
}
```

Search (GET /search/?q=task+suggestions)

Notes and testing
- The code contains safe fallbacks so the module imports and unit tests run even if optional heavy deps (motor, qdrant-client, sentence-transformers, redis) are not installed. For full functionality install the packages listed in `requirements.txt` and run via Docker Compose.

Next steps / improvements
- Add a Postman collection file for easy import
- Add CI (GitHub Actions) to run tests and linters
- Add authentication/authorization (JWT)
- Small frontend (React) showing the Kanban board

Files changed/added (high level)
- Edited: app/main.py, app/routes.py, app/services.py, app/utils.py
- Edited: app/db/mongo.py, app/db/qdrant.py, app/db/redis.py
- Added: tests/test_services.py, pytest.ini, app/__init__.py, README.md

If you want, I can:
- Add a Postman collection JSON and importable file
- Add a small GitHub Actions workflow
- Wire up a minimal React frontend


