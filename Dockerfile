# ─────────────────────────────────────────────────────────────────────────────
# Dockerfile
# ----------
# This file tells Docker HOW to package SmartDesk into a container image.
# A container is like a sealed box that contains your app + everything it needs
# to run — Python, all libraries, your code. It runs identically everywhere.
#
# WHY MULTI-STAGE BUILD?
#   Stage 1 (builder): installs all packages (including big build tools)
#   Stage 2 (final):   copies only what's needed — results in a smaller image
#   Smaller image = faster deployments, less cost on Cloud Run
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: Build ────────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# Copy only requirements first — Docker caches this layer.
# If your code changes but requirements.txt doesn't, Docker skips pip install.
COPY requirements.txt .

# Install dependencies into a local directory (not system Python)
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Stage 2: Runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim

# Create a non-root user — security best practice
RUN useradd --create-home --shell /bin/bash appuser

WORKDIR /app

# Copy installed packages from builder stage
COPY --from=builder /install /usr/local

# Copy application code
COPY . .

# Create directories for persistent data
# Note: On Cloud Run, these are ephemeral. For production, use Cloud SQL + GCS.
RUN mkdir -p /app/chroma_data && chown -R appuser:appuser /app

USER appuser

# Cloud Run sets PORT environment variable. We default to 8000.
ENV PORT=8000

# The command to start the server.
# --host 0.0.0.0   → listen on all network interfaces (required in containers)
# --port $PORT     → use the PORT env var
# --workers 1      → one worker (Cloud Run scales via more container instances)
CMD uvicorn api.main:app --host 0.0.0.0 --port $PORT --workers 1
