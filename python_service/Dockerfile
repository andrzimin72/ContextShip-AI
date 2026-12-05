# ============================================================================
# ContextShip — Production Dockerfile
# ============================================================================
# Multi-stage build for optimized production image
#
# Build: docker build -f python_service/Dockerfile -t contextship-api:latest .
# Run:   docker run -p 8000:8000 --env-file .env contextship-api:latest
# ============================================================================

# ============================================================================
# Stage 1: Build dependencies
# ============================================================================
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build tools
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Install additional production dependencies
RUN pip install --no-cache-dir --prefix=/install \
    gunicorn==21.2.0 \
    uvicorn[standard]==0.27.0


# ============================================================================
# Stage 2: Production image (smaller, no build tools)
# ============================================================================
FROM python:3.11-slim AS production

# Metadata
LABEL maintainer="engineering@contextship.io"
LABEL description="ContextShip AI Service - Context retrieval for engineering teams"
LABEL version="1.0.0"

# Security: run as non-root user
RUN groupadd -r contextship && useradd -r -g contextship -m contextship

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY resolvers/*.py ./
COPY resolvers/handlers/ ./handlers/
COPY resolvers/collaboration/ ./collaboration/
COPY resolvers/analytics/ ./analytics/
COPY resolvers/evaluation/ ./evaluation/
COPY resolvers/security/ ./security/
COPY resolvers/smart_notifications/ ./smart_notifications/
COPY python_service/main.py ./main.py

# Set ownership
RUN chown -R contextship:contextship /app

# Switch to non-root user
USER contextship

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    STORAGE_BACKEND=postgres \
    LOG_LEVEL=info

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run with production settings (4 workers for better concurrency)
CMD ["gunicorn", "main:app", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--workers", "4", \
     "--bind", "0.0.0.0:8000", \
     "--timeout", "120", \
     "--keep-alive", "5", \
     "--max-requests", "1000", \
     "--max-requests-jitter", "50", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]