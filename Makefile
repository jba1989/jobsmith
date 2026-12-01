.PHONY: help start agy dev desktop build venv test

PORT ?= 8000
PY := .venv/bin/python
NPM := $(shell command -v npm 2>/dev/null || ls -1d $(HOME)/.nvm/versions/node/*/bin/npm /opt/homebrew/bin/npm /usr/local/bin/npm 2>/dev/null | tail -n 1)
NODE_BIN := $(if $(NPM),$(dir $(NPM)),)
export PATH := $(if $(NODE_BIN),$(NODE_BIN):,)$(PATH)

help:
	@echo "Available targets:"
	@echo "  make start    - Ensure venv & frontend build, then start server on port $(PORT)"
	@echo "  make agy      - Start server with LLM_BACKEND=agy_cli on port $(PORT)"
	@echo "  make dev      - Run backend (--reload) and frontend (vite) together"
	@echo "  make desktop  - Launch desktop WebView app"
	@echo "  make build    - Install frontend deps and build frontend/dist"
	@echo "  make test     - Run backend/LLM unit tests"

venv:
	@if [ ! -x "$(PY)" ]; then \
		python3 -m venv .venv && $(PY) -m pip install -r requirements.txt; \
	fi

frontend/node_modules:
	@if [ -z "$(NPM)" ]; then echo "npm not found in PATH or ~/.nvm" >&2; exit 1; fi
	cd frontend && "$(NPM)" install

frontend/dist: frontend/node_modules
	@if [ -z "$(NPM)" ]; then echo "npm not found in PATH or ~/.nvm" >&2; exit 1; fi
	cd frontend && "$(NPM)" run build

build: frontend/dist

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
