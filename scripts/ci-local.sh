#!/usr/bin/env bash
# ============================================================
# 本地一键复现 CI（与 .github/workflows 的步骤保持一致）
#
#   bash scripts/ci-local.sh              # 全量
#   bash scripts/ci-local.sh backend      # 仅后端
#   bash scripts/ci-local.sh frontend     # 仅前端
#   SKIP_INSTALL=1 bash scripts/ci-local.sh   # 跳过依赖安装
#
# 依赖：python 3.12 / pnpm 11.8 / node 20
# ============================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"
SKIP_INSTALL="${SKIP_INSTALL:-0}"

PYTHON_BIN="${PYTHON:-}"
if [ -z "$PYTHON_BIN" ]; then
  if [ -x "$ROOT/backend/.venv/Scripts/python.exe" ]; then
    PYTHON_BIN="$ROOT/backend/.venv/Scripts/python.exe"
  elif [ -x "$ROOT/backend/.venv/bin/python" ]; then
    PYTHON_BIN="$ROOT/backend/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  else
    PYTHON_BIN="python"
  fi
fi

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31mFAILED: %s\033[0m\n' "$1"; exit 1; }

backend_ci() {
  step "Backend: ruff"
  ( cd "$ROOT/backend" && "$PYTHON_BIN" -m ruff check app tests ) || fail "ruff"

  step "Backend: pytest + coverage (fail-under 28)"
  ( cd "$ROOT/backend" \
    && mkdir -p data \
    && API_PILOT_SECRET_KEY=ci-test-secret-key-0123456789abcdef0123456789 \
       DATABASE_URL=sqlite+aiosqlite:///./data/api_pilot_ci.db \
       "$PYTHON_BIN" -m pytest tests/ -q --timeout=60 \
         --cov=app --cov-report=term-missing --cov-fail-under=28 ) || fail "pytest"

  step "Backend: 启动冒烟（/api/health）"
  (
    cd "$ROOT/backend"
    API_PILOT_SECRET_KEY=ci-test-secret-key-0123456789abcdef0123456789 \
    DATABASE_URL=sqlite+aiosqlite:///./data/api_pilot_ci.db \
    "$PYTHON_BIN" -m uvicorn app.main:app --host 127.0.0.1 --port 5055 --log-level warning >/tmp/ci_backend.log 2>&1 &
    APP_PID=$!
    ok=0
    for _ in $(seq 1 40); do
      if curl -fsS http://127.0.0.1:5055/api/health >/dev/null 2>&1; then ok=1; break; fi
      sleep 1
    done
    kill "$APP_PID" 2>/dev/null || true
    [ "$ok" = "1" ] || { tail -50 /tmp/ci_backend.log; fail "uvicorn health"; }
    echo "health ok"
  )
}

frontend_ci() {
  command -v pnpm >/dev/null 2>&1 || fail "pnpm not found (need pnpm 11.8)"

  if [ "$SKIP_INSTALL" != "1" ]; then
    step "Frontend: pnpm install --frozen-lockfile"
    ( cd "$ROOT/frontend" && pnpm install --frozen-lockfile ) || fail "pnpm install"
  fi

  step "Frontend: typecheck"
  ( cd "$ROOT/frontend" && pnpm run typecheck ) || fail "typecheck"

  step "Frontend: eslint"
  ( cd "$ROOT/frontend" && pnpm run lint ) || fail "eslint"

  step "Frontend: vitest + coverage"
  ( cd "$ROOT/frontend" && pnpm exec vitest run --coverage ) || fail "vitest"

  step "Frontend: build"
  ( cd "$ROOT/frontend" && pnpm run build ) || fail "build"
}

case "$TARGET" in
  backend) backend_ci ;;
  frontend) frontend_ci ;;
  all) backend_ci; frontend_ci ;;
  *) echo "usage: $0 [all|backend|frontend]"; exit 2 ;;
esac

printf '\n\033[1;32mAll CI checks passed.\033[0m\n'
