# The PflegeVoice server: API, speech recognition and the web app in one image.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.11.32 \
    && uv sync --locked --no-dev --no-cache \
    && pip uninstall -y --root-user-action=ignore uv
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY --from=web /web/dist /srv/web
ENV PATH=/srv/backend/.venv/bin:$PATH PV_STATIC_DIR=/srv/web PV_MODELS_DIR=/models
RUN useradd --system --no-create-home pflegevoice
USER pflegevoice
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
# No access log: paths contain record IDs and tell who was looked up when.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
