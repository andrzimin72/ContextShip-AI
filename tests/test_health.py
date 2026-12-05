"""
Sample tests to verify the test infrastructure works.

These tests cover:
  1. Health endpoint (no auth required)
  2. Authentication enforcement (missing/wrong API key)
  3. A real CRUD operation (annotation creation)
  4. Storage isolation (data doesn't leak between tests)
"""

import pytest


# ============================================================================
# TEST 1: Health endpoint (simplest possible test)
# ============================================================================

class TestHealthEndpoint:
    """Tests for the /health endpoint."""
    
    def test_health_returns_200(self, client):
        """Health endpoint should return 200 OK."""
        response = client.get('/health')
        assert response.status_code == 200
    
    def test_health_returns_expected_fields(self, client):
        """Health response should include status, storage_backend, timestamp."""
        response = client.get('/health')
        data = response.json()
        
        assert data['status'] == 'healthy'
        assert data['storage_backend'] == 'sqlite'
        assert 'timestamp' in data
        assert 'version' in data
    
    def test_health_does_not_require_auth(self, client):
        """Health endpoint should work without an API key."""
        # No X-API-Key header
        response = client.get('/health')
        assert response.status_code == 200


# ============================================================================
# TEST 2: Authentication enforcement
# ============================================================================

class TestAuthentication:
    """Tests that verify API key authentication works."""
    
    def test_missing_api_key_returns_401(self, client):
        """Requests without X-API-Key should be rejected."""
        response = client.post(
            '/collab/annotations',
            json={'payload': {}, 'forgeContext': {}}
        )
        assert response.status_code == 401
    
    def test_wrong_api_key_returns_401(self, client, invalid_auth_headers):
        """Requests with wrong API key should be rejected."""
        response = client.post(
            '/collab/annotations',
            json={'payload': {}, 'forgeContext': {}},
            headers=invalid_auth_headers
        )
        assert response.status_code == 401
    
    def test_correct_api_key_passes(self, client, auth_headers, make_request_body):
        """Requests with correct API key should succeed (or fail for other reasons)."""
        # This request will fail with 400 (missing required fields),
        # but it should NOT fail with 401 (auth passed)
        body = make_request_body({'action': 'list'})
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        assert response.status_code != 401  # Auth passed


# ============================================================================
# TEST 3: Real CRUD operation (annotation creation)
# ============================================================================

class TestAnnotationCRUD:
    """Tests for annotation creation and retrieval."""
    
    def test_create_annotation_success(
        self, client, auth_headers, forge_context
    ):
        """Should successfully create an annotation."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'This ADR is outdated — see ADR-012'
            },
            'forgeContext': forge_context
        }
        
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert 'annotation' in data
        
        ann = data['annotation']
        assert ann['content'] == 'This ADR is outdated — see ADR-012'
        assert ann['issue_key'] == 'ENG-101'
        assert ann['target_type'] == 'summary'
        assert ann['author']['accountId'] == 'test-user-123'
        assert ann['author']['displayName'] == 'Sara Test'
        assert ann['id'].startswith('ann_')
    
    def test_create_annotation_empty_content_returns_400(
        self, client, auth_headers, forge_context
    ):
        """Should reject annotations with empty content."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': ''  # Empty!
            },
            'forgeContext': forge_context
        }
        
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data['success'] is False
        assert 'error' in data
    
    def test_create_annotation_invalid_target_type_returns_400(
        self, client, auth_headers, forge_context
    ):
        """Should reject annotations with invalid target type."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'invalid_type',  # Not in VALID_TARGET_TYPES
                'targetId': 'stream_123',
                'content': 'Some content'
            },
            'forgeContext': forge_context
        }
        
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        
        assert response.status_code == 400
    
    def test_list_annotations_returns_created_ones(
        self, client, auth_headers, forge_context
    ):
        """Should list annotations that were created."""
        # Create two annotations
        for content in ['First annotation', 'Second annotation']:
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': 'ENG-101',
                    'targetType': 'summary',
                    'targetId': 'stream_123',
                    'content': content
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # List them
        list_body = {
            'payload': {
                'action': 'list',
                'issueKey': 'ENG-101'
            },
            'forgeContext': forge_context
        }
        response = client.post(
            '/collab/annotations',
            json=list_body,
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert len(data['annotations']) == 2
        
        contents = {a['content'] for a in data['annotations']}
        assert contents == {'First annotation', 'Second annotation'}


# ============================================================================
# TEST 4: Storage isolation between tests
# ============================================================================

class TestStorageIsolation:
    """Verifies that data doesn't leak between tests."""
    
    def test_storage_starts_empty_a(self, client, auth_headers, forge_context):
        """First test in isolation group — storage should be empty."""
        body = {
            'payload': {'action': 'list', 'issueKey': 'ENG-999'},
            'forgeContext': forge_context
        }
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        data = response.json()
        assert len(data['annotations']) == 0
    
    def test_storage_starts_empty_b(self, client, auth_headers, forge_context):
        """
        Second test in isolation group — storage should STILL be empty.
        
        If this test fails, it means data from test_a leaked into test_b,
        which means the clean_storage fixture isn't working.
        """
        body = {
            'payload': {'action': 'list', 'issueKey': 'ENG-999'},
            'forgeContext': forge_context
        }
        response = client.post(
            '/collab/annotations',
            json=body,
            headers=auth_headers
        )
        data = response.json()
        assert len(data['annotations']) == 0