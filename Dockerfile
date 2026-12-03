# The web service: the API, which also serves the built React page.
#   docker build -t plan-analyzer-web .

FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api.py calculation.py models.py ranking.py usage.py ./
COPY pipeline/ pipeline/
COPY --from=ui /ui/dist frontend/dist
USER nobody
EXPOSE 8000
# The host's proxy passes the visitor's address in a header; --proxy-headers makes the per-address
# rate limit use it. Only run this behind a proxy you trust (the hosting platform's).
CMD ["sh", "-c", "uvicorn --factory api:from_env --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
