# Multi-stage Dockerfile for AI SOP Monitor
# Stage 1: Build frontend
FROM node:24.22.2-slim AS frontend-build

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

# Stage 2: Python backend
FROM python:3.10-slim-bookworm

WORKDIR /app

# Install system dependencies for OpenCV
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt requirements-onnx.txt ./
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG INFERENCE_BACKEND=torch
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_RETRIES=5 \
    PIP_TIMEOUT=60
RUN pip install --index-url "$PIP_INDEX_URL" \
    fastapi uvicorn[standard] opencv-python-headless numpy \
    pydantic pydantic-settings aiofiles python-multipart \
    pyyaml sqlalchemy alembic "psycopg[binary]" \
    python-jose[cryptography] passlib[bcrypt] paho-mqtt
RUN if [ "$INFERENCE_BACKEND" = "onnx" ]; then \
        pip install --index-url "$PIP_INDEX_URL" onnxruntime; \
    fi
RUN if [ "$INFERENCE_BACKEND" = "torch" ]; then \
        pip install --index-url "$PIP_INDEX_URL" \
            filelock typing-extensions sympy networkx jinja2 fsspec \
            pillow nvidia-ml-py \
        && pip install --index-url https://download.pytorch.org/whl/cpu \
            torch torchvision; \
    fi
RUN if [ "$INFERENCE_BACKEND" = "torch" ]; then \
        pip install --index-url "$PIP_INDEX_URL" ultralytics; \
    fi
RUN if [ "$INFERENCE_BACKEND" = "torch" ]; then \
        pip install --index-url "$PIP_INDEX_URL" mediapipe; \
    fi

# MediaPipe needs EGL/GLES runtime libraries even in headless containers.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libegl1 \
    libgles2 \
    && rm -rf /var/lib/apt/lists/*

# Copy backend code and migration tooling
COPY backend/ backend/
COPY sop_definitions/ sop_definitions/
COPY scripts/generate_demo_video.py ./scripts/generate_demo_video.py
COPY demo/ ./demo/
RUN mkdir -p samples \
    && python3 ./scripts/generate_demo_video.py \
        --output ./samples/demo.mp4 \
        --width 640 --height 360 --fps 12 --seconds 15
COPY backend/inference/models/ backend/inference/models/
COPY alembic.ini ./
COPY alembic/ alembic/

# Copy built frontend from stage 1
COPY --from=frontend-build /app/static/ static/

# Create directories
RUN mkdir -p screenshots data

# Environment
ENV SOP_CAMERA_DEVICE=0
ENV SOP_MODEL_PATH=yolo26n.pt
ENV SOP_INFERENCE_BACKEND=${INFERENCE_BACKEND}
ENV SOP_DATABASE_URL=sqlite:///./sop_monitor.db
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()" || exit 1

CMD ["python3", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
