# Common tasks. Run `make help` for the list.
# Node may live outside PATH (for example ~/.local/opt/node22/bin); add it if present.
NODE_HOME ?= $(HOME)/.local/opt/node22/bin
export PATH := $(NODE_HOME):$(PATH)

BACKEND := backend
FRONTEND := frontend
VENV := $(BACKEND)/.venv/bin
PYTHON ?= python3

.PHONY: help install api web test lint build

help:  ## Show this help
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Create the virtualenv and install backend and front-end packages
	test -d $(BACKEND)/.venv || $(PYTHON) -m venv $(BACKEND)/.venv
	$(VENV)/pip install -q -e "$(BACKEND)[dev]"
	cd $(FRONTEND) && npm install

api:  ## Run the backend on http://127.0.0.1:8000 (auto-reload)
	cd $(BACKEND) && .venv/bin/uvicorn vp_studio.main:app --reload --port 8000

web:  ## Run the front end on http://localhost:5173
	cd $(FRONTEND) && npm run dev

test:  ## Run backend and front-end tests
	cd $(BACKEND) && .venv/bin/python -m pytest -q
	cd $(FRONTEND) && npm test

lint:  ## Lint and type-check everything
	cd $(BACKEND) && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd $(FRONTEND) && npm run typecheck

build:  ## Build the front end for production into frontend/dist
	cd $(FRONTEND) && npm run build
