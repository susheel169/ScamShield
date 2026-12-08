FROM node:24-bookworm-slim AS web
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY shared/ /build/shared/
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1 \
    SCAMSHIELD_ENV=production SCAMSHIELD_DB_SSLMODE=verify-full \
    SCAMSHIELD_DB_CA=/etc/ssl/certs/ca-certificates.crt SCAMSHIELD_OCR_LANGUAGES=eng
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-tel \
    && rm -rf /var/lib/apt/lists/* && useradd --system --create-home --uid 10001 scamshield
WORKDIR /srv/backend
COPY backend/constraints.txt backend/requirements.txt ./
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && pip check
COPY backend/app/ ./app/
COPY backend/migrations/ ./migrations/
COPY backend/alembic.ini ./
COPY backend/ml/artifacts/ ./ml/artifacts/
COPY shared/ /srv/shared/
COPY --from=web /build/frontend/dist/ /srv/frontend/dist/
USER 10001
EXPOSE 10000
CMD ["python","-m","app.production"]
