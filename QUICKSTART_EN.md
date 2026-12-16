# Quick Start Guide (English)

## 1. Offline Demo

```bash
docker compose -f docker-compose.demo.yml up --build
```

Open `http://localhost:8000` and sign in with `admin / admin123`. The first
login forces a password change. No camera or GPU is required.
The demo SOP restarts after completion, and its image-local binding resets when
the container is recreated.

Reset:

```bash
docker compose -f docker-compose.demo.yml down -v
```

## 2. Production or Pilot Docker Deployment

```bash
cp .env.example .env
# Set SOP_INITIAL_ADMIN_PASSWORD and SOP_SECRET_KEY
docker compose up --build
```

Production startup requires the initial administrator password and keeps
strict inference enabled by default.
Set `SOP_SECRET_KEY` to a stable random value; a blank value is generated per
process and invalidates JWTs on restart.

## 3. Local Development

```bash
source ~/.nvm/nvm.sh && nvm use
python3 -m pip install -r requirements.txt
cd frontend && npm ci && cd ..
./scripts/run_spa.sh
```

## Documentation

- [Full English Documentation](README.md)
- [中文文档](README_zh.md)
- [Deployment feedback](https://github.com/MacTian/AI-SOP/issues/new/choose)
