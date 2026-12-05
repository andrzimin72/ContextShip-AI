"""
End-to-end smoke tests:
  - Full pipeline from retrieval to notification
  - Multi-user collaboration scenario
"""

import pytest


class TestEndToEndSmoke:
    """End-to-end smoke tests for the full pipeline."""
    
    def test_full_pipeline_smoke(self, client, auth_headers, forge_context):
        """Should complete full pipeline without errors."""
        # Step 1: Start stream (retrieval + summarization)
        stream_body = {
            'payload': {'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/stream/start', json=stream_body, headers=auth_headers)
        assert response.status_code == 200
        
        stream_id = response.json()['streamId']
        
        # Step 2: Poll for chunks
        poll_body = {
            'payload': {'streamId': stream_id, 'lastIndex': -1},
            'forgeContext': forge_context
        }
        response = client.post('/stream/poll', json=poll_body, headers=auth_headers)
        assert response.status_code == 200
        
        # Step 3: Add annotation
        annotation_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': stream_id,
                'content': 'Great summary!'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/annotations', json=annotation_body, headers=auth_headers)
        assert response.status_code == 200
        
        # Step 4: Start discussion
        discussion_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'Should we proceed with this approach?'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=discussion_body, headers=auth_headers)
        assert response.status_code == 200
        
        # Step 5: Submit feedback
        feedback_body = {
            'payload': {
                'issueKey': 'ENG-101',
                'rating': 'up',
                'correction': '',
                'originalSummary': 'Test summary'
            },
            'forgeContext': forge_context
        }
        response = client.post('/feedback/submit', json=feedback_body, headers=auth_headers)
        assert response.status_code == 200
    
    def test_multi_user_collaboration(self, client, auth_headers, forge_context, second_user_context):
        """Should support multi-user collaboration."""
        # User 1 creates discussion
        discussion_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'Question from User 1'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=discussion_body, headers=auth_headers)
        discussion_id = response.json()['discussion']['id']
        
        # User 2 replies
        reply_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'parentId': discussion_id,
                'content': 'Reply from User 2'
            },
            'forgeContext': second_user_context
        }
        response = client.post('/collab/discussions', json=reply_body, headers=auth_headers)
        assert response.status_code == 200
        
        # User 1 resolves
        resolve_body = {
            'payload': {
                'action': 'resolve',
                'discussionId': discussion_id,
                'resolution': 'Decided'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=resolve_body, headers=auth_headers)
        assert response.status_code == 200
        assert response.json()['discussion']['resolved'] is True