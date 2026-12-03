.PHONY: help start agy dev desktop build rebuild venv test

PORT ?= 8000
PY := .venv/bin/python
UV := $(shell command -v uv 2>/dev/null || ls -1d /opt/homebrew/bin/uv $(HOME)/.local/bin/uv /usr/local/bin/uv 2>/dev/null | head -n 1)
NPM := $(shell command -v npm 2>/dev/null || ls -1d $(HOME)/.nvm/versions/node/*/bin/npm /opt/homebrew/bin/npm /usr/local/bin/npm 2>/dev/null | tail -n 1)
NODE_BIN := $(if $(NPM),$(dir $(NPM)),)
export PATH := $(if $(NODE_BIN),$(NODE_BIN):,)$(PATH)
FRONTEND_SRCS := $(shell find frontend/src frontend/public -type f 2>/dev/null) frontend/index.html frontend/package.json frontend/postcss.config.js frontend/tailwind.config.js frontend/tsconfig.app.json frontend/tsconfig.json frontend/tsconfig.node.json frontend/vite.config.ts

help:
	@echo "Available targets:"
	@echo "  make start    - Ensure venv & frontend build, then start server on port $(PORT)"
	@echo "  make agy      - Start server with LLM_BACKEND=agy_cli on port $(PORT)"
	@echo "  make dev      - Run backend (--reload) and frontend (vite) together"
	@echo "  make desktop  - Launch desktop WebView app"
	@echo "  make build    - Install frontend deps and build frontend/dist"
	@echo "  make rebuild  - Force clean and rebuild frontend/dist"
	@echo "  make test     - Run backend/LLM unit tests"

venv:
	@if [ ! -x "$(PY)" ] || ! $(PY) -c "import sys, uvicorn, fastapi, langgraph; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >/dev/null 2>&1; then \
		if [ -n "$(UV)" ]; then \
			"$(UV)" venv .venv --python ">=3.11" --clear && "$(UV)" pip install --python $(PY) -r requirements.txt; \
		else \
			python3 -m venv .venv && $(PY) -m pip install -r requirements.txt; \
		fi; \
	fi

frontend/node_modules: frontend/package.json frontend/package-lock.json
	@if [ -z "$(NPM)" ]; then echo "npm not found in PATH or ~/.nvm" >&2; exit 1; fi
	cd frontend && "$(NPM)" install
	@touch frontend/node_modules

frontend/dist: frontend/node_modules $(FRONTEND_SRCS)
	@if [ -z "$(NPM)" ]; then echo "npm not found in PATH or ~/.nvm" >&2; exit 1; fi
	cd frontend && "$(NPM)" run build
	@touch frontend/dist

build: frontend/dist

rebuild:
	rm -rf frontend/dist
	$(MAKE) build

start: venv frontend/dist
	$(PY) -m uvicorn app.server:app --host 127.0.0.1 --port $(PORT)

agy: venv frontend/dist
	LLM_BACKEND=agy_cli $(PY) -m uvicorn app.server:app --host 127.0.0.1 --port $(PORT)

desktop: venv frontend/dist
	$(PY) desktop.py

dev: venv frontend/node_modules
	@trap 'kill 0' EXIT INT TERM; \
	$(PY) -m uvicorn app.server:app --reload --host 127.0.0.1 --port $(PORT) & \
	(cd frontend && "$(NPM)" run dev) & \
	wait

test: venv
	$(PY) -m pytest tests/test_llm_backend.py tests/test_llm_cli.py tests/test_server.py -k "backend or agy or claude or codex" -v
