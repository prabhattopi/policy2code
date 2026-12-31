FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install git (for shallow-cloning target repos), libatomic1 (required by Playwright Node driver), and TLS certs
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    libatomic1 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first for clean Docker layer caching
COPY apps/api/requirements.txt /app/apps/api/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/apps/api/requirements.txt

# Install Chromium and all required OS shared libraries for headless Playwright
RUN python -m playwright install --with-deps chromium

# Copy backend source and NovaPulse sample-target fixture (keeps relative paths intact)
COPY apps/api /app/apps/api
COPY sample-target /app/sample-target

WORKDIR /app/apps/api

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
