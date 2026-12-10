FROM node:22-alpine AS frontend
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml ./backend/pyproject.toml
COPY backend/app ./backend/app
RUN pip install --no-cache-dir 'fastapi>=0.135,<1' 'uvicorn[standard]>=0.34,<1' 'sqlmodel>=0.0.24,<1' 'python-multipart>=0.0.20,<1' 'itsdangerous>=2.2,<3' 'httpx>=0.28,<1'
COPY --from=frontend /web/dist ./frontend/dist
WORKDIR /app/backend
ARG APP_CONTAINER_PORT=8000
ENV DATA_DIR=/data DATABASE_URL=/database/annotator.sqlite3 APP_CONTAINER_PORT=${APP_CONTAINER_PORT}
EXPOSE ${APP_CONTAINER_PORT}
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$APP_CONTAINER_PORT\""]
