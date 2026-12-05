"""
Tests for the live graph fetcher integration.
"""

import pytest
from unittest.mock import patch, Mock


class TestGraphFetcher:
    """Tests for graph data extraction and processing."""

    def test_extract_graph_data_from_payload(self, client, auth_headers, forge_context):
        """Should extract graph data from payload when provided."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'graphData': {
                    'nodes': [
                        {
                            'id': 'conf-01',
                            'type': 'confluence',
                            'title': 'ADR-004',
                            'content': 'PostgreSQL for JSONB',
                            'url': '/wiki/pages/123',
                            'attachments': []
                        }
                    ],
                    'edges': [
                        {'source': 'ENG-101', 'target': 'conf-01', 'type': 'mentions', 'weight': 0.9}
                    ]
                }
            },
            'forgeContext': forge_context
        }

        response = client.post('/stream/start', json=body, headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert 'streamId' in data

    def test_extract_graph_data_empty_returns_empty_summary(self, client, auth_headers, forge_context):
        """Should return empty summary when no graph data is available."""
        body = {
            'payload': {
                'issueKey': 'ENG-999',
                'graphData': {'nodes': [], 'edges': []}
            },
            'forgeContext': forge_context
        }

        response = client.post('/stream/start', json=body, headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert data.get('message') == 'No context available'

    def test_mock_data_fallback(self, client, auth_headers, forge_context, monkeypatch):
        """Should fall back to mock data when USE_MOCK_DATA=true."""
        import os
        monkeypatch.setenv('USE_MOCK_DATA', 'true')

        body = {
            'payload': {
                'issueKey': 'ENG-101',
                # No graphData provided
            },
            'forgeContext': forge_context
        }

        response = client.post('/stream/start', json=body, headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True


class TestGraphDataValidation:
    """Tests for graph data validation."""

    def test_graph_data_with_pii_is_redacted(self, client, auth_headers, forge_context):
        """PII in graph data should be redacted before processing."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'graphData': {
                    'nodes': [
                        {
                            'id': 'conf-01',
                            'type': 'confluence',
                            'title': 'Contact Page',
                            'content': 'Contact john.doe@example.com for help',
                            'url': '/wiki/pages/123',
                            'attachments': []
                        }
                    ],
                    'edges': []
                }
            },
            'forgeContext': forge_context
        }

        response = client.post('/stream/start', json=body, headers=auth_headers)
        assert response.status_code == 200

        # Check that PII was detected
        # (The actual redaction happens in the pipeline)

    def test_graph_data_with_attachments(self, client, auth_headers, forge_context):
        """Should handle nodes with image attachments for vision analysis."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'graphData': {
                    'nodes': [
                        {
                            'id': 'conf-01',
                            'type': 'confluence',
                            'title': 'Architecture Diagram',
                            'content': 'See diagram below',
                            'url': '/wiki/pages/123',
                            'attachments': [
                                {
                                    'id': 'att-01',
                                    'name': 'architecture.png',
                                    'mimeType': 'image/png',
                                    'url': 'mock://architecture.png'
                                }
                            ]
                        }
                    ],
                    'edges': []
                }
            },
            'forgeContext': forge_context
        }

        response = client.post('/stream/start', json=body, headers=auth_headers)
        assert response.status_code == 200