"""
Tests for analytics features:
  - Usage analytics
  - ROI calculation
  - Knowledge gap detection
"""

import pytest


# ============================================================================
# USAGE ANALYTICS
# ============================================================================

class TestUsageAnalytics:
    """Tests for usage tracking and analytics."""
    
    def test_usage_analytics_tracks_requests(self, client, auth_headers, forge_context):
        """Should track request counts."""
        # Make several requests
        for i in range(5):
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': f'ENG-{100+i}',
                    'targetType': 'summary',
                    'targetId': f'stream_{i}',
                    'content': f'Annotation {i}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # Get analytics
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        analytics_body = {
            'payload': {
                'startDate': today,
                'endDate': today,
                'section': 'usage'
            }
        }
        response = client.post('/analytics/view', json=analytics_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data['usage']['summary']['total_requests'] >= 5
    
    def test_usage_analytics_by_team(self, client, auth_headers, forge_context, second_user_context):
        """Should track usage by team."""
        # User 1 makes requests for ENG team
        for i in range(3):
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': f'ENG-{100+i}',
                    'targetType': 'summary',
                    'targetId': f'stream_{i}',
                    'content': f'ENG annotation {i}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # User 2 makes requests for SEC team
        for i in range(2):
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': f'SEC-{200+i}',
                    'targetType': 'summary',
                    'targetId': f'stream_sec_{i}',
                    'content': f'SEC annotation {i}'
                },
                'forgeContext': second_user_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # Get analytics
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        analytics_body = {
            'payload': {
                'startDate': today,
                'endDate': today,
                'section': 'usage'
            }
        }
        response = client.post('/analytics/view', json=analytics_body, headers=auth_headers)
        
        data = response.json()
        by_team = data['usage']['by_team']
        
        assert 'engineering' in by_team
        assert 'security' in by_team
        assert by_team['engineering']['requests'] >= 3
        assert by_team['security']['requests'] >= 2


# ============================================================================
# ROI CALCULATION
# ============================================================================

class TestROICalculation:
    """Tests for ROI calculation."""
    
    def test_roi_calculation_basic(self, client, auth_headers, forge_context):
        """Should calculate basic ROI metrics."""
        # Make some requests
        for i in range(10):
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': f'ENG-{100+i}',
                    'targetType': 'summary',
                    'targetId': f'stream_{i}',
                    'content': f'Annotation {i}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # Get ROI
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        roi_body = {
            'payload': {
                'startDate': today,
                'endDate': today
            }
        }
        response = client.post('/analytics/roi', json=roi_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        
        assert 'financials' in data['roi']
        assert 'total_value_generated_usd' in data['roi']['financials']
        assert 'total_ai_cost_usd' in data['roi']['financials']
        assert 'roi_percentage' in data['roi']['financials']
        
        # ROI should be positive (value > cost)
        assert data['roi']['financials']['roi_percentage'] > 0


# ============================================================================
# KNOWLEDGE GAPS
# ============================================================================

class TestKnowledgeGaps:
    """Tests for knowledge gap detection."""
    
    def test_knowledge_gap_detection(self, client, auth_headers, forge_context):
        """Should detect knowledge gaps from low-quality retrievals."""
        # Simulate multiple requests with poor retrieval quality
        # (This would require setting up specific test data)
        
        # For now, just verify the endpoint works
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        analytics_body = {
            'payload': {
                'startDate': today,
                'endDate': today,
                'section': 'knowledge_gaps'
            }
        }
        response = client.post('/analytics/view', json=analytics_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert 'knowledge_gaps' in data