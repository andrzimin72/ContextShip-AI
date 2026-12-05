# ============================================================================
# ContextShip — Developer Makefile
# ============================================================================
# Usage: make <target>
# Run `make help` to see all available targets.
#
# Prerequisites:
#   - Python 3.11+
#   - Node.js 20+
#   - npm 9+
#   - Forge CLI (@forge/cli)
#   - Docker (optional, for container builds)
# ============================================================================

.PHONY: help setup install install-prod install-dev install-test \
        test test-verbose test-coverage test-smoke test-fast \
        lint format typecheck \
        serve start serve-reload \
        build build-frontend build-all \
        deploy deploy-forge deploy-python \
        docker-build docker-run docker-push \
        demo demo-live \
        clean clean-all reset \
        check-health simulate-change env-check \
        load-test load-test-smoke load-test-stress

# ============================================================================
# CONFIGURATION
# ============================================================================
PYTHON := python3
PIP := pip
NODE := node
NPM := npm
PY_SERVICE_DIR := python_service
RESOLVERS_DIR := resolvers
TESTS_DIR := tests
FRONTEND_DIRS := static/frontend static/dashboard static/security-dashboard static/analytics-dashboard

# Default host/port for local development
HOST ?= 0.0.0.0
PORT ?= 8000

# ============================================================================
# DEFAULT TARGET
# ============================================================================
help: ## Show this help message
	@echo "ContextShip — Available Make Targets"
	@echo "====================================="
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Examples:"
	@echo "  make setup          # First-time setup"
	@echo "  make test           # Run all tests"
	@echo "  make serve          # Start local dev server"
	@echo "  make demo           # Run automated demo"
	@echo "  make deploy         # Deploy to Forge"

# ============================================================================
# SETUP & INSTALLATION
# ============================================================================
setup: install test check-health ## First-time project setup
	@echo ""
	@echo "✅ Setup complete! Run 'make serve' to start the service."

install: install-prod install-dev install-test ## Install all dependencies
	@echo "✅ All dependencies installed."

install-prod: ## Install production dependencies
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@echo "✅ Production dependencies installed."

install-dev: ## Install development dependencies
	$(PIP) install -r requirements-dev.txt
	@echo "✅ Development dependencies installed."

install-test: ## Install test dependencies
	$(PIP) install -r requirements-test.txt
	@echo "✅ Test dependencies installed."

install-frontend: ## Install frontend dependencies for all 4 apps
	@for dir in $(FRONTEND_DIRS); do \
		echo "Installing dependencies in $$dir..."; \
		cd $$dir && $(NPM) ci && cd ../..; \
	done
	@echo "✅ Frontend dependencies installed."

# ============================================================================
# TESTING
# ============================================================================
test: ## Run all tests
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR) -v

test-verbose: ## Run tests with verbose output
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR) -vv -s

test-coverage: ## Run tests with coverage report
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR) \
		--cov=. --cov=../$(RESOLVERS_DIR) \
		--cov-report=term-missing --cov-report=html
	@echo "📊 Coverage report generated in htmlcov/"

test-fast: ## Run only fast tests (skip slow/integration)
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR) -v -m "not slow"

test-smoke: ## Run post-deployment smoke tests
	cd $(PY_SERVICE_DIR) && $(PYTHON) -m pytest ../$(TESTS_DIR)/smoke -v

test-collaboration: ## Run collaboration tests only
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR)/test_collaboration.py -v

test-notifications: ## Run smart notifications tests only
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR)/test_smart_notifications.py -v

test-graph: ## Run graph fetcher tests only
	cd $(PY_SERVICE_DIR) && CONTEXTSHIP_API_KEY=test-key $(PYTHON) -m pytest ../$(TESTS_DIR)/test_graph_fetcher.py -v

# ============================================================================
# CODE QUALITY
# ============================================================================
lint: ## Run linter (ruff)
	ruff check $(RESOLVERS_DIR) $(PY_SERVICE_DIR) $(TESTS_DIR)
	ruff format --check $(RESOLVERS_DIR) $(PY_SERVICE_DIR) $(TESTS_DIR)
	@echo "✅ Linting passed."

format: ## Auto-format code with ruff
	ruff check --fix $(RESOLVERS_DIR) $(PY_SERVICE_DIR) $(TESTS_DIR)
	ruff format $(RESOLVERS_DIR) $(PY_SERVICE_DIR) $(TESTS_DIR)
	@echo "✅ Code formatted."

typecheck: ## Run type checker (mypy)
	mypy $(RESOLVERS_DIR) $(PY_SERVICE_DIR) --ignore-missing-imports
	@echo "✅ Type checking passed."

# ============================================================================
# SERVER
# ============================================================================
serve: ## Start the FastAPI server (production mode)
	@echo "🚀 Starting ContextShip service on $(HOST):$(PORT)..."
	cd $(PY_SERVICE_DIR) && $(PYTHON) main.py

serve-reload: ## Start the server with auto-reload (development)
	@echo "🚀 Starting ContextShip service with auto-reload..."
	cd $(PY_SERVICE_DIR) && RELOAD=true $(PYTHON) main.py

start: serve ## Alias for 'serve'

# ============================================================================
# DEMO
# ============================================================================
demo: ## Run automated demo (mock data)
	@echo "🎬 Running ContextShip demo with mock data..."
	$(PYTHON) demo.py

demo-live: ## Run automated demo (live Atlassian data)
	@echo "🎬 Running ContextShip demo with live data..."
	USE_LIVE_DATA=true $(PYTHON) demo.py

# ============================================================================
# FRONTEND BUILD
# ============================================================================
build: build-all ## Alias for 'build-all'

build-frontend: ## Build the main Jira panel frontend
	cd static/frontend && $(NPM) run build
	@echo "✅ Main frontend built."

build-all: ## Build all 4 frontends
	@for dir in $(FRONTEND_DIRS); do \
		echo "Building $$dir..."; \
		cd $$dir && $(NPM) run build && cd ../..; \
	done
	@echo "✅ All frontends built."

# ============================================================================
# DEPLOYMENT
# ============================================================================
deploy: deploy-forge ## Deploy everything to Forge
	@echo "✅ Deployment complete."

deploy-forge: build-all ## Build frontends and deploy to Forge
	forge deploy
	@echo "✅ Forge deployment complete."

deploy-python: ## Deploy Python service to Fly.io (requires flyctl)
	@echo "🚀 Deploying Python service to Fly.io..."
	flyctl deploy --app contextship-api
	@echo "✅ Python service deployed."

# ============================================================================
# DOCKER
# ============================================================================
docker-build: ## Build the Docker image
	docker build -f $(PY_SERVICE_DIR)/Dockerfile -t contextship-api:latest .
	@echo "✅ Docker image built: contextship-api:latest"

docker-run: ## Run the Docker container locally
	docker run -p $(PORT):8000 \
		--env-file .env \
		--name contextship-api \
		contextship-api:latest

docker-push: ## Push Docker image to GitHub Container Registry
	docker tag contextship-api:latest ghcr.io/$$(git remote get-url origin | sed 's/.*github.com[:\/]//;s/\.git$$//')/contextship-api:latest
	docker push ghcr.io/$$(git remote get-url origin | sed 's/.*github.com[:\/]//;s/\.git$$//')/contextship-api:latest

# ============================================================================
# LOAD TESTING
# ============================================================================
load-test: ## Run load test with web UI
	cd load_tests && MOCK_MODE=true locust -f locustfile.py

load-test-smoke: ## Run smoke load test (5 users, 2 min)
	cd load_tests && MOCK_MODE=true locust -f locustfile.py --users 5 --spawn-rate 1 --run-time 2m

load-test-stress: ## Run stress load test (200 users, 15 min)
	cd load_tests && MOCK_MODE=true locust -f locustfile.py --users 200 --spawn-rate 10 --run-time 15m

# ============================================================================
# UTILITIES
# ============================================================================
check-health: ## Check if the local service is healthy
	@echo "🔍 Checking service health..."
	@curl -s http://localhost:$(PORT)/health | $(PYTHON) -m json.tool || \
		(echo "❌ Service not running. Start it with 'make serve'." && exit 1)

simulate-change: ## Simulate a content change (for testing smart notifications)
	@echo "🔔 Simulating content change..."
	@curl -s -X POST http://localhost:$(PORT)/smart-notifications/simulate \
		-H "Content-Type: application/json" \
		-H "X-API-Key: $$(grep CONTEXTSHIP_API_KEY .env | cut -d'=' -f2)" \
		-d '{"payload": {"nodeId": "conf-01", "newContent": "Updated content", "newTitle": "Test Update"}}' \
		| $(PYTHON) -m json.tool

env-check: ## Verify environment variables are set
	@echo "🔍 Checking environment configuration..."
	@test -f .env || (echo "❌ .env file not found. Copy .env.example to .env." && exit 1)
	@grep -E "^(CONTEXTSHIP_API_KEY|GROQ_API_KEY|OPENAI_API_KEY)=" .env | \
		sed 's/=.*/=***/' || echo "⚠️  Some required variables missing."
	@echo "✅ Environment check complete."

# ============================================================================
# CLEANUP
# ============================================================================
clean: ## Remove build artifacts and caches
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "node_modules" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.pyo" -delete 2>/dev/null || true
	rm -rf .coverage htmlcov/ .mypy_cache/ .ruff_cache/
	rm -rf static/*/build/
	@echo "✅ Cleaned build artifacts."

clean-all: clean ## Remove everything including databases
	rm -f contextship.db *.db test_*.db
	rm -rf venv/ .venv/
	@echo "✅ Full cleanup complete."

reset: clean-all ## Reset project to fresh state (WARNING: deletes DB)
	@echo "⚠️  Project reset to fresh state."