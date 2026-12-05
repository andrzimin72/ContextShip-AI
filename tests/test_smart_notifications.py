"""
Tests for Smart Notifications — all 5 sub-features.

Sub-feature 1: Change detection, preferences, tracked nodes, record references
Sub-feature 2: Slack webhooks
Sub-feature 3: Digest mode
Sub-feature 4: Staleness alerts
Sub-feature 5: External webhooks (HMAC-signed)

Test strategy:
  - Each sub-feature has its own test class
  - Tests verify happy paths, validation errors, and edge cases
  - External HTTP calls (Slack, webhook delivery) are mocked
  - Storage is cleaned between tests via the `clean_storage` fixture
"""

import pytest
import json
from unittest.mock import patch, Mock


# ============================================================================
# SUB-FEATURE 1: CHANGE DETECTION & TRACKING
# ============================================================================

class TestRecordReferences:
    """Tests for the record-references endpoint (populates the node index)."""

    def test_record_references_success(self, client, auth_headers, forge_context):
        """Should record node references and return count."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [
                    {
                        'id': 'conf-01',
                        'title': 'ADR-004',
                        'type': 'confluence',
                        'content': 'PostgreSQL for JSONB support',
                        'url': 'https://example.com/adr-004'
                    },
                    {
                        'id': 'jira-99',
                        'title': 'Security Epic',
                        'type': 'jira',
                        'content': 'Encryption at rest required',
                        'url': 'https://example.com/SEC-99'
                    }
                ]
            },
            'forgeContext': forge_context
        }

        response = client.post(
            '/smart-notifications/record-references',
            json=body,
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert data['recorded'] == 2

    def test_record_references_missing_issue_key(self, client, auth_headers, forge_context):
        """Should reject request without issueKey."""
        body = {
            'payload': {
                'nodes': [{'id': 'conf-01', 'title': 'Test', 'type': 'confluence',
                           'content': 'Test', 'url': ''}]
            },
            'forgeContext': forge_context
        }

        response = client.post(
            '/smart-notifications/record-references',
            json=body,
            headers=auth_headers
        )

        assert response.status_code == 400
        assert 'issueKey' in response.json()['error']

    def test_record_references_empty_nodes(self, client, auth_headers, forge_context):
        """Should succeed with zero nodes (records 0)."""
        body = {
            'payload': {'issueKey': 'ENG-101', 'nodes': []},
            'forgeContext': forge_context
        }

        response = client.post(
            '/smart-notifications/record-references',
            json=body,
            headers=auth_headers
        )

        assert response.status_code == 200
        assert response.json()['recorded'] == 0

    def test_record_references_then_tracked(self, client, auth_headers, forge_context):
        """After recording references, tracked endpoint should return the nodes."""
        # Record references
        record_body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [
                    {
                        'id': 'conf-01',
                        'title': 'ADR-004',
                        'type': 'confluence',
                        'content': 'PostgreSQL for JSONB support',
                        'url': 'https://example.com/adr-004'
                    }
                ]
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/record-references',
                    json=record_body, headers=auth_headers)

        # Check tracked nodes
        tracked_body = {
            'payload': {'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/tracked',
                               json=tracked_body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['count'] == 1
        assert data['nodes'][0]['node_id'] == 'conf-01'
        assert data['nodes'][0]['title'] == 'ADR-004'
        assert data['nodes'][0]['last_content_hash'] != ''

    def test_record_references_idempotent(self, client, auth_headers, forge_context):
        """Recording the same references twice should not duplicate."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [{'id': 'conf-01', 'title': 'ADR-004',
                           'type': 'confluence', 'content': 'Content', 'url': ''}]
            },
            'forgeContext': forge_context
        }

        client.post('/smart-notifications/record-references',
                    json=body, headers=auth_headers)
        client.post('/smart-notifications/record-references',
                    json=body, headers=auth_headers)

        tracked_body = {
            'payload': {'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/tracked',
                               json=tracked_body, headers=auth_headers)

        assert response.json()['count'] == 1  # Not 2


class TestChangeDetection:
    """Tests for content change detection and notification triggering."""

    def _seed_reference(self, client, auth_headers, forge_context,
                        node_id='conf-01', content='Original content'):
        """Helper to seed a tracked node reference."""
        body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [{
                    'id': node_id,
                    'title': 'ADR-004',
                    'type': 'confluence',
                    'content': content,
                    'url': 'https://example.com/adr-004'
                }]
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/record-references',
                    json=body, headers=auth_headers)

    def test_simulate_change_detects_update(self, client, auth_headers, forge_context):
        """Simulating a content change should detect it and notify."""
        self._seed_reference(client, auth_headers, forge_context)

        simulate_body = {
            'payload': {
                'nodeId': 'conf-01',
                'newContent': 'Completely rewritten content',
                'newTitle': 'ADR-004 (UPDATED)'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=simulate_body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['changed'] is True
        assert data['notifications_sent'] >= 1

    def test_simulate_change_no_change_detected(self, client, auth_headers, forge_context):
        """Simulating same content should not trigger notification."""
        self._seed_reference(client, auth_headers, forge_context, content='Same content')

        simulate_body = {
            'payload': {
                'nodeId': 'conf-01',
                'newContent': 'Same content',  # Identical
                'newTitle': 'ADR-004'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=simulate_body, headers=auth_headers)

        data = response.json()
        assert data['changed'] is False
        assert data['notifications_sent'] == 0

    def test_simulate_change_untracked_node(self, client, auth_headers, forge_context):
        """Simulating change on untracked node should report no change."""
        simulate_body = {
            'payload': {
                'nodeId': 'untracked-node',
                'newContent': 'New content',
                'newTitle': 'Unknown'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=simulate_body, headers=auth_headers)

        data = response.json()
        assert data['changed'] is False
        assert 'not tracked' in data.get('reason', '').lower()

    def test_simulate_change_missing_node_id(self, client, auth_headers, forge_context):
        """Should reject simulate request without nodeId."""
        body = {
            'payload': {'newContent': 'Content'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_detect_changes_batch(self, client, auth_headers, forge_context):
        """Should detect changes across multiple nodes in one call."""
        # Seed two references
        for node_id in ['conf-01', 'conf-02']:
            self._seed_reference(client, auth_headers, forge_context,
                                 node_id=node_id, content=f'Original {node_id}')

        detect_body = {
            'payload': {
                'nodes': [
                    {'nodeId': 'conf-01', 'content': 'Updated content 1'},
                    {'nodeId': 'conf-02', 'content': 'Updated content 2'},
                ]
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/detect',
                               json=detect_body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['nodes_checked'] == 2
        assert data['nodes_changed'] == 2


# ============================================================================
# PREFERENCES
# ============================================================================

class TestPreferences:
    """Tests for user preference management."""

    def test_get_default_preferences(self, client, auth_headers, forge_context):
        """New user should get default preferences."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/prefs/get',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        prefs = response.json()['preferences']
        assert prefs['threshold'] == 0.5
        assert prefs['enabled'] is True
        assert prefs['slack_enabled'] is False
        assert prefs['delivery_mode'] == 'immediate'
        assert prefs['digest_time'] == '09:00'
        assert prefs['timezone'] == 'UTC'

    def test_set_threshold(self, client, auth_headers, forge_context):
        """Should update threshold preference."""
        body = {
            'payload': {'threshold': 0.7},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['preferences']['threshold'] == 0.7

    def test_set_invalid_threshold_rejected(self, client, auth_headers, forge_context):
        """Should reject threshold outside 0.0-1.0 range."""
        body = {
            'payload': {'threshold': 1.5},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_apply_preset(self, client, auth_headers, forge_context):
        """Should apply preset (low/medium/high)."""
        for preset, expected in [('low', 0.7), ('medium', 0.5), ('high', 0.3)]:
            body = {
                'payload': {'preset': preset},
                'forgeContext': forge_context
            }
            response = client.post('/smart-notifications/prefs/set',
                                   json=body, headers=auth_headers)
            assert response.json()['preferences']['threshold'] == expected

    def test_apply_invalid_preset_rejected(self, client, auth_headers, forge_context):
        """Should reject unknown preset names."""
        body = {
            'payload': {'preset': 'ultra'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_toggle_enabled(self, client, auth_headers, forge_context):
        """Should toggle enabled flag."""
        body = {
            'payload': {'enabled': False},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.json()['preferences']['enabled'] is False

    def test_set_slack_enabled(self, client, auth_headers, forge_context):
        """Should set slack_enabled preference."""
        body = {
            'payload': {'slack_enabled': True},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.json()['preferences']['slack_enabled'] is True


# ============================================================================
# SUB-FEATURE 2: SLACK WEBHOOKS
# ============================================================================

class TestSlackWebhooks:
    """Tests for Slack webhook configuration."""

    def test_slack_not_configured_initially(self, client, auth_headers, forge_context):
        """Slack webhook should not be configured by default."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/slack/webhook/get',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['configured'] is False
        assert data['webhook_masked'] is None

    def test_set_slack_webhook(self, client, auth_headers, forge_context):
        """Should configure a Slack webhook URL."""
        url = 'https://hooks.slack.com/services/T00/B00/XXXXXXXXXXXXXXXX'
        body = {
            'payload': {'url': url},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/slack/webhook/set',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['configured'] is True
        assert data['webhook_masked'].startswith('https://hooks.slack.com/...')
        # Full URL should NOT be exposed
        assert 'XXXXXXXXXXXXXXXX' not in data['webhook_masked']

    def test_reject_non_https_webhook(self, client, auth_headers, forge_context):
        """Should reject non-HTTPS webhook URLs."""
        body = {
            'payload': {'url': 'http://example.com/webhook'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/slack/webhook/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_clear_slack_webhook(self, client, auth_headers, forge_context):
        """Should clear webhook with empty string."""
        # First set it
        set_body = {
            'payload': {'url': 'https://hooks.slack.com/services/T00/B00/XXXXXXXXXXXXXXXX'},
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/slack/webhook/set',
                    json=set_body, headers=auth_headers)

        # Then clear it
        clear_body = {
            'payload': {'url': ''},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/slack/webhook/set',
                               json=clear_body, headers=auth_headers)

        assert response.json()['configured'] is False

    @patch('smart_notifications.slack_dispatcher.requests.post')
    def test_send_slack_test_message(self, mock_post, client, auth_headers, forge_context):
        """Should send test message to Slack webhook."""
        # Configure webhook first
        set_body = {
            'payload': {'url': 'https://hooks.slack.com/services/T00/B00/XXXXXXXXXXXXXXXX'},
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/slack/webhook/set',
                    json=set_body, headers=auth_headers)

        # Mock successful Slack response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = 'ok'
        mock_post.return_value = mock_response

        # Send test
        test_body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/slack/test',
                               json=test_body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['sent'] is True
        assert mock_post.called


# ============================================================================
# SUB-FEATURE 3: DIGEST MODE
# ============================================================================

class TestDigestMode:
    """Tests for digest scheduling and queue management."""

    def test_set_daily_digest(self, client, auth_headers, forge_context):
        """Should configure daily digest preferences."""
        body = {
            'payload': {
                'delivery_mode': 'daily',
                'digest_time': '09:00',
                'timezone': 'America/New_York'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)

        prefs = response.json()['preferences']
        assert prefs['delivery_mode'] == 'daily'
        assert prefs['digest_time'] == '09:00'
        assert prefs['timezone'] == 'America/New_York'

    def test_set_weekly_digest(self, client, auth_headers, forge_context):
        """Should configure weekly digest with day of week."""
        body = {
            'payload': {
                'delivery_mode': 'weekly',
                'digest_day': 'monday',
                'digest_time': '10:00'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)

        prefs = response.json()['preferences']
        assert prefs['delivery_mode'] == 'weekly'
        assert prefs['digest_day'] == 'monday'

    def test_invalid_delivery_mode_rejected(self, client, auth_headers, forge_context):
        """Should reject invalid delivery mode."""
        body = {
            'payload': {'delivery_mode': 'hourly'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_invalid_digest_time_rejected(self, client, auth_headers, forge_context):
        """Should reject malformed digest time."""
        body = {
            'payload': {'digest_time': 'not-a-time'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_invalid_digest_day_rejected(self, client, auth_headers, forge_context):
        """Should reject invalid day of week."""
        body = {
            'payload': {'digest_day': 'funday'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/prefs/set',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_digest_queue_empty_initially(self, client, auth_headers, forge_context):
        """Queue should be empty for new user."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/digest/queue',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['queue'] == []
        assert response.json()['count'] == 0

    def test_digest_clear(self, client, auth_headers, forge_context):
        """Should clear the digest queue."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/digest/clear',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['cleared'] == 0  # Empty queue

    def test_digest_preview_empty_queue(self, client, auth_headers, forge_context):
        """Preview should work even with empty queue."""
        body = {
            'payload': {'delivery_mode': 'daily'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/digest/preview',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        digest = response.json()['digest']
        assert digest['total_changes'] == 0
        assert digest['groups'] == []

    def test_digest_metadata(self, client, auth_headers, forge_context):
        """Should return valid delivery modes and days."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/digest/metadata',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert 'immediate' in data['delivery_modes']
        assert 'daily' in data['delivery_modes']
        assert 'weekly' in data['delivery_modes']
        assert 'off' in data['delivery_modes']
        assert 'monday' in data['days']
        assert 'sunday' in data['days']

    def test_users_with_digest_empty(self, client, auth_headers, forge_context):
        """Should return empty list when no users have digest enabled."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/digest/users-with-digest',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['users'] == []

    def test_users_with_digest_finds_configured(self, client, auth_headers, forge_context):
        """Should find users who have digest mode enabled."""
        # Configure user with daily digest
        prefs_body = {
            'payload': {'delivery_mode': 'daily'},
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/prefs/set',
                    json=prefs_body, headers=auth_headers)

        # Query users with digest
        query_body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/digest/users-with-digest',
                               json=query_body, headers=auth_headers)

        assert response.status_code == 200
        users = response.json()['users']
        assert 'test-user-123' in users


# ============================================================================
# SUB-FEATURE 4: STALENESS ALERTS
# ============================================================================

class TestStaleness:
    """Tests for staleness detection and reporting."""

    def test_staleness_report_empty(self, client, auth_headers, forge_context):
        """Should return empty report when no nodes are tracked."""
        body = {
            'payload': {'forceRefresh': True},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/staleness/report',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['summary']['total_nodes'] == 0
        assert data['items'] == []

    def test_check_node_untracked(self, client, auth_headers, forge_context):
        """Should return 404 for untracked node."""
        body = {
            'payload': {'nodeId': 'nonexistent'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/staleness/check-node',
                               json=body, headers=auth_headers)

        assert response.status_code == 404

    def test_check_node_missing_id(self, client, auth_headers, forge_context):
        """Should reject request without nodeId."""
        body = {
            'payload': {},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/staleness/check-node',
                               json=body, headers=auth_headers)

        assert response.status_code == 400

    def test_check_tracked_node_returns_fresh(self, client, auth_headers, forge_context):
        """A just-recorded node should be classified as fresh."""
        # Record a reference (this sets last_seen_at to now)
        record_body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [{
                    'id': 'conf-01',
                    'title': 'Recent ADR',
                    'type': 'confluence',
                    'content': 'Fresh content',
                    'url': ''
                }]
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/record-references',
                    json=record_body, headers=auth_headers)

        # Check staleness
        check_body = {
            'payload': {'nodeId': 'conf-01'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/staleness/check-node',
                               json=check_body, headers=auth_headers)

        assert response.status_code == 200
        staleness = response.json()['staleness']
        assert staleness['severity'] == 'fresh'
        assert staleness['days_since_update'] < 1


# ============================================================================
# SUB-FEATURE 5: EXTERNAL WEBHOOKS
# ============================================================================

class TestExternalWebhooks:
    """Tests for external webhook management and delivery."""

    def test_create_webhook(self, client, auth_headers, forge_context):
        """Should create webhook with secret."""
        body = {
            'payload': {
                'name': 'Test Webhook',
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed', 'digest_sent']
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/create',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['success'] is True
        assert 'webhook' in data
        assert 'secret' in data  # Shown once
        assert data['webhook']['name'] == 'Test Webhook'
        assert len(data['webhook']['event_types']) == 2
        assert 'warning' in data  # Warning about saving secret

    def test_create_webhook_rejects_http(self, client, auth_headers, forge_context):
        """Should reject non-HTTPS webhook URLs."""
        body = {
            'payload': {
                'name': 'Bad Webhook',
                'url': 'http://example.com/webhook',  # HTTP, not HTTPS
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/create',
                               json=body, headers=auth_headers)
        assert response.status_code == 400
        assert 'https' in response.json()['error'].lower()

    def test_create_webhook_rejects_invalid_event_type(self, client, auth_headers, forge_context):
        """Should reject unknown event types."""
        body = {
            'payload': {
                'name': 'Bad Webhook',
                'url': 'https://example.com/webhook',
                'eventTypes': ['nonexistent_event']
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/create',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_create_webhook_requires_name(self, client, auth_headers, forge_context):
        """Should reject webhook without name."""
        body = {
            'payload': {
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/create',
                               json=body, headers=auth_headers)
        assert response.status_code == 400

    def test_list_webhooks(self, client, auth_headers, forge_context):
        """Should list all webhooks (without secrets)."""
        # Create 2 webhooks
        for i in range(2):
            body = {
                'payload': {
                    'name': f'Webhook {i}',
                    'url': f'https://example.com/webhook{i}',
                    'eventTypes': ['context_changed']
                },
                'forgeContext': forge_context
            }
            client.post('/smart-notifications/webhooks/create',
                        json=body, headers=auth_headers)

        # List them
        list_body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/webhooks/list',
                               json=list_body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert data['count'] == 2
        # Secrets should NOT be in the list response
        for wh in data['webhooks']:
            assert 'secret' not in wh
            assert 'secret_masked' in wh  # But masked version should be there

    def test_get_webhook(self, client, auth_headers, forge_context):
        """Should get a single webhook (without secret)."""
        # Create webhook
        create_body = {
            'payload': {
                'name': 'My Webhook',
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/smart-notifications/webhooks/create',
                                      json=create_body, headers=auth_headers)
        webhook_id = create_response.json()['webhook']['id']

        # Get it
        get_body = {
            'payload': {'webhookId': webhook_id},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/get',
                               json=get_body, headers=auth_headers)

        assert response.status_code == 200
        webhook = response.json()['webhook']
        assert webhook['name'] == 'My Webhook'
        assert 'secret' not in webhook

    def test_get_webhook_not_found(self, client, auth_headers, forge_context):
        """Should return 404 for nonexistent webhook."""
        body = {
            'payload': {'webhookId': 'wh_nonexistent'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/get',
                               json=body, headers=auth_headers)
        assert response.status_code == 404

    def test_update_webhook(self, client, auth_headers, forge_context):
        """Should update webhook properties."""
        # Create webhook
        create_body = {
            'payload': {
                'name': 'Original',
                'url': 'https://example.com/original',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/smart-notifications/webhooks/create',
                                      json=create_body, headers=auth_headers)
        webhook_id = create_response.json()['webhook']['id']

        # Update it
        update_body = {
            'payload': {
                'webhookId': webhook_id,
                'name': 'Updated',
                'active': False
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/update',
                               json=update_body, headers=auth_headers)

        assert response.status_code == 200
        webhook = response.json()['webhook']
        assert webhook['name'] == 'Updated'
        assert webhook['active'] is False

    def test_delete_webhook(self, client, auth_headers, forge_context):
        """Should delete webhook."""
        # Create webhook
        create_body = {
            'payload': {
                'name': 'To Delete',
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/smart-notifications/webhooks/create',
                                      json=create_body, headers=auth_headers)
        webhook_id = create_response.json()['webhook']['id']

        # Delete it
        delete_body = {
            'payload': {'webhookId': webhook_id},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/delete',
                               json=delete_body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['deleted'] is True

        # Verify it's gone
        list_body = {'payload': {}, 'forgeContext': forge_context}
        list_response = client.post('/smart-notifications/webhooks/list',
                                    json=list_body, headers=auth_headers)
        assert list_response.json()['count'] == 0

    def test_regenerate_secret(self, client, auth_headers, forge_context):
        """Should regenerate webhook secret."""
        # Create webhook
        create_body = {
            'payload': {
                'name': 'Test',
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/smart-notifications/webhooks/create',
                                      json=create_body, headers=auth_headers)
        webhook_id = create_response.json()['webhook']['id']
        old_secret = create_response.json()['secret']

        # Regenerate
        regen_body = {
            'payload': {'webhookId': webhook_id},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/regenerate-secret',
                               json=regen_body, headers=auth_headers)

        assert response.status_code == 200
        new_secret = response.json()['secret']
        assert new_secret != old_secret
        assert len(new_secret) > 20  # Should be a substantial secret

    @patch('smart_notifications.webhooks.requests.post')
    def test_webhook_delivery_with_signature(self, mock_post, client, auth_headers, forge_context):
        """Should sign webhook payloads with HMAC-SHA256."""
        # Create webhook
        create_body = {
            'payload': {
                'name': 'Signed Webhook',
                'url': 'https://example.com/webhook',
                'eventTypes': ['context_changed']
            },
            'forgeContext': forge_context
        }
        create_response = client.post('/smart-notifications/webhooks/create',
                                      json=create_body, headers=auth_headers)
        webhook_id = create_response.json()['webhook']['id']

        # Mock successful delivery
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = 'OK'
        mock_post.return_value = mock_response

        # Send test event
        test_body = {
            'payload': {'webhookId': webhook_id},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/webhooks/test',
                               json=test_body, headers=auth_headers)

        assert response.status_code == 200
        assert response.json()['success'] is True
        assert mock_post.called

        # Verify signature header was sent
        call_args = mock_post.call_args
        headers = call_args[1]['headers']
        assert 'X-ContextShip-Signature' in headers
        assert headers['X-ContextShip-Signature'].startswith('sha256=')

    def test_webhook_metadata(self, client, auth_headers, forge_context):
        """Should return available event types and limits."""
        body = {'payload': {}, 'forgeContext': forge_context}
        response = client.post('/smart-notifications/webhooks/metadata',
                               json=body, headers=auth_headers)

        assert response.status_code == 200
        data = response.json()
        assert 'context_changed' in data['event_types']
        assert 'digest_sent' in data['event_types']
        assert 'staleness_detected' in data['event_types']
        assert data['max_webhooks'] > 0


# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class TestSmartNotificationsIntegration:
    """Integration tests that span multiple sub-features."""

    def test_full_flow_record_detect_notify(self, client, auth_headers, forge_context):
        """End-to-end: record references, simulate change, verify notification."""
        # Step 1: Record references
        record_body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [{
                    'id': 'conf-01',
                    'title': 'ADR-004',
                    'type': 'confluence',
                    'content': 'Original content',
                    'url': 'https://example.com/adr-004'
                }]
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/record-references',
                    json=record_body, headers=auth_headers)

        # Step 2: Verify tracked
        tracked_body = {
            'payload': {'issueKey': 'ENG-101'},
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/tracked',
                               json=tracked_body, headers=auth_headers)
        assert response.json()['count'] == 1

        # Step 3: Simulate change
        simulate_body = {
            'payload': {
                'nodeId': 'conf-01',
                'newContent': 'Completely new content',
                'newTitle': 'ADR-004 (UPDATED)'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=simulate_body, headers=auth_headers)
        assert response.json()['changed'] is True
        assert response.json()['notifications_sent'] >= 1

    def test_digest_mode_queues_instead_of_immediate(self, client, auth_headers, forge_context):
        """When digest mode is set, changes should be queued not sent immediately."""
        # Set user to daily digest
        prefs_body = {
            'payload': {
                'delivery_mode': 'daily',
                'slack_enabled': True
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/prefs/set',
                    json=prefs_body, headers=auth_headers)

        # Configure a Slack webhook (so digest would send somewhere)
        slack_body = {
            'payload': {'url': 'https://hooks.slack.com/services/T00/B00/XXXXXXXXXXXXXXXX'},
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/slack/webhook/set',
                    json=slack_body, headers=auth_headers)

        # Record reference
        record_body = {
            'payload': {
                'issueKey': 'ENG-101',
                'nodes': [{
                    'id': 'conf-01',
                    'title': 'ADR-004',
                    'type': 'confluence',
                    'content': 'Original',
                    'url': ''
                }]
            },
            'forgeContext': forge_context
        }
        client.post('/smart-notifications/record-references',
                    json=record_body, headers=auth_headers)

        # Simulate change
        simulate_body = {
            'payload': {
                'nodeId': 'conf-01',
                'newContent': 'Updated content',
                'newTitle': 'ADR-004 (UPDATED)'
            },
            'forgeContext': forge_context
        }
        response = client.post('/smart-notifications/simulate',
                               json=simulate_body, headers=auth_headers)

        # Verify: in-app notification still sent, but Slack delivery queued
        data = response.json()
        assert data['changed'] is True
        # The slack.digest_queued_users should be > 0
        assert data.get('slack', {}).get('digest_queued_users', 0) >= 1