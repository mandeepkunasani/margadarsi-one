# Multi-stage: build the React app, then run FastAPI serving API + built frontend on one port.
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
COPY render-start.sh /app/render-start.sh
RUN useradd -m app && mkdir -p /app/backend/storage && chown -R app /app
USER app
EXPOSE 8000
ENTRYPOINT ["sh", "/app/render-start.sh"]
CMD ["sh", "-c", "alembic upgrade head && python -m app.cli init && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
