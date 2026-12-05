"""
Smoke tests run against production after deployment.
These verify the deployed service is actually working.
"""

import os
import requests
import pytest


PYTHON_SERVICE_URL = os.environ.get('PYTHON_SERVICE_URL', 'http://localhost:8000')
API_KEY = os.environ.get('CONTEXTSHIP_API_KEY', 'test-key')


@pytest.fixture
def headers():
    return {
        'X-API-Key': API_KEY,
        'Content-Type': 'application/json',
    }


class TestProductionSmoke:
    """Smoke tests for production deployment."""
    
    def test_health_endpoint(self, headers):
        """Health endpoint should respond."""
        response = requests.get(f'{PYTHON_SERVICE_URL}/health', timeout=10)
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == 'healthy'
    
    def test_authenticated_endpoint(self, headers):
        """Authenticated endpoint should accept valid API key."""
        response = requests.post(
            f'{PYTHON_SERVICE_URL}/smart-notifications/digest/metadata',
            json={'payload': {}, 'forgeContext': {}},
            headers=headers,
            timeout=10
        )
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
    
    def test_unauthenticated_rejected(self):
        """Endpoint should reject requests without API key."""
        response = requests.post(
            f'{PYTHON_SERVICE_URL}/smart-notifications/digest/metadata',
            json={'payload': {}, 'forgeContext': {}},
            timeout=10
        )
        assert response.status_code == 401
    
    def test_wrong_api_key_rejected(self):
        """Endpoint should reject wrong API key."""
        response = requests.post(
            f'{PYTHON_SERVICE_URL}/smart-notifications/digest/metadata',
            json={'payload': {}, 'forgeContext': {}},
            headers={'X-API-Key': 'wrong-key-12345'},
            timeout=10
        )
        assert response.status_code == 401