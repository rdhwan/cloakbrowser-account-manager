# Plan 10 — Docker Hardening

## Goal

Production-ready Docker Compose setup. Hardened images, secrets management,
health checks, volume mounts, Nginx reverse proxy with WebSocket support.

## Scope

Infrastructure only (Dockerfile, docker-compose.yml, nginx config, .env).

## Steps

### 1. Backend Dockerfile — `backend/Dockerfile`

```dockerfile
FROM python:3.12-slim AS base

# Install system deps: playwright browsers, xvnc, KasmVNC
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:0.4 /uv /usr/local/bin/uv

WORKDIR /app

# Deps layer (cached unless pyproject changes)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# App source
COPY . .

# playwright browsers
RUN uv run playwright install chromium --with-deps

# Non-root user
RUN useradd -m -u 1001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/api/v1/health || exit 1

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

`ponytail: --workers 1 — BrowserManager is in-process, not safe to fork. Scale via multiple compose services if needed.`

### 2. Frontend Dockerfile — `frontend/Dockerfile`

```dockerfile
FROM node:22-slim AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS prod
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx/frontend.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

### 3. Nginx config — `nginx/nginx.conf`

```nginx
upstream backend {
    server backend:8000;
}

server {
    listen 80;
    server_name _;

    # Frontend static
    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;
    }

    # Backend API
    location /api/ {
        proxy_pass http://backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # WebSocket: VNC + CDP
    location ~ ^/api/v1/accounts/[^/]+/(vnc|cdp) {
        proxy_pass http://backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600s;   # keep WS alive for long VNC sessions
        proxy_send_timeout 3600s;
    }
}
```

### 4. `docker-compose.yml`

```yaml
services:
  db:
    image: postgres:16-alpine
    restart: unless-stopped
    volumes:
      - pgdata:/var/lib/postgresql/data
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-app}
      POSTGRES_USER: ${POSTGRES_USER:-app}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?required}
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-app}"]
      interval: 10s
      timeout: 5s
      retries: 5

  backend:
    build: ./backend
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - profiles:/data/profiles   # persistent browser profile dirs
    environment:
      DATABASE_URL: postgresql+psycopg://${POSTGRES_USER:-app}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB:-app}
      SECRET_KEY: ${SECRET_KEY:?required}
      ENCRYPTION_KEY: ${ENCRYPTION_KEY:?required}
      DATA_DIR: /data
      FIRST_SUPERUSER: ${FIRST_SUPERUSER:-admin@example.com}
      FIRST_SUPERUSER_PASSWORD: ${FIRST_SUPERUSER_PASSWORD:?required}
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health"]
      interval: 30s
      timeout: 5s
      retries: 3

  nginx:
    image: nginx:1.27-alpine
    restart: unless-stopped
    depends_on:
      backend:
        condition: service_healthy
    ports:
      - "${PORT:-80}:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - ./frontend/dist:/usr/share/nginx/html:ro  # or build in compose
    # ponytail: nginx serves pre-built frontend dist — no separate frontend container needed in prod

volumes:
  pgdata:
  profiles:
```

`ponytail: no Redis, no Celery — BrowserManager in-process is sufficient.`

### 5. `.env.sample` — update

```bash
# DB
POSTGRES_PASSWORD=changeme
POSTGRES_DB=app
POSTGRES_USER=app

# Backend
SECRET_KEY=  # python -c "import secrets; print(secrets.token_hex(32))"
ENCRYPTION_KEY=  # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FIRST_SUPERUSER=admin@example.com
FIRST_SUPERUSER_PASSWORD=changeme

# Port
PORT=80
```

### 6. Health check endpoint

Add to `backend/app/api/routes/health.py`:
```python
from fastapi import APIRouter
router = APIRouter()

@router.get("/health")
def health():
    return {"status": "ok"}
```

Register in `api/main.py`:
```python
from app.api.routes import health
api_router.include_router(health.router)
```

`ponytail: no DB ping in health check — Docker depends_on with pg_isready covers DB startup. App health = process alive.`

### 7. Security hardening checklist

- `SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD` all use `${VAR:?required}` — compose fails fast if unset
- `POSTGRES_PASSWORD` never hardcoded in compose file
- Backend container runs as `appuser` (UID 1001), not root
- `profiles` volume isolated — no host mount unless explicitly overridden
- Nginx: no `server_tokens`; add `server_tokens off;` to nginx.conf
- CORS: backend `BACKEND_CORS_ORIGINS` must be set to actual domain in prod

### 8. `.gitignore` additions

Ensure these exist:
```
.env
profiles/
*.pyc
__pycache__/
frontend/dist/
```

### 9. Build + smoke test

```bash
# build all images
docker compose build

# start stack
docker compose up -d

# check health
docker compose ps
curl http://localhost/api/v1/health  # → {"status": "ok"}

# run migrations (first deploy)
docker compose exec backend uv run alembic upgrade head

# logs
docker compose logs -f backend
```

## Verification

```bash
docker compose build --no-cache
docker compose up -d
sleep 15
curl -f http://localhost/api/v1/health
docker compose ps  # all containers: healthy/running
docker compose down
```

## Commit

```bash
git add -A
git commit -m "feat(docker): hardened compose, nginx WS proxy, non-root user, secret validation"
```
