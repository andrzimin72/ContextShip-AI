## ContextShip Tests

This directory contains the test suite for the ContextShip Python service.

### Quick Start

```bash
# Install test dependencies
pip install -r requirements-dev.txt

# Run all tests
pytest

# Run with coverage report
pytest --cov=python_service --cov=resolvers --cov-report=term-missing

# Run a specific test file
pytest tests/test_health.py

# Run a specific test
pytest tests/test_health.py::TestHealthEndpoint::test_health_returns_200

# Run only fast tests (skip slow ones)
pytest -m "not slow"

# Run with verbose output
pytest -v
