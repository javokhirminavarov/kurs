FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_TELEGRAM_ENTRY_URL
RUN npm run build:connected

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 KURS_DELIVERY_MODE=disabled KURS_ALLOW_LIVE=0
WORKDIR /app
COPY pyproject.toml requirements.lock ./
COPY kurs/ ./kurs/
COPY research/source-inventory.json ./research/source-inventory.json
COPY research/evidence/branch-map/cbu-69.body research/evidence/branch-map/cbu-69.meta.json ./research/evidence/branch-map/
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps .
COPY --from=frontend /build/frontend/dist-connected ./frontend/dist-connected/
RUN useradd --create-home kurs
USER kurs
CMD ["python", "-m", "kurs.hosted"]
