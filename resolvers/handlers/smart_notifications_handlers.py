"""
Smart Notifications Handlers — HTTP Adapter Layer

This module provides the HTTP handler layer for all smart notification features.
It sits between the FastAPI routes (main.py) and the pure logic packages
(smart_notifications/).

Architecture:
  FastAPI routes (main.py)
      ↓
  This module (handlers)
      ↓
  smart_notifications/ package (pure logic)
      ├── events.py              (event emitter)
      ├── webhooks.py            (webhook registry & dispatcher)
      ├── slack_dispatcher.py    (Slack integration)
      ├── digest.py              (digest mode)
      ├── staleness.py           (staleness alerts)
      ├── change_detector.py     (change detection)
      ├── referenced_nodes.py    (node reference tracking)
      ├── relevance_scorer.py    (relevance scoring)
      └── preferences.py         (user preferences)

This module has TWO types of exports:

1. **Re-exported package functions** — used by main.py for direct calls
   (e.g., `detect_changes`, `get_user_preferences`)

2. **Forge-style handler functions** — `handle_*` functions that take
   (event, context) and return {statusCode, body} responses. These are
   used when the handler is called as a Forge function directly.

Sub-features covered:
  - Sub-feature 1: Change detection, preferences, tracked nodes
  - Sub-feature 2: Slack webhooks
  - Sub-feature 3: Digest mode
  - Sub-feature 4: Staleness alerts
  - Sub-feature 5: External webhooks
"""

import json
import logging
from typing import Any, Dict, Optional

# ============================================================================
# RE-EXPORTS — Package functions used directly by main.py
# ============================================================================
#
# These imports make the package functions available as
# `handlers.smart_notifications_handlers.<name>`, which is what main.py
# currently expects. This maintains backward compatibility while keeping
# the handler layer available for future use.

from smart_notifications import (
    # Sub-feature 1: Base (change detection, preferences, tracking)
    detect_changes,
    detect_change_for_node,
    get_user_preferences,
    set_user_preferences,
    apply_preset,
    get_nodes_for_issue,
    get_node_data,
    PRESETS,
    record_references,
    record_user_issue,
    # Sub-feature 2: Slack
    get_webhook_url,
    set_webhook_url,
    clear_webhook_url,
    is_slack_configured,
    send_test_message,
    # Sub-feature 3: Digest
    get_queue,
    clear_queue,
    compile_digest,
    process_all_digests,
    process_user_digest,
    VALID_DELIVERY_MODES,
    VALID_DAYS,
    # Sub-feature 4: Staleness
    generate_staleness_report,
    check_node_staleness,
    # Sub-feature 5: External webhooks
    create_webhook,
    get_webhook,
    list_webhooks,
    update_webhook,
    delete_webhook,
    regenerate_secret,
    send_test_event,
    VALID_EVENT_TYPES,
    MAX_WEBHOOKS_PER_INSTALL,
)


# ============================================================================
# LOGGING
# ============================================================================
logger = logging.getLogger(__name__)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def _get_current_user(context: Dict[str, Any]) -> Dict[str, str]:
    """
    Extracts current user info from Forge context.

    Returns a dict with accountId and displayName.
    Falls back to 'unknown' if context is unavailable.
    """
    try:
        client_context = context.get('clientContext', {}) if context else {}
        current_user = client_context.get('currentUser', {})
        return {
            "accountId": current_user.get('accountId', 'unknown'),
            "displayName": current_user.get('displayName', 'Unknown User'),
        }
    except Exception:
        return {"accountId": "unknown", "displayName": "Unknown User"}


def _success(data: Dict[str, Any]) -> Dict[str, Any]:
    """Builds a standardized success response."""
    return {
        "statusCode": 200,
        "body": json.dumps({"success": True, **data}),
    }


def _error(status_code: int, message: str) -> Dict[str, Any]:
    """Builds a standardized error response."""
    return {
        "statusCode": status_code,
        "body": json.dumps({"success": False, "error": message}),
    }


# ============================================================================
# SUB-FEATURE 1: BASE HANDLERS
# (Change detection, preferences, tracked nodes, record references)
# ============================================================================

def handle_detect_changes(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Detects changes across a batch of nodes and notifies affected users.

    Payload:
      nodes: [
        {node_id, content, title?, url?},
        ...
      ]
    """
    try:
        payload = event.get('payload', {})
        nodes = payload.get('nodes', [])

        if not nodes:
            return _error(400, "nodes array is required")

        result = detect_changes(nodes)
        return _success(result)

    except Exception as e:
        logger.error(f"detect_changes error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_simulate_change(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Simulates a content change for a specific node (for testing).

    Payload:
      nodeId: string
      newContent: string
      newTitle?: string
      newUrl?: string
    """
    try:
        payload = event.get('payload', {})
        node_id = payload.get('nodeId')

        if not node_id:
            return _error(400, "nodeId is required")

        result = detect_change_for_node(
            node_id=node_id,
            new_content=payload.get('newContent', ''),
            new_title=payload.get('newTitle'),
            new_url=payload.get('newUrl'),
        )
        return _success(result)

    except Exception as e:
        logger.error(f"simulate_change error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_get_preferences(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns the current user's smart notification preferences."""
    try:
        user = _get_current_user(context)
        prefs = get_user_preferences(user['accountId'])
        return _success({
            "preferences": prefs,
            "presets": PRESETS,
        })
    except Exception as e:
        logger.error(f"get_preferences error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_set_preferences(event: Dict, context: Dict) -> Dict[str, Any]:
    """Updates the current user's smart notification preferences."""
    try:
        payload = event.get('payload', {})
        user = _get_current_user(context)

        if 'preset' in payload:
            prefs = apply_preset(user['accountId'], payload['preset'])
        else:
            prefs = set_user_preferences(
                user_id=user['accountId'],
                threshold=payload.get('threshold'),
                enabled=payload.get('enabled'),
                slack_enabled=payload.get('slack_enabled'),
                delivery_mode=payload.get('delivery_mode'),
                digest_time=payload.get('digest_time'),
                digest_day=payload.get('digest_day'),
                timezone=payload.get('timezone'),
            )
        return _success({"preferences": prefs})

    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"set_preferences error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_get_tracked_nodes(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns all nodes tracked for a given issue (debugging endpoint)."""
    try:
        payload = event.get('payload', {})
        issue_key = payload.get('issueKey')

        if not issue_key:
            return _error(400, "issueKey is required")

        nodes = get_nodes_for_issue(issue_key)
        return _success({"nodes": nodes, "count": len(nodes)})

    except Exception as e:
        logger.error(f"get_tracked_nodes error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_get_node_data(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns full metadata for a specific node (debugging endpoint)."""
    try:
        payload = event.get('payload', {})
        node_id = payload.get('nodeId')

        if not node_id:
            return _error(400, "nodeId is required")

        data = get_node_data(node_id)
        if not data:
            return _error(404, "Node not found")

        return _success({"node": data})

    except Exception as e:
        logger.error(f"get_node_data error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_record_references(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Records that an issue depends on specific nodes, and that a user
    retrieved this context. Called by the main pipeline after retrieval.

    Payload:
      issueKey: string
      nodes: [
        {id, title, type, content, url},
        ...
      ]
    """
    try:
        payload = event.get('payload', {})
        user = _get_current_user(context)

        issue_key = payload.get('issueKey')
        nodes = payload.get('nodes', [])

        if not issue_key:
            return _error(400, "issueKey is required")

        # Record the node references
        count = record_references(issue_key, nodes, user['accountId'])

        # Also record that this user retrieved this issue
        record_user_issue(user['accountId'], issue_key)

        return _success({"recorded": count})

    except Exception as e:
        logger.error(f"record_references error: {e}", exc_info=True)
        return _error(500, str(e))


# ============================================================================
# SUB-FEATURE 2: SLACK WEBHOOKS
# ============================================================================

def handle_slack_webhook_get(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Returns whether a Slack webhook is configured.
    The URL itself is masked for security.
    """
    try:
        configured = is_slack_configured()
        url = get_webhook_url()
        masked = f"https://hooks.slack.com/...{url[-8:]}" if url and len(url) >= 16 else None
        return _success({
            "configured": configured,
            "webhook_masked": masked,
        })
    except Exception as e:
        logger.error(f"slack_webhook_get error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_slack_webhook_set(event: Dict, context: Dict) -> Dict[str, Any]:
    """Configures the Slack webhook URL."""
    try:
        payload = event.get('payload', {})
        url = payload.get('url')

        if url is None:
            return _error(400, "url is required (use empty string to clear)")

        set_webhook_url(url)
        masked = f"https://hooks.slack.com/...{url[-8:]}" if url and len(url) >= 16 else None
        return _success({
            "configured": bool(url),
            "webhook_masked": masked,
        })
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"slack_webhook_set error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_slack_test(event: Dict, context: Dict) -> Dict[str, Any]:
    """Sends a test message to the configured Slack webhook."""
    try:
        result = send_test_message()
        if result.get("sent"):
            return _success(result)
        else:
            return _error(400, result.get("error", "Test failed"))
    except Exception as e:
        logger.error(f"slack_test error: {e}", exc_info=True)
        return _error(500, str(e))


# ============================================================================
# SUB-FEATURE 3: DIGEST MODE
# ============================================================================

def handle_digest_queue(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns the current user's pending digest queue (for debugging/preview)."""
    try:
        user = _get_current_user(context)
        queue = get_queue(user['accountId'])
        return _success({"queue": queue, "count": len(queue)})
    except Exception as e:
        logger.error(f"digest_queue error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_digest_clear(event: Dict, context: Dict) -> Dict[str, Any]:
    """Clears the current user's digest queue (manual reset)."""
    try:
        user = _get_current_user(context)
        count = clear_queue(user['accountId'])
        return _success({"cleared": count})
    except Exception as e:
        logger.error(f"digest_clear error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_digest_preview(event: Dict, context: Dict) -> Dict[str, Any]:
    """Compiles a preview of what the user's next digest would look like."""
    try:
        payload = event.get('payload', {})
        user = _get_current_user(context)
        delivery_mode = payload.get('delivery_mode', 'daily')

        queue = get_queue(user['accountId'])
        digest = compile_digest(user['accountId'], queue)
        return _success({
            "digest": digest,
            "delivery_mode": delivery_mode,
        })
    except Exception as e:
        logger.error(f"digest_preview error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_digest_process(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Triggers digest processing for specified users.
    Called by external cron (e.g., GitHub Actions hourly).

    Payload:
      user_ids: [list of user IDs to process]
    """
    try:
        payload = event.get('payload', {})
        user_ids = payload.get('user_ids', [])

        if not user_ids:
            return _error(400, "user_ids array is required")

        result = process_all_digests(user_ids)
        return _success(result)

    except Exception as e:
        logger.error(f"digest_process error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_digest_process_self(event: Dict, context: Dict) -> Dict[str, Any]:
    """Processes the current user's digest immediately (for testing)."""
    try:
        user = _get_current_user(context)
        result = process_user_digest(user['accountId'])
        return _success(result)
    except Exception as e:
        logger.error(f"digest_process_self error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_digest_metadata(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns valid delivery modes, days, etc. for the UI."""
    return _success({
        "delivery_modes": sorted(VALID_DELIVERY_MODES),
        "days": sorted(VALID_DAYS),
        "default_delivery_mode": "immediate",
        "default_digest_time": "09:00",
        "default_timezone": "UTC",
    })


def handle_digest_users_with_digest(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Returns all user IDs who have digest mode enabled.
    Used by external cron to know who to process.

    Note: This implementation scans storage directly, which requires
    access to the storage adapter. In production, you'd want to maintain
    a separate index of digest-enabled users for efficiency.
    """
    try:
        from forge_api import storage

        user_ids = []
        # Scan all preference keys to find digest-enabled users
        # This is a simplified implementation — in production, maintain an index
        cursor = storage.conn.execute(
            "SELECT key, value FROM storage WHERE key LIKE 'smart_notif_prefs_%'"
        )
        for key, value in cursor.fetchall():
            user_id = key.replace('smart_notif_prefs_', '')
            try:
                prefs = json.loads(value)
                if prefs.get('delivery_mode') in ('daily', 'weekly'):
                    user_ids.append(user_id)
            except (json.JSONDecodeError, AttributeError):
                pass

        return _success({"users": user_ids})

    except Exception as e:
        logger.error(f"digest_users_with_digest error: {e}", exc_info=True)
        return _error(500, str(e))


# ============================================================================
# SUB-FEATURE 4: STALENESS ALERTS
# ============================================================================

def handle_staleness_report(event: Dict, context: Dict) -> Dict[str, Any]:
    """
    Returns the staleness report (cached, 24h TTL).

    Payload:
      forceRefresh: bool (optional)
    """
    try:
        payload = event.get('payload', {})
        force_refresh = payload.get('forceRefresh', False)
        report = generate_staleness_report(force_refresh=force_refresh)
        return _success(report)
    except Exception as e:
        logger.error(f"staleness_report error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_staleness_check_node(event: Dict, context: Dict) -> Dict[str, Any]:
    """Checks staleness of a specific node."""
    try:
        payload = event.get('payload', {})
        node_id = payload.get('nodeId')

        if not node_id:
            return _error(400, "nodeId is required")

        result = check_node_staleness(node_id)
        if not result:
            return _error(404, "Node not tracked")

        return _success({"staleness": result})

    except Exception as e:
        logger.error(f"staleness_check_node error: {e}", exc_info=True)
        return _error(500, str(e))


# ============================================================================
# SUB-FEATURE 5: EXTERNAL WEBHOOKS
# ============================================================================

def handle_webhooks_list(event: Dict, context: Dict) -> Dict[str, Any]:
    """Lists all webhooks for this install."""
    try:
        webhooks = list_webhooks()
        return _success({
            "webhooks": webhooks,
            "count": len(webhooks),
            "max_allowed": MAX_WEBHOOKS_PER_INSTALL,
            "event_types": sorted(VALID_EVENT_TYPES),
        })
    except Exception as e:
        logger.error(f"webhooks_list error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_create(event: Dict, context: Dict) -> Dict[str, Any]:
    """Creates a new webhook."""
    try:
        payload = event.get('payload', {})
        user = _get_current_user(context)

        webhook = create_webhook(
            name=payload.get('name'),
            url=payload.get('url'),
            event_types=payload.get('eventTypes', []),
            created_by=user['accountId'],
            active=payload.get('active', True),
        )

        # Return the secret ONCE at creation
        secret = webhook.pop("secret")

        return _success({
            "webhook": webhook,
            "secret": secret,  # Shown once — admin must save it
            "warning": "Save this secret now. It cannot be retrieved later, only regenerated.",
        })
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"webhooks_create error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_get(event: Dict, context: Dict) -> Dict[str, Any]:
    """Gets a single webhook (without secret)."""
    try:
        payload = event.get('payload', {})
        webhook = get_webhook(payload.get('webhookId'))
        if not webhook:
            return _error(404, "Webhook not found")
        return _success({"webhook": webhook})
    except Exception as e:
        logger.error(f"webhooks_get error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_update(event: Dict, context: Dict) -> Dict[str, Any]:
    """Updates a webhook."""
    try:
        payload = event.get('payload', {})
        webhook = update_webhook(
            webhook_id=payload.get('webhookId'),
            name=payload.get('name'),
            url=payload.get('url'),
            event_types=payload.get('eventTypes'),
            active=payload.get('active'),
        )
        return _success({"webhook": webhook})
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"webhooks_update error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_delete(event: Dict, context: Dict) -> Dict[str, Any]:
    """Deletes a webhook."""
    try:
        payload = event.get('payload', {})
        success = delete_webhook(payload.get('webhookId'))
        return _success({"deleted": success})
    except Exception as e:
        logger.error(f"webhooks_delete error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_regenerate_secret(event: Dict, context: Dict) -> Dict[str, Any]:
    """Regenerates a webhook's secret (returns new secret once)."""
    try:
        payload = event.get('payload', {})
        new_secret = regenerate_secret(payload.get('webhookId'))
        return _success({
            "secret": new_secret,
            "warning": "Save this secret now. It cannot be retrieved later.",
        })
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"webhooks_regenerate_secret error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_test(event: Dict, context: Dict) -> Dict[str, Any]:
    """Sends a test event to a webhook."""
    try:
        payload = event.get('payload', {})
        result = send_test_event(payload.get('webhookId'))
        if result.get("success"):
            return _success(result)
        else:
            return _error(400, result.get("error", "Test delivery failed"))
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"webhooks_test error: {e}", exc_info=True)
        return _error(500, str(e))


def handle_webhooks_metadata(event: Dict, context: Dict) -> Dict[str, Any]:
    """Returns available event types and limits."""
    return _success({
        "event_types": sorted(VALID_EVENT_TYPES),
        "max_webhooks": MAX_WEBHOOKS_PER_INSTALL,
    })


# ============================================================================
# PUBLIC API
# ============================================================================
#
# This __all__ list exports both the re-exported package functions AND the
# Forge-style handler functions. This makes it clear what's available.

__all__ = [
    # Re-exported package functions (used by main.py)
    "detect_changes",
    "detect_change_for_node",
    "get_user_preferences",
    "set_user_preferences",
    "apply_preset",
    "get_nodes_for_issue",
    "get_node_data",
    "PRESETS",
    "record_references",
    "record_user_issue",
    "get_webhook_url",
    "set_webhook_url",
    "clear_webhook_url",
    "is_slack_configured",
    "send_test_message",
    "get_queue",
    "clear_queue",
    "compile_digest",
    "process_all_digests",
    "process_user_digest",
    "VALID_DELIVERY_MODES",
    "VALID_DAYS",
    "generate_staleness_report",
    "check_node_staleness",
    "create_webhook",
    "get_webhook",
    "list_webhooks",
    "update_webhook",
    "delete_webhook",
    "regenerate_secret",
    "send_test_event",
    "VALID_EVENT_TYPES",
    "MAX_WEBHOOKS_PER_INSTALL",
    # Forge-style handler functions
    "handle_detect_changes",
    "handle_simulate_change",
    "handle_get_preferences",
    "handle_set_preferences",
    "handle_get_tracked_nodes",
    "handle_get_node_data",
    "handle_record_references",
    "handle_slack_webhook_get",
    "handle_slack_webhook_set",
    "handle_slack_test",
    "handle_digest_queue",
    "handle_digest_clear",
    "handle_digest_preview",
    "handle_digest_process",
    "handle_digest_process_self",
    "handle_digest_metadata",
    "handle_digest_users_with_digest",
    "handle_staleness_report",
    "handle_staleness_check_node",
    "handle_webhooks_list",
    "handle_webhooks_create",
    "handle_webhooks_get",
    "handle_webhooks_update",
    "handle_webhooks_delete",
    "handle_webhooks_regenerate_secret",
    "handle_webhooks_test",
    "handle_webhooks_metadata",
]