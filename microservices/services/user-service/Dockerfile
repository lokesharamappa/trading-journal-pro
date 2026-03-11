# Multi-stage Dockerfile for User Service
# Trading Journal Pro - User Management Microservice

# ==========================================
# Base Stage - Common dependencies
# ==========================================
FROM python:3.12-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Copy Python requirements
COPY requirements.txt .
COPY requirements-prod.txt .

# Install Python dependencies
RUN pip install --upgrade pip && \
    pip install -r requirements-prod.txt

# ==========================================
# Development Stage
# ==========================================
FROM base as development

# Install development dependencies
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt

# Copy source code
COPY . .

# Create non-root user
RUN useradd --create-home --shell /bin/bash app && \
    chown -R app:app /app
USER app

# Expose port
EXPOSE 8001

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

# Development command
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--reload"]

# ==========================================
# Testing Stage
# ==========================================
FROM development as testing

# Run tests
RUN python -m pytest tests/ -v --cov=app --cov-report=xml

# ==========================================
# Production Stage
# ==========================================
FROM base as production

# Copy application code
COPY --from=development /app /app

# Create non-root user for production
RUN groupadd -r app && useradd -r -g app app && \
    chown -R app:app /app
USER app

# Install gunicorn for production
RUN pip install gunicorn

# Expose port
EXPOSE 8001

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

# Production command with gunicorn
CMD ["gunicorn", "main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8001", "--timeout", "120", "--max-requests", "1000", "--max-requests-jitter", "100"]

# ==========================================
# Security Scanning Stage
# ==========================================
FROM production as security

# Install security scanning tools
RUN pip install safety bandit

# Run security scans
RUN safety check --json || true && \
    bandit -r app/ -f json || true

# Remove security tools for final image
FROM production as final
