"""
Tests for collaboration features:
  - Annotations (create, list, react, delete, permissions)
  - Discussions (create, threading, resolve/unresolve, mentions)
  - Templates (create, versioning, ratings, variables, search)
"""

import pytest
import time


# ============================================================================
# ANNOTATIONS
# ============================================================================

class TestAnnotations:
    """Tests for annotation CRUD operations."""
    
    def test_create_annotation_success(self, client, auth_headers, forge_context):
        """Should create annotation with all required fields."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'This ADR is outdated'
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data['success'] is True
        assert data['annotation']['content'] == 'This ADR is outdated'
        assert data['annotation']['author']['accountId'] == 'test-user-123'
    
    def test_create_annotation_missing_fields(self, client, auth_headers, forge_context):
        """Should reject annotation with missing required fields."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                # Missing targetType, targetId, content
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
        assert response.status_code == 400
    
    def test_create_annotation_empty_content(self, client, auth_headers, forge_context):
        """Should reject annotation with empty content."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': ''
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
        assert response.status_code == 400
        assert 'empty' in response.json()['error'].lower()
    
    def test_create_annotation_content_too_long(self, client, auth_headers, forge_context):
        """Should reject annotation with content > 2000 chars."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'x' * 2001
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
        assert response.status_code == 400
    
    def test_create_annotation_invalid_target_type(self, client, auth_headers, forge_context):
        """Should reject annotation with invalid target type."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'invalid_type',
                'targetId': 'stream_123',
                'content': 'Some content'
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/annotations', json=body, headers=auth_headers)
        assert response.status_code == 400
    
    def test_list_annotations_by_issue(self, client, auth_headers, forge_context):
        """Should list all annotations for an issue."""
        # Create 3 annotations
        for i in range(3):
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': 'ENG-101',
                    'targetType': 'summary',
                    'targetId': 'stream_123',
                    'content': f'Annotation {i}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # List them
        list_body = {
            'payload': {'action': 'list', 'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/collab/annotations', json=list_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert len(data['annotations']) == 3
    
    def test_list_annotations_by_target(self, client, auth_headers, forge_context):
        """Should list annotations for a specific target."""
        # Create annotations on different targets
        for target_id in ['stream_123', 'stream_456', 'stream_123']:
            body = {
                'payload': {
                    'action': 'create',
                    'issueKey': 'ENG-101',
                    'targetType': 'summary',
                    'targetId': target_id,
                    'content': f'Annotation on {target_id}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # List for stream_123 only
        list_body = {
            'payload': {'action': 'list', 'targetId': 'stream_123'},
            'forgeContext': forge_context
        }
        response = client.post('/collab/annotations', json=list_body, headers=auth_headers)
        
        data = response.json()
        assert len(data['annotations']) == 2
    
    def test_toggle_reaction(self, client, auth_headers, forge_context):
        """Should add and remove reactions."""
        # Create annotation
        create_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'Test annotation'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/annotations', json=create_body, headers=auth_headers)
        annotation_id = create_response.json()['annotation']['id']
        
        # Add 👍 reaction
        react_body = {
            'payload': {
                'action': 'react',
                'annotationId': annotation_id,
                'emoji': '👍'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/annotations', json=react_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert '👍' in data['annotation']['reactions']
        assert 'test-user-123' in data['annotation']['reactions']['👍']
        
        # Toggle off (remove reaction)
        response = client.post('/collab/annotations', json=react_body, headers=auth_headers)
        data = response.json()
        assert '👍' not in data['annotation']['reactions']
    
    def test_delete_annotation_by_author(self, client, auth_headers, forge_context):
        """Author should be able to delete their own annotation."""
        # Create annotation
        create_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'To be deleted'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/annotations', json=create_body, headers=auth_headers)
        annotation_id = create_response.json()['annotation']['id']
        
        # Delete it
        delete_body = {
            'payload': {
                'action': 'delete',
                'annotationId': annotation_id
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/annotations', json=delete_body, headers=auth_headers)
        
        assert response.status_code == 200
        assert response.json()['success'] is True
        
        # Verify it's gone
        list_body = {
            'payload': {'action': 'list', 'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        list_response = client.post('/collab/annotations', json=list_body, headers=auth_headers)
        assert len(list_response.json()['annotations']) == 0
    
    def test_delete_annotation_by_non_author_fails(self, client, auth_headers, forge_context, second_user_context):
        """Non-author should NOT be able to delete someone else's annotation."""
        # User 1 creates annotation
        create_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'User 1 annotation'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/annotations', json=create_body, headers=auth_headers)
        annotation_id = create_response.json()['annotation']['id']
        
        # User 2 tries to delete it
        delete_body = {
            'payload': {
                'action': 'delete',
                'annotationId': annotation_id
            },
            'forgeContext': second_user_context
        }
        response = client.post('/collab/annotations', json=delete_body, headers=auth_headers)
        
        assert response.status_code == 403
        assert 'author' in response.json()['error'].lower()


# ============================================================================
# DISCUSSIONS
# ============================================================================

class TestDiscussions:
    """Tests for discussion threading and resolution."""
    
    def test_create_discussion_success(self, client, auth_headers, forge_context):
        """Should create a top-level discussion."""
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'Should we use PostgreSQL or MongoDB?'
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/discussions', json=body, headers=auth_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data['success'] is True
        assert data['discussion']['content'] == 'Should we use PostgreSQL or MongoDB?'
        assert data['discussion']['parent_id'] is None
        assert data['discussion']['root_id'] == data['discussion']['id']
    
    def test_create_reply(self, client, auth_headers, forge_context):
        """Should create a reply to an existing discussion."""
        # Create parent discussion
        parent_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'Parent discussion'
            },
            'forgeContext': forge_context
        }
        parent_response = client.post('/collab/discussions', json=parent_body, headers=auth_headers)
        parent_id = parent_response.json()['discussion']['id']
        
        # Create reply
        reply_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'parentId': parent_id,
                'content': 'Reply to parent'
            },
            'forgeContext': forge_context
        }
        reply_response = client.post('/collab/discussions', json=reply_body, headers=auth_headers)
        
        assert reply_response.status_code == 200
        reply_data = reply_response.json()['discussion']
        assert reply_data['parent_id'] == parent_id
        assert reply_data['root_id'] == parent_id  # Root is the parent
    
    def test_list_discussions_threaded(self, client, auth_headers, forge_context):
        """Should return discussions in threaded structure."""
        # Create parent + 2 replies
        parent_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'Parent'
            },
            'forgeContext': forge_context
        }
        parent_response = client.post('/collab/discussions', json=parent_body, headers=auth_headers)
        parent_id = parent_response.json()['discussion']['id']
        
        for i in range(2):
            reply_body = {
                'payload': {
                    'action': 'create',
                    'issueKey': 'ENG-101',
                    'parentId': parent_id,
                    'content': f'Reply {i}'
                },
                'forgeContext': forge_context
            }
            client.post('/collab/discussions', json=reply_body, headers=auth_headers)
        
        # List discussions
        list_body = {
            'payload': {'action': 'list', 'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=list_body, headers=auth_headers)
        
        data = response.json()
        assert len(data['threads']) == 1  # One top-level thread
        assert len(data['threads'][0]['replies']) == 2  # Two replies
    
    def test_resolve_discussion(self, client, auth_headers, forge_context):
        """Should mark discussion as resolved."""
        # Create discussion
        create_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'To be resolved'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/discussions', json=create_body, headers=auth_headers)
        discussion_id = create_response.json()['discussion']['id']
        
        # Resolve it
        resolve_body = {
            'payload': {
                'action': 'resolve',
                'discussionId': discussion_id,
                'resolution': 'We decided on PostgreSQL'
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=resolve_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()['discussion']
        assert data['resolved'] is True
        assert data['resolution'] == 'We decided on PostgreSQL'
    
    def test_unresolve_discussion(self, client, auth_headers, forge_context):
        """Should reopen a resolved discussion."""
        # Create and resolve
        create_body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'content': 'To be resolved then reopened'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/discussions', json=create_body, headers=auth_headers)
        discussion_id = create_response.json()['discussion']['id']
        
        resolve_body = {
            'payload': {'action': 'resolve', 'discussionId': discussion_id},
            'forgeContext': forge_context
        }
        client.post('/collab/discussions', json=resolve_body, headers=auth_headers)
        
        # Unresolve
        unresolve_body = {
            'payload': {'action': 'unresolve', 'discussionId': discussion_id},
            'forgeContext': forge_context
        }
        response = client.post('/collab/discussions', json=unresolve_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()['discussion']
        assert data['resolved'] is False
        assert data['resolution'] is None


# ============================================================================
# TEMPLATES
# ============================================================================

class TestTemplates:
    """Tests for template creation, versioning, and ratings."""
    
    def test_create_template_success(self, client, auth_headers, forge_context):
        """Should create template with variables."""
        body = {
            'payload': {
                'action': 'create',
                'name': 'Security Checklist',
                'description': 'Standard security review template',
                'content': '# Security Review for {{project_name}}\n\n- [ ] Encryption\n- [ ] Auth',
                'category': 'security',
                'tags': ['security', 'compliance']
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/templates', json=body, headers=auth_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data['success'] is True
        template = data['template']
        assert template['name'] == 'Security Checklist'
        assert template['category'] == 'security'
        assert 'project_name' in template['variables']
        assert template['version'] == 1
    
    def test_create_template_invalid_category(self, client, auth_headers, forge_context):
        """Should reject template with invalid category."""
        body = {
            'payload': {
                'action': 'create',
                'name': 'Test',
                'content': 'Test content',
                'category': 'invalid_category'
            },
            'forgeContext': forge_context
        }
        
        response = client.post('/collab/templates', json=body, headers=auth_headers)
        assert response.status_code == 400
    
    def test_update_template_creates_new_version(self, client, auth_headers, forge_context):
        """Updating content should create a new version."""
        # Create template
        create_body = {
            'payload': {
                'action': 'create',
                'name': 'Test Template',
                'content': 'Version 1 content',
                'category': 'custom'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/templates', json=create_body, headers=auth_headers)
        template_id = create_response.json()['template']['id']
        
        # Update content
        update_body = {
            'payload': {
                'action': 'update',
                'templateId': template_id,
                'content': 'Version 2 content',
                'changeNote': 'Updated security section'
            },
            'forgeContext': forge_context
        }
        update_response = client.post('/collab/templates', json=update_body, headers=auth_headers)
        
        assert update_response.status_code == 200
        template = update_response.json()['template']
        assert template['version'] == 2
        assert template['content'] == 'Version 2 content'
        assert len(template['version_history']) == 2
    
    def test_rate_template(self, client, auth_headers, forge_context, second_user_context):
        """Should allow users to rate templates."""
        # Create template
        create_body = {
            'payload': {
                'action': 'create',
                'name': 'Rateable Template',
                'content': 'Content',
                'category': 'custom'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/templates', json=create_body, headers=auth_headers)
        template_id = create_response.json()['template']['id']
        
        # User 1 rates 5 stars
        rate_body = {
            'payload': {
                'action': 'rate',
                'templateId': template_id,
                'rating': 5
            },
            'forgeContext': forge_context
        }
        client.post('/collab/templates', json=rate_body, headers=auth_headers)
        
        # User 2 rates 3 stars
        rate_body['forgeContext'] = second_user_context
        rate_body['payload']['rating'] = 3
        client.post('/collab/templates', json=rate_body, headers=auth_headers)
        
        # Check average
        get_body = {
            'payload': {'action': 'get', 'templateId': template_id},
            'forgeContext': forge_context
        }
        response = client.post('/collab/templates', json=get_body, headers=auth_headers)
        template = response.json()['template']
        
        assert template['rating'] == 4.0  # (5 + 3) / 2
        assert template['rating_count'] == 2
    
    def test_rate_template_invalid_rating(self, client, auth_headers, forge_context):
        """Should reject ratings outside 1-5 range."""
        # Create template
        create_body = {
            'payload': {
                'action': 'create',
                'name': 'Test',
                'content': 'Content',
                'category': 'custom'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/templates', json=create_body, headers=auth_headers)
        template_id = create_response.json()['template']['id']
        
        # Try to rate 6 stars
        rate_body = {
            'payload': {
                'action': 'rate',
                'templateId': template_id,
                'rating': 6
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/templates', json=rate_body, headers=auth_headers)
        assert response.status_code == 400
    
    def test_list_templates_with_filters(self, client, auth_headers, forge_context):
        """Should filter templates by category and search."""
        # Create 3 templates in different categories
        for i, (name, category) in enumerate([
            ('Security A', 'security'),
            ('Security B', 'security'),
            ('Architecture C', 'architecture')
        ]):
            body = {
                'payload': {
                    'action': 'create',
                    'name': name,
                    'content': f'Content {i}',
                    'category': category
                },
                'forgeContext': forge_context
            }
            client.post('/collab/templates', json=body, headers=auth_headers)
        
        # Filter by category
        list_body = {
            'payload': {'action': 'list', 'category': 'security'},
            'forgeContext': forge_context
        }
        response = client.post('/collab/templates', json=list_body, headers=auth_headers)
        
        data = response.json()
        assert len(data['templates']) == 2
        assert all(t['category'] == 'security' for t in data['templates'])
        
        # Search by name
        list_body['payload'] = {'action': 'list', 'search': 'Security A'}
        response = client.post('/collab/templates', json=list_body, headers=auth_headers)
        
        data = response.json()
        assert len(data['templates']) == 1
        assert data['templates'][0]['name'] == 'Security A'
    
    def test_delete_template_by_author(self, client, auth_headers, forge_context):
        """Author should be able to delete their template."""
        # Create template
        create_body = {
            'payload': {
                'action': 'create',
                'name': 'To Delete',
                'content': 'Content',
                'category': 'custom'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/templates', json=create_body, headers=auth_headers)
        template_id = create_response.json()['template']['id']
        
        # Delete it
        delete_body = {
            'payload': {
                'action': 'delete',
                'templateId': template_id
            },
            'forgeContext': forge_context
        }
        response = client.post('/collab/templates', json=delete_body, headers=auth_headers)
        
        assert response.status_code == 200
        assert response.json()['success'] is True
        
        # Verify it's gone
        get_body = {
            'payload': {'action': 'get', 'templateId': template_id},
            'forgeContext': forge_context
        }
        get_response = client.post('/collab/templates', json=get_body, headers=auth_headers)
        assert get_response.status_code == 404
    
    def test_delete_template_by_non_author_fails(self, client, auth_headers, forge_context, second_user_context):
        """Non-author should NOT be able to delete someone else's template."""
        # User 1 creates template
        create_body = {
            'payload': {
                'action': 'create',
                'name': 'User 1 Template',
                'content': 'Content',
                'category': 'custom'
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/collab/templates', json=create_body, headers=auth_headers)
        template_id = create_response.json()['template']['id']
        
        # User 2 tries to delete it
        delete_body = {
            'payload': {
                'action': 'delete',
                'templateId': template_id
            },
            'forgeContext': second_user_context
        }
        response = client.post('/collab/templates', json=delete_body, headers=auth_headers)
        
        assert response.status_code == 403