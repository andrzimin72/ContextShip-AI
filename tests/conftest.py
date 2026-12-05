"""
Shared pytest fixtures for ContextShip tests.

This module is automatically loaded by pytest before any tests run.
It provides:
  - A test FastAPI client (no real server needed)
  - A fresh SQLite database per test
  - Authentication helpers
  - Sample Forge contexts
  - Automatic storage cleanup between tests
"""

import os
import sys
import json
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


# ============================================================================
# ENVIRONMENT SETUP — MUST happen before importing main.py
# ============================================================================

# Use a dedicated test API key
TEST_API_KEY = 'test-api-key-for-contextship-testing'
os.environ['CONTEXTSHIP_API_KEY'] = TEST_API_KEY

# Use SQLite for tests (fast, no external dependencies)
os.environ['STORAGE_BACKEND'] = 'sqlite'

# Create a temporary database file for the test session
_test_db_fd, _test_db_path = tempfile.mkstemp(suffix='_contextship_test.db')
os.environ['DATABASE_URL'] = f'sqlite:///{_test_db_path}'

# Add python_service/ to sys.path so we can import main
_project_root = Path(__file__).parent.parent
_python_service_path = _project_root / 'python_service'
_resolvers_path = _project_root / 'resolvers'

if str(_python_service_path) not in sys.path:
    sys.path.insert(0, str(_python_service_path))
if str(_resolvers_path) not in sys.path:
    sys.path.insert(0, str(_resolvers_path))
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

# NOW import main — it will use our test database
from main import app, storage_adapter  # noqa: E402


# ============================================================================
# SESSION-LEVEL FIXTURES
# ============================================================================

@pytest.fixture(scope='session')
def api_key():
    """The test API key (matches what's in env vars)."""
    return TEST_API_KEY


@pytest.fixture(scope='session')
def client():
    """
    FastAPI TestClient for the entire test session.
    
    This is a synchronous client that can call async endpoints.
    It doesn't start a real server — it calls the app directly.
    """
    with TestClient(app) as test_client:
        yield test_client


# ============================================================================
# PER-TEST FIXTURES
# ============================================================================

@pytest.fixture(autouse=True)
def clean_storage():
    """
    Clears all storage tables before AND after each test.
    
    This is autouse=True, so it runs for EVERY test automatically.
    Ensures tests are isolated — no test can leak data into another.
    """
    # Clean BEFORE test
    storage_adapter.conn.execute('DELETE FROM storage')
    storage_adapter.conn.commit()
    
    yield  # Test runs here
    
    # Clean AFTER test (belt and suspenders)
    storage_adapter.conn.execute('DELETE FROM storage')
    storage_adapter.conn.commit()


@pytest.fixture
def auth_headers(api_key):
    """Valid authentication headers for the test API key."""
    return {'X-API-Key': api_key}


@pytest.fixture
def invalid_auth_headers():
    """Invalid authentication headers (wrong API key)."""
    return {'X-API-Key': 'definitely-wrong-key-12345'}


@pytest.fixture
def forge_context():
    """
    Sample Forge context simulating a user in a Jira issue.
    
    This is what the Node proxy sends to the Python service.
    """
    return {
        'clientContext': {
            'currentUser': {
                'accountId': 'test-user-123',
                'displayName': 'Sara Test',
                'email': 'sara@example.com'
            }
        },
        'extension': {
            'issue': {'key': 'ENG-101'}
        },
        'installContext': {
            'id': 'test-install-001'
        }
    }


@pytest.fixture
def second_user_context():
    """A different user for testing multi-user scenarios."""
    return {
        'clientContext': {
            'currentUser': {
                'accountId': 'test-user-456',
                'displayName': 'Another User',
                'email': 'another@example.com'
            }
        },
        'extension': {
            'issue': {'key': 'ENG-102'}
        }
    }


@pytest.fixture
def make_request_body(forge_context):
    """
    Helper to build request bodies with the forge context.
    
    Usage in tests:
        body = make_request_body({'action': 'list', 'issueKey': 'ENG-101'})
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
    """
    def _make(payload=None, context=None):
        return {
            'payload': payload or {},
            'forgeContext': context or forge_context,
        }
    return _make


# ============================================================================
# HELPER FUNCTIONS (available to all tests)
# ============================================================================

def post_json(client, path, payload, headers, forge_context=None):
    """
    Convenience wrapper for POSTing JSON to an endpoint.
    
    Returns the parsed JSON response.
    """
    body = {
        'payload': payload or {},
        'forgeContext': forge_context or {
            'clientContext': {'currentUser': {'accountId': 'test-user-123'}}
        }
    }
    response = client.post(path, json=body, headers=headers)
    try:
        return response.status_code, response.json()
    except Exception:
        return response.status_code, response.text


# Make the helper available as a fixture too
@pytest.fixture
def post_json_fixture():
    return post_json


# ============================================================================
# SESSION CLEANUP
# ============================================================================

def pytest_sessionfinish(session, exitstatus):
    """Clean up the temporary database file after all tests finish."""
    try:
        storage_adapter.conn.close()
    except Exception:
        pass
    
    try:
        os.close(_test_db_fd)
        os.unlink(_test_db_path)
    except Exception:
        pass