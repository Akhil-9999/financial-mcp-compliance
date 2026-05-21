# ---- Financial Data MCP Server ----
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies first for better layer caching.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Application code and data.
COPY src ./src
COPY data ./data
COPY scripts ./scripts

RUN useradd --create-home --uid 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://localhost:8080/healthz || exit 1

# Serves the OAuth 2.0 endpoints and the MCP transport (streamable HTTP).
CMD ["uvicorn", "finmcp.server.app:app", "--host", "0.0.0.0", "--port", "8080"]
