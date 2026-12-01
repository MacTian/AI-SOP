# CI and Release Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the P0 work merge-ready with a clean test baseline, repeatable CI,
and a tagged release workflow.

**Architecture:** Fix stale contracts and environment-dependent tests, add a
two-job GitHub Actions CI, and add a tag-triggered source archive release.

**Tech Stack:** pytest, npm/Vite, GitHub Actions.

---

## Task 1: Resolve baseline failures

**Files:**
- Modify: `backend/api/auth.py`
- Modify: `backend/api/video.py`
- Modify: `backend/api/training.py`
- Modify: `backend/inference/lstm_trainer.py`
- Modify: `frontend/src/components/VideoStream.vue`
- Modify: `tests/test_api.py`

- [x] Allow video stream and snapshot authentication by bearer token or
  `?token=` for browser `<img>` elements.
- [x] Update the video snapshot test to cover 401 without auth and 503 with auth
  when no camera exists.
- [x] Return an empty training result/status instead of 404/400 for an empty
  session.
- [x] Make `LstmTrainer` default to CPU with an explicit `device` option.
- [x] Make the root test accept either the SPA HTML or JSON API response.

## Task 2: CI

**Files:**
- Create: `.github/workflows/ci.yml`

- [x] Run backend tests on Python 3.10 with `SOP_CAMERA_DEVICE=""`.
- [x] Run frontend `npm ci` and `npm run build` on Node 20.
- [x] Add benchmark CLI help smoke check.

## Task 3: Version and release

**Files:**
- Create: `.github/workflows/release.yml`
- Create: `CHANGELOG.md`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Modify: `backend/main.py`
- Modify: `README.md`
- Modify: `README_zh.md`

- [x] Bump application version to `0.2.0`.
- [x] Add a tag-triggered release workflow that validates tests, builds the
  frontend, archives source/assets, and publishes a GitHub release.
- [x] Record P0 changes in the changelog.

## Verification

```bash
env -u PYTHONHOME -u PYTHONPATH python3 -m pytest tests/ -q
cd frontend && npm ci && npm run build
env -u PYTHONHOME -u PYTHONPATH python3 scripts/benchmark.py --help
```

Commit:

```bash
git add backend frontend tests .github CHANGELOG.md README.md README_zh.md \
  docs/superpowers/plans
git commit -m "chore: harden CI and prepare 0.2.0 release"
```
