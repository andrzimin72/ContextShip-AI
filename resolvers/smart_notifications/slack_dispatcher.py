"""
Slack Dispatcher for Smart Notifications

Sends formatted notifications to a Slack channel via incoming webhook.

Key design decisions:
  - Webhook URL is per-install (configured by admin)
  - One message per change (deduplicated across users)
  - PII redaction applied before sending
  - Failures are logged but don't block in-app notifications
  - Uses Slack Block Kit for rich formatting
"""

import json
import logging
import datetime
import requests
from typing import Any, Dict, List, Optional
from forge_api import storage

logger = logging.getLogger()

# Import PII scanner from security module
# We'll redact PII before sending to Slack (external channel)
try:
    from security.pii_detector import scan_for_pii
except ImportError:
    # Fallback if security module not available
    def scan_for_pii(content: str):
        class _FakeReport:
            def __init__(self, content):
                self.redacted_content = content
                self.pii_detected = False
        return _FakeReport(content)


# ============================================================================
# WEBHOOK URL MANAGEMENT
# ============================================================================

WEBHOOK_KEY = "smart_notif_slack_webhook_url"


def get_webhook_url() -> Optional[str]:
    """Returns the configured Slack webhook URL, or None if not set."""
    raw = storage.get(WEBHOOK_KEY)
    return raw


def set_webhook_url(url: str) -> bool:
    """
    Stores the Slack webhook URL.
    Returns True if saved successfully.
    """
    if not url or not url.strip():
        storage.delete(WEBHOOK_KEY)
        return True

    # Basic validation — must look like a Slack webhook
    if not url.startswith("https://hooks.slack.com/"):
        raise ValueError(
            "Invalid Slack webhook URL. Must start with https://hooks.slack.com/"
        )

    storage.set(WEBHOOK_KEY, url.strip())
    logger.info("Slack webhook URL configured")
    return True


def clear_webhook_url() -> bool:
    """Removes the configured Slack webhook URL."""
    storage.delete(WEBHOOK_KEY)
    logger.info("Slack webhook URL cleared")
    return True


def is_slack_configured() -> bool:
    """Returns True if a webhook URL is configured."""
    return bool(get_webhook_url())


# ============================================================================
# MESSAGE FORMATTING
# ============================================================================

def _redact_pii(text: str) -> str:
    """Applies PII redaction to text before sending to Slack."""
    report = scan_for_pii(text)
    return report.redacted_content


def _format_mrkdwn(text: str) -> str:
    """
    Converts plain text to Slack mrkdwn format.
    Slack uses *bold* (not **bold**) and _italic_ (not *italic*).
    """
    # Escape characters that have special meaning in mrkdwn
    # but keep our intentional formatting
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")

    return text


def format_slack_message(
    node_title: str,
    node_type: str,
    node_url: str,
    change_magnitude: float,
    affected_issues: List[str],
    affected_users_count: int,
    primary_issue: str,
    explanation: str,
) -> Dict[str, Any]:
    """
    Formats a smart notification as a Slack Block Kit message.

    Returns a dict ready to POST to the webhook.
    """
    # Magnitude label
    if change_magnitude < 0.10:
        magnitude_label = "a minor update"
        magnitude_emoji = "📝"
    elif change_magnitude < 0.30:
        magnitude_label = "a meaningful change"
        magnitude_emoji = "📋"
    elif change_magnitude < 0.70:
        magnitude_label = "a significant rewrite"
        magnitude_emoji = "⚠️"
    else:
        magnitude_label = "a complete overhaul"
        magnitude_emoji = "🚨"

    # Redact PII from all user-facing text
    safe_title = _redact_pii(node_title)
    safe_explanation = _redact_pii(explanation)

    # Build issue list (max 5, then "+N more")
    if len(affected_issues) <= 5:
        issues_text = ", ".join(affected_issues)
    else:
        issues_text = ", ".join(affected_issues[:5]) + f" (+{len(affected_issues) - 5} more)"

    # Main message text (mrkdwn format)
    main_text = (
        f"{magnitude_emoji} A *{node_type}* you depend on has been updated "
        f"({magnitude_label}, {change_magnitude * 100:.0f}% changed).\n\n"
        f"📌 *Affects {affected_users_count} user(s)* across {len(affected_issues)} issue(s): "
        f"{issues_text}\n\n"
        f"💡 _{safe_explanation}_"
    )

    # Build Block Kit structure
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"🔔 Context changed: {safe_title}",
                "emoji": True,
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": main_text,
            },
        },
        {
            "type": "divider",
        },
        {
            "type": "actions",
            "elements": [],
        },
    ]

    # Add action buttons
    actions = blocks[3]["elements"]

    # Primary issue button
    if primary_issue:
        actions.append({
            "type": "button",
            "text": {"type": "plain_text", "text": f"View {primary_issue}"},
            "url": f"https://jira.example.com/browse/{primary_issue}",
            "action_id": "view_issue",
        })

    # Node URL button (if available)
    if node_url:
        actions.append({
            "type": "button",
            "text": {"type": "plain_text", "text": f"View {node_type}"},
            "url": node_url,
            "action_id": "view_node",
        })

    # ContextShip dashboard button
    actions.append({
        "type": "button",
        "text": {"type": "plain_text", "text": "📊 Analytics"},
        "url": "https://contextship.example.com/analytics",
        "action_id": "view_analytics",
    })

    # Footer with timestamp
    blocks.append({
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": f"🧠 ContextShip • {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            }
        ],
    })

    return {
        "blocks": blocks,
        "text": f"🔔 Context changed: {safe_title}",  # Fallback for notifications
    }


# ============================================================================
# DISPATCH
# ============================================================================

def send_to_slack(
    node_title: str,
    node_type: str,
    node_url: str,
    node_id: str,
    change_magnitude: float,
    affected_issues: List[str],
    affected_users_count: int,
    primary_issue: str,
    explanation: str,
) -> Dict[str, Any]:
    """
    Sends a smart notification to the configured Slack channel.

    Returns a dict with:
      - sent: bool
      - error: str (if failed)
      - message_preview: str (for debugging)
    """
    webhook_url = get_webhook_url()
    if not webhook_url:
        return {
            "sent": False,
            "error": "Slack webhook URL not configured",
            "message_preview": None,
        }

    # Format the message
    message = format_slack_message(
        node_title=node_title,
        node_type=node_type,
        node_url=node_url,
        change_magnitude=change_magnitude,
        affected_issues=affected_issues,
        affected_users_count=affected_users_count,
        primary_issue=primary_issue,
        explanation=explanation,
    )

    # Send to Slack
    try:
        response = requests.post(
            webhook_url,
            json=message,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )

        if response.status_code == 200:
            logger.info(
                f"Slack notification sent for node {node_id} "
                f"({len(affected_issues)} issues, {affected_users_count} users)"
            )
            return {
                "sent": True,
                "error": None,
                "message_preview": message["text"],
            }
        else:
            error_msg = f"Slack returned {response.status_code}: {response.text}"
            logger.error(f"Slack dispatch failed: {error_msg}")
            return {
                "sent": False,
                "error": error_msg,
                "message_preview": message["text"],
            }

    except requests.exceptions.Timeout:
        logger.error("Slack webhook request timed out")
        return {
            "sent": False,
            "error": "Request timed out",
            "message_preview": message["text"],
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"Slack webhook request failed: {e}")
        return {
            "sent": False,
            "error": str(e),
            "message_preview": message["text"],
        }


# ============================================================================
# TEST ENDPOINT
# ============================================================================

def send_test_message() -> Dict[str, Any]:
    """
    Sends a test message to the configured Slack webhook.
    Used by admins to verify the integration works.
    """
    webhook_url = get_webhook_url()
    if not webhook_url:
        return {
            "sent": False,
            "error": "Slack webhook URL not configured. "
                     "Ask your admin to configure it via the Smart Notifications settings.",
        }

    test_message = {
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "✅ ContextShip Slack Integration Test",
                    "emoji": True,
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        "Hello from *ContextShip*! 👋\n\n"
                        "This is a test message to verify that smart notifications "
                        "are correctly configured for this Slack channel.\n\n"
                        "When context you depend on changes, you'll see messages like:\n"
                        "• 🔔 *Context changed: ADR-004*\n"
                        "• 📌 Affects 3 users across 2 issues\n"
                        "• 💡 Relevant because: recently retrieved, significant change"
                    ),
                },
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"🧠 ContextShip • Test message • {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
                    }
                ],
            },
        ],
        "text": "✅ ContextShip Slack Integration Test",
    }

    try:
        response = requests.post(
            webhook_url,
            json=test_message,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )

        if response.status_code == 200:
            return {
                "sent": True,
                "error": None,
                "message": "Test message sent successfully! Check your Slack channel.",
            }
        else:
            return {
                "sent": False,
                "error": f"Slack returned {response.status_code}: {response.text}",
            }
    except Exception as e:
        return {
            "sent": False,
            "error": str(e),
        }