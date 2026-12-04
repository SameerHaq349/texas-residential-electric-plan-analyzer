# The hosted web service: the calculation API, which also serves the page.
#
#   docker build -t plan-analyzer .
#   docker run -p 8000:8000 -e DATABASE_URL plan-analyzer     (DATABASE_URL set in your shell)
#
# The host (Render) sets PORT and DATABASE_URL. No secret is copied into the image.

# 1. Build the page into static files.
FROM node:22-slim AS page
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

# 2. The API, with the built page beside it.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv
WORKDIR /app

# The packages first, so a change to the code does not install them all again.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Only what the API imports. The daily job's code comes along for the two files the API uses
# (reading the stored plans, and the utility's name); the job itself does not run here.
COPY models.py calculation.py ./
COPY api/ api/
COPY daily_job/ daily_job/
COPY --from=page /ui/dist ui/dist

# Run as an ordinary user, not as the administrator.
RUN useradd --create-home app
USER app

ENV PATH="/app/.venv/bin:$PATH"
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
