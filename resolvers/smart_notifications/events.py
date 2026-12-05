"""
Event Emitter for Smart Notifications

A lightweight event bus that other modules call when something interesting
happens. The webhook dispatcher subscribes to these events and delivers
them to registered external systems.

Event types:
  - context_changed: Content a user depends on was updated
  - digest_sent: A user's digest was delivered
  - staleness_detected: Stale content was identified
  - template_applied: A template was applied to a discussion
  - discussion_created: A new discussion thread was started
  - feedback_submitted: User submitted feedback on AI output
"""

import json
import logging
import datetime
import hashlib
import time
from typing import Any, Callable, Dict, List, Optional
from forge_api import storage

logger = logging.getLogger()


# ============================================================================
# EVENT TYPES
# ============================================================================
VALID_EVENT_TYPES = {
    "context_changed",
    "digest_sent",
    "staleness_detected",
    "template_applied",
    "discussion_created",
    "feedback_submitted",
}


# ============================================================================
# EVENT STRUCTURE
# ============================================================================

def create_event(
    event_type: str,
    payload: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Creates a standardized event object.

    Returns:
    {
        "event_id": "evt_<timestamp>_<hash>",
        "event_type": "context_changed",
        "payload": {...},
        "metadata": {...},
        "timestamp": "2026-12-01T10:00:00Z",
    }
    """
    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(f"Invalid event type: {event_type}")

    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(
        f"{event_type}:{json.dumps(payload, sort_keys=True)}:{timestamp}".encode()
    ).hexdigest()[:8]

    return {
        "event_id": f"evt_{timestamp}_{content_hash}",
        "event_type": event_type,
        "payload": payload,
        "metadata": metadata or {},
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
    }


# ============================================================================
# EVENT EMITTER
# ============================================================================

def emit_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Emits an event — delivers it to all registered webhooks that
    subscribe to this event type.

    Returns a summary of delivery results.
    """
    from . import webhooks

    event_type = event.get("event_type")
    if not event_type:
        logger.warning("emit_event called with event missing event_type")
        return {"delivered": 0, "failed": 0, "skipped": 0}

    # Find webhooks subscribed to this event type
    subscribed_webhooks = webhooks.get_webhooks_for_event(event_type)

    if not subscribed_webhooks:
        logger.debug(f"No webhooks subscribed to {event_type}")
        return {"delivered": 0, "failed": 0, "skipped": 0}

    delivered = 0
    failed = 0
    results = []

    for webhook in subscribed_webhooks:
        try:
            result = webhooks.deliver_event(webhook, event)
            if result.get("success"):
                delivered += 1
            else:
                failed += 1
            results.append({
                "webhook_id": webhook["id"],
                "webhook_name": webhook.get("name"),
                "success": result.get("success", False),
                "status_code": result.get("status_code"),
                "error": result.get("error"),
            })
        except Exception as e:
            logger.error(f"Failed to deliver event to webhook {webhook['id']}: {e}")
            failed += 1
            results.append({
                "webhook_id": webhook["id"],
                "success": False,
                "error": str(e),
            })

    logger.info(
        f"Event {event['event_id']} ({event_type}) delivered to "
        f"{delivered}/{len(subscribed_webhooks)} webhooks"
    )

    return {
        "event_id": event["event_id"],
        "event_type": event_type,
        "subscribed_count": len(subscribed_webhooks),
        "delivered": delivered,
        "failed": failed,
        "results": results,
    }


# ============================================================================
# CONVENIENCE FUNCTIONS
# ============================================================================

def emit_context_changed(
    node_id: str,
    node_title: str,
    node_type: str,
    node_url: str,
    change_magnitude: float,
    affected_issues: List[str],
    affected_users: List[str],
) -> Dict[str, Any]:
    """Emits a context_changed event."""
    event = create_event(
        event_type="context_changed",
        payload={
            "node_id": node_id,
            "node_title": node_title,
            "node_type": node_type,
            "node_url": node_url,
            "change_magnitude": change_magnitude,
            "affected_issues": affected_issues,
            "affected_users_count": len(affected_users),
        },
    )
    return emit_event(event)


def emit_digest_sent(
    user_id: str,
    delivery_mode: str,
    unique_nodes: int,
    total_changes: int,
    total_affected_issues: int,
) -> Dict[str, Any]:
    """Emits a digest_sent event."""
    event = create_event(
        event_type="digest_sent",
        payload={
            "user_id": user_id,
            "delivery_mode": delivery_mode,
            "unique_nodes": unique_nodes,
            "total_changes": total_changes,
            "total_affected_issues": total_affected_issues,
        },
    )
    return emit_event(event)


def emit_staleness_detected(
    node_id: str,
    node_title: str,
    severity: str,
    days_since_update: float,
    reference_count: int,
) -> Dict[str, Any]:
    """Emits a staleness_detected event."""
    event = create_event(
        event_type="staleness_detected",
        payload={
            "node_id": node_id,
            "node_title": node_title,
            "severity": severity,
            "days_since_update": days_since_update,
            "reference_count": reference_count,
        },
    )
    return emit_event(event)


def emit_template_applied(
    template_id: str,
    template_name: str,
    issue_key: str,
    user_id: str,
) -> Dict[str, Any]:
    """Emits a template_applied event."""
    event = create_event(
        event_type="template_applied",
        payload={
            "template_id": template_id,
            "template_name": template_name,
            "issue_key": issue_key,
            "user_id": user_id,
        },
    )
    return emit_event(event)


def emit_discussion_created(
    discussion_id: str,
    issue_key: str,
    user_id: str,
    content_snippet: str,
) -> Dict[str, Any]:
    """Emits a discussion_created event."""
    event = create_event(
        event_type="discussion_created",
        payload={
            "discussion_id": discussion_id,
            "issue_key": issue_key,
            "user_id": user_id,
            "content_snippet": content_snippet[:200],
        },
    )
    return emit_event(event)


def emit_feedback_submitted(
    issue_key: str,
    user_id: str,
    rating: str,
    had_correction: bool,
) -> Dict[str, Any]:
    """Emits a feedback_submitted event."""
    event = create_event(
        event_type="feedback_submitted",
        payload={
            "issue_key": issue_key,
            "user_id": user_id,
            "rating": rating,
            "had_correction": had_correction,
        },
    )
    return emit_event(event)


# ============================================================================
# PUBLIC API
# ============================================================================

__all__ = [
    "VALID_EVENT_TYPES",
    "create_event",
    "emit_event",
    "emit_context_changed",
    "emit_digest_sent",
    "emit_staleness_detected",
    "emit_template_applied",
    "emit_discussion_created",
    "emit_feedback_submitted",
]