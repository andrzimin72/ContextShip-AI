"""
Webhook Registry and Dispatcher for Smart Notifications

Manages outbound webhooks that external systems can subscribe to.
Each webhook has:
  - A unique ID
  - A name (for admin identification)
  - A URL (where to POST events)
  - A shared secret (for HMAC signing)
  - A list of event types to subscribe to
  - An active flag

Delivery:
  - POST JSON payload to URL
  - Sign with HMAC-SHA256 using shared secret
  - Include signature in X-ContextShip-Signature header
  - Retry up to 3 times with exponential backoff on failure
  - Log every delivery attempt
"""

import json
import logging
import datetime
import hashlib
import hmac
import time
from typing import Any, Dict, List, Optional
import requests
from forge_api import storage

logger = logging.getLogger()


# ============================================================================
# CONSTANTS
# ============================================================================
MAX_WEBHOOKS_PER_INSTALL = 20
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2  # seconds
REQUEST_TIMEOUT = 10  # seconds


# ============================================================================
# WEBHOOK CRUD
# ============================================================================

def _webhooks_index_key() -> str:
    return "smart_notif_webhooks_index"


def _webhook_key(webhook_id: str) -> str:
    return f"smart_notif_webhook_{webhook_id}"


def _generate_webhook_id() -> str:
    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(f"webhook:{timestamp}".encode()).hexdigest()[:8]
    return f"wh_{timestamp}_{content_hash}"


def _generate_secret() -> str:
    """Generates a random shared secret for webhook signing."""
    import secrets
    return secrets.token_urlsafe(32)


def create_webhook(
    name: str,
    url: str,
    event_types: List[str],
    created_by: str,
    active: bool = True,
) -> Dict[str, Any]:
    """
    Creates a new webhook subscription.

    Returns the webhook object including the generated secret.
    The secret is shown ONCE at creation time — admins must save it.
    """
    from .events import VALID_EVENT_TYPES

    # Validate
    if not name or not name.strip():
        raise ValueError("Webhook name is required")
    if not url or not url.strip():
        raise ValueError("Webhook URL is required")
    if not url.startswith("https://"):
        raise ValueError("Webhook URL must use HTTPS (security requirement)")
    if not event_types:
        raise ValueError("At least one event type is required")

    invalid_types = set(event_types) - VALID_EVENT_TYPES
    if invalid_types:
        raise ValueError(f"Invalid event types: {invalid_types}")

    # Check limit
    index = _get_webhooks_index()
    if len(index) >= MAX_WEBHOOKS_PER_INSTALL:
        raise ValueError(f"Maximum of {MAX_WEBHOOKS_PER_INSTALL} webhooks allowed")

    webhook_id = _generate_webhook_id()
    secret = _generate_secret()
    now = datetime.datetime.utcnow().isoformat() + "Z"

    webhook = {
        "id": webhook_id,
        "name": name.strip(),
        "url": url.strip(),
        "secret": secret,  # Shown once at creation
        "event_types": sorted(set(event_types)),
        "active": active,
        "created_by": created_by,
        "created_at": now,
        "updated_at": now,
        "delivery_stats": {
            "total_attempts": 0,
            "total_successes": 0,
            "total_failures": 0,
            "last_attempt_at": None,
            "last_success_at": None,
            "last_failure_at": None,
        },
    }

    # Store
    storage.set(_webhook_key(webhook_id), json.dumps(webhook))
    index.append(webhook_id)
    storage.set(_webhooks_index_key(), json.dumps(index))

    logger.info(f"Created webhook {webhook_id}: {name} → {url}")

    # Return without the secret in the stored version (for safety)
    # But include it in the return value so admin can see it once
    return webhook


def get_webhook(webhook_id: str) -> Optional[Dict[str, Any]]:
    """Returns a webhook by ID (without the secret for safety)."""
    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        return None
    webhook = json.loads(raw)
    # Mask the secret — admins can regenerate but not view
    if "secret" in webhook:
        webhook["secret_masked"] = f"••••{webhook['secret'][-4:]}"
        del webhook["secret"]
    return webhook


def list_webhooks() -> List[Dict[str, Any]]:
    """Returns all webhooks (without secrets)."""
    index = _get_webhooks_index()
    webhooks = []
    for webhook_id in index:
        webhook = get_webhook(webhook_id)
        if webhook:
            webhooks.append(webhook)
    return webhooks


def update_webhook(
    webhook_id: str,
    name: Optional[str] = None,
    url: Optional[str] = None,
    event_types: Optional[List[str]] = None,
    active: Optional[bool] = None,
) -> Dict[str, Any]:
    """Updates a webhook. Does NOT change the secret."""
    from .events import VALID_EVENT_TYPES

    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        raise ValueError(f"Webhook not found: {webhook_id}")

    webhook = json.loads(raw)

    if name is not None:
        if not name.strip():
            raise ValueError("Name cannot be empty")
        webhook["name"] = name.strip()

    if url is not None:
        if not url.startswith("https://"):
            raise ValueError("Webhook URL must use HTTPS")
        webhook["url"] = url.strip()

    if event_types is not None:
        if not event_types:
            raise ValueError("At least one event type is required")
        invalid_types = set(event_types) - VALID_EVENT_TYPES
        if invalid_types:
            raise ValueError(f"Invalid event types: {invalid_types}")
        webhook["event_types"] = sorted(set(event_types))

    if active is not None:
        webhook["active"] = bool(active)

    webhook["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    storage.set(_webhook_key(webhook_id), json.dumps(webhook))

    return get_webhook(webhook_id)


def delete_webhook(webhook_id: str) -> bool:
    """Deletes a webhook."""
    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        return False

    storage.delete(_webhook_key(webhook_id))

    index = _get_webhooks_index()
    if webhook_id in index:
        index.remove(webhook_id)
        storage.set(_webhooks_index_key(), json.dumps(index))

    logger.info(f"Deleted webhook {webhook_id}")
    return True


def regenerate_secret(webhook_id: str) -> str:
    """
    Regenerates the webhook's shared secret.
    Returns the new secret (shown once).
    """
    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        raise ValueError(f"Webhook not found: {webhook_id}")

    webhook = json.loads(raw)
    new_secret = _generate_secret()
    webhook["secret"] = new_secret
    webhook["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    storage.set(_webhook_key(webhook_id), json.dumps(webhook))

    logger.info(f"Regenerated secret for webhook {webhook_id}")
    return new_secret


def _get_webhooks_index() -> List[str]:
    raw = storage.get(_webhooks_index_key())
    if not raw:
        return []
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []


# ============================================================================
# EVENT SUBSCRIPTION LOOKUP
# ============================================================================

def get_webhooks_for_event(event_type: str) -> List[Dict[str, Any]]:
    """Returns all active webhooks subscribed to a given event type."""
    index = _get_webhooks_index()
    webhooks = []

    for webhook_id in index:
        raw = storage.get(_webhook_key(webhook_id))
        if not raw:
            continue
        webhook = json.loads(raw)
        if not webhook.get("active"):
            continue
        if event_type in webhook.get("event_types", []):
            webhooks.append(webhook)

    return webhooks


# ============================================================================
# PAYLOAD SIGNING
# ============================================================================

def sign_payload(payload: str, secret: str) -> str:
    """
    Signs a payload with HMAC-SHA256 using the shared secret.
    Returns the signature as a hex string.
    """
    signature = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={signature}"


def verify_signature(payload: str, secret: str, signature: str) -> bool:
    """Verifies a payload signature (for receivers to validate)."""
    expected = sign_payload(payload, secret)
    return hmac.compare_digest(expected, signature)


# ============================================================================
# DELIVERY
# ============================================================================

def deliver_event(webhook: Dict[str, Any], event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Delivers an event to a webhook with retry logic.

    Returns:
    {
        "success": bool,
        "status_code": int or None,
        "error": str or None,
        "attempts": int,
    }
    """
    webhook_id = webhook["id"]
    url = webhook["url"]
    secret = webhook["secret"]

    # Build the payload
    payload = {
        "event_id": event["event_id"],
        "event_type": event["event_type"],
        "timestamp": event["timestamp"],
        "data": event["payload"],
        "metadata": event.get("metadata", {}),
    }
    payload_str = json.dumps(payload)

    # Sign it
    signature = sign_payload(payload_str, secret)

    headers = {
        "Content-Type": "application/json",
        "X-ContextShip-Event": event["event_type"],
        "X-ContextShip-Event-Id": event["event_id"],
        "X-ContextShip-Signature": signature,
        "User-Agent": "ContextShip-Webhook/1.0",
    }

    # Attempt delivery with retries
    last_error = None
    status_code = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.post(
                url,
                data=payload_str,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )
            status_code = response.status_code

            # Success: 2xx
            if 200 <= response.status_code < 300:
                _record_delivery(webhook_id, success=True, status_code=status_code)
                return {
                    "success": True,
                    "status_code": status_code,
                    "error": None,
                    "attempts": attempt,
                }

            # Client error (4xx): don't retry
            if 400 <= response.status_code < 500:
                last_error = f"Client error {status_code}: {response.text[:200]}"
                break

            # Server error (5xx): retry
            last_error = f"Server error {status_code}: {response.text[:200]}"

        except requests.exceptions.Timeout:
            last_error = "Request timed out"
        except requests.exceptions.RequestException as e:
            last_error = str(e)

        # Backoff before retry
        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF_BASE ** attempt)

    # All retries exhausted
    _record_delivery(webhook_id, success=False, status_code=status_code, error=last_error)

    return {
        "success": False,
        "status_code": status_code,
        "error": last_error,
        "attempts": MAX_RETRIES,
    }


def _record_delivery(
    webhook_id: str,
    success: bool,
    status_code: Optional[int] = None,
    error: Optional[str] = None,
):
    """Updates the webhook's delivery stats."""
    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        return

    webhook = json.loads(raw)
    stats = webhook.get("delivery_stats", {})

    stats["total_attempts"] = stats.get("total_attempts", 0) + 1
    stats["last_attempt_at"] = datetime.datetime.utcnow().isoformat() + "Z"

    if success:
        stats["total_successes"] = stats.get("total_successes", 0) + 1
        stats["last_success_at"] = stats["last_attempt_at"]
    else:
        stats["total_failures"] = stats.get("total_failures", 0) + 1
        stats["last_failure_at"] = stats["last_attempt_at"]
        stats["last_error"] = error

    webhook["delivery_stats"] = stats
    storage.set(_webhook_key(webhook_id), json.dumps(webhook))


# ============================================================================
# TESTING
# ============================================================================

def send_test_event(webhook_id: str) -> Dict[str, Any]:
    """
    Sends a test event to a webhook.
    Useful for admins to verify the integration works.
    """
    raw = storage.get(_webhook_key(webhook_id))
    if not raw:
        raise ValueError(f"Webhook not found: {webhook_id}")

    webhook = json.loads(raw)

    test_event = {
        "event_id": f"test_{int(time.time() * 1000)}",
        "event_type": "test",
        "payload": {
            "message": "Hello from ContextShip! This is a test webhook delivery.",
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        },
        "metadata": {"test": True},
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
    }

    result = deliver_event(webhook, test_event)
    return {
        "webhook_id": webhook_id,
        "webhook_name": webhook["name"],
        "url": webhook["url"],
        **result,
    }


# ============================================================================
# PUBLIC API
# ============================================================================

__all__ = [
    "create_webhook",
    "get_webhook",
    "list_webhooks",
    "update_webhook",
    "delete_webhook",
    "regenerate_secret",
    "get_webhooks_for_event",
    "sign_payload",
    "verify_signature",
    "deliver_event",
    "send_test_event",
    "MAX_WEBHOOKS_PER_INSTALL",
]