# Every target runs through uv. If uv is not installed, it is bootstrapped once
# into .tools/ (pip in a venv, else uv's official installer); uv then fetches
# Python 3.12 if the machine has an older one.
SHELL := /bin/sh
UV = $(shell command -v uv 2>/dev/null || echo .tools/bin/uv)

.PHONY: run eval test uv

run: uv
	$(UV) run uvicorn inbox_triage.api:app --app-dir src --host $${HOST:-127.0.0.1} --port $${PORT:-8000}

eval: uv
	$(UV) run python eval/run.py

test: uv
	$(UV) run pytest -q

uv:
	@command -v uv >/dev/null 2>&1 || test -x .tools/bin/uv || { \
	  echo "uv not found; installing it into .tools/"; \
	  { python3 -m venv .tools >/dev/null 2>&1 && .tools/bin/pip install --quiet uv; } || { \
	    rm -rf .tools; mkdir -p .tools/bin; \
	    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$$PWD/.tools/bin" UV_NO_MODIFY_PATH=1 sh; }; \
	  test -x .tools/bin/uv; }
