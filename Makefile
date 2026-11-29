# ============================================================
# API Pilot — 开发与 CI 快捷命令
# ============================================================
SHELL := /bin/bash
PY := $(if $(wildcard backend/.venv/Scripts/python.exe),backend/.venv/Scripts/python.exe,$(if $(wildcard backend/.venv/bin/python),backend/.venv/bin/python,python3))

.PHONY: help ci ci-backend ci-frontend dev-backend dev-frontend test lint build clean

help:
	@echo "make ci            一键复现 CI（后端 lint/test + 前端 typecheck/lint/test/build）"
	@echo "make ci-backend    仅后端 CI"
	@echo "make ci-frontend   仅前端 CI"
	@echo "make dev-backend   启动后端（:5000）"
	@echo "make dev-frontend  启动前端（:8080）"
	@echo "make test          后端 + 前端单元测试"
	@echo "make lint          后端 ruff + 前端 eslint"

ci:
	@bash scripts/ci-local.sh all

ci-backend:
	@bash scripts/ci-local.sh backend

ci-frontend:
	@bash scripts/ci-local.sh frontend

dev-backend:
	cd backend && $(PY) -m uvicorn app.main:app --reload --host 0.0.0.0 --port 5000

dev-frontend:
	cd frontend && pnpm run dev

test:
	cd backend && $(PY) -m pytest -q
	cd frontend && pnpm exec vitest run

lint:
	cd backend && $(PY) -m ruff check app tests
	cd frontend && pnpm run lint

build:
	cd frontend && pnpm run build

clean:
	rm -rf frontend/dist frontend/coverage backend/.pytest_cache
