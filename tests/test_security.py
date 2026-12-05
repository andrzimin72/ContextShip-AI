"""
Tests for security features:
  - PII detection and redaction
  - Audit logging and chain integrity
"""

import pytest


# ============================================================================
# PII DETECTION
# ============================================================================

class TestPIIDetection:
    """Tests for PII detection and redaction."""
    
    def test_detect_email(self, client, auth_headers):
        """Should detect and redact email addresses."""
        body = {
            'payload': {
                'content': 'Contact john.doe@example.com for help',
                'contentType': 'text'
            }
        }
        
        response = client.post('/security/pii-scan', json=body, headers=auth_headers)
        assert response.status_code == 200
        
        data = response.json()
        assert data['pii_detected'] is True
        assert 'john.doe@example.com' not in data['redacted_content']
        assert '[EMAIL_REDACTED]' in data['redacted_content']
    
    def test_detect_phone(self, client, auth_headers):
        """Should detect and redact phone numbers."""
        body = {
            'payload': {
                'content': 'Call 555-123-4567 for support',
                'contentType': 'text'
            }
        }
        
        response = client.post('/security/pii-scan', json=body, headers=auth_headers)
        data = response.json()
        
        assert data['pii_detected'] is True
        assert '555-123-4567' not in data['redacted_content']
        assert '[PHONE_REDACTED]' in data['redacted_content']
    
    def test_detect_ssn(self, client, auth_headers):
        """Should detect and redact SSN."""
        body = {
            'payload': {
                'content': 'SSN: 123-45-6789',
                'contentType': 'text'
            }
        }
        
        response = client.post('/security/pii-scan', json=body, headers=auth_headers)
        data = response.json()
        
        assert data['pii_detected'] is True
        assert '123-45-6789' not in data['redacted_content']
        assert '[SSN_REDACTED]' in data['redacted_content']
    
    def test_no_pii_clean_content(self, client, auth_headers):
        """Should pass through clean content unchanged."""
        body = {
            'payload': {
                'content': 'This is clean content with no PII',
                'contentType': 'text'
            }
        }
        
        response = client.post('/security/pii-scan', json=body, headers=auth_headers)
        data = response.json()
        
        assert data['pii_detected'] is False
        assert data['redacted_content'] == 'This is clean content with no PII'
    
    def test_detect_multiple_pii_types(self, client, auth_headers):
        """Should detect multiple PII types in same content."""
        body = {
            'payload': {
                'content': 'Email: test@example.com, Phone: 555-123-4567, SSN: 123-45-6789',
                'contentType': 'text'
            }
        }
        
        response = client.post('/security/pii-scan', json=body, headers=auth_headers)
        data = response.json()
        
        assert data['pii_detected'] is True
        assert data['total_findings'] >= 3
        assert 'test@example.com' not in data['redacted_content']
        assert '555-123-4567' not in data['redacted_content']
        assert '123-45-6789' not in data['redacted_content']


# ============================================================================
# AUDIT LOGGING
# ============================================================================

class TestAuditLogging:
    """Tests for audit log creation and retrieval."""
    
    def test_audit_log_created_on_request(self, client, auth_headers, forge_context):
        """Should create audit log entry when request is made."""
        # Make a request that triggers audit logging
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'Test annotation'
            },
            'forgeContext': forge_context
        }
        client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # Check audit logs
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        audit_body = {
            'payload': {
                'action': 'query',
                'date': today
            }
        }
        response = client.post('/security/audit-logs', json=audit_body, headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert len(data['data']['events']) > 0
    
    def test_audit_log_contains_actor(self, client, auth_headers, forge_context):
        """Audit log should include who performed the action."""
        # Make request
        body = {
            'payload': {
                'action': 'create',
                'issueKey': 'ENG-101',
                'targetType': 'summary',
                'targetId': 'stream_123',
                'content': 'Test'
            },
            'forgeContext': forge_context
        }
        client.post('/collab/annotations', json=body, headers=auth_headers)
        
        # Check audit log
        today = __import__('datetime').datetime.utcnow().strftime('%Y-%m-%d')
        audit_body = {
            'payload': {'action': 'query', 'date': today}
        }
        response = client.post('/security/audit-logs', json=audit_body, headers=auth_headers)
        
        events = response.json()['data']['events']
        assert len(events) > 0
        
        # Find the annotation creation event
        annotation_events = [e for e in events if e.get('event_type') == 'annotation_created']
        assert len(annotation_events) > 0
        
        event = annotation_events[0]
        assert event['actor'] == 'test-user-123'