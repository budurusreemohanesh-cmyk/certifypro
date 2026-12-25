# 1. Build the website
FROM node:22-slim AS website
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. The app: website and API together
FROM python:3.11-slim
# Containers usually end up online, so login is on unless someone turns it off
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LOGIN_REQUIRED=true

# Same-size replacements for Arial, Times New Roman, Courier New, Calibri, Cambria and
# Georgia, plus Noto for names in Indian and other scripts
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=website /site/dist frontend/dist

# Run without administrator rights. Only the storage folder is writable.
RUN useradd --create-home app && mkdir -p storage && chown app storage
USER app
VOLUME /app/storage
EXPOSE 8000

HEALTHCHECK --interval=10s --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.web:app --host 0.0.0.0 --port 8000"]
