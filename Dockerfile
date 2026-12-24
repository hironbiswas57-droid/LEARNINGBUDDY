FROM node:22-alpine AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build \
    && test -s /build/static/react-build/learnmate.js \
    && test -s /build/static/react-build/learnmate.css

FROM python:3.11-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=10000 \
    LEARNMATE_ENV=production \
    DATABASE_PATH=/app/data/learnmate.db

WORKDIR /app
COPY requirements-hosted.txt ./
RUN pip install --no-cache-dir -r requirements-hosted.txt \
    && useradd --create-home --uid 10001 learnmate \
    && mkdir -p /app/data

COPY --chown=learnmate:learnmate learnmate/ ./learnmate/
COPY --chown=learnmate:learnmate data/ ./data/
COPY --chown=learnmate:learnmate index.html ./index.html
COPY --chown=learnmate:learnmate assets/ ./assets/
COPY --chown=learnmate:learnmate docs/ ./docs/
COPY --chown=learnmate:learnmate static/ ./static/
COPY --from=frontend-build --chown=learnmate:learnmate /build/static/react-build/ ./static/react-build/

# Index the study library now, so a server on a free plan wakes up quickly.
RUN python -m learnmate.library \
    && python -m compileall -q learnmate \
    && chown -R learnmate:learnmate /app/data /app/library.db

USER learnmate
EXPOSE 10000
CMD ["python", "-m", "learnmate"]
