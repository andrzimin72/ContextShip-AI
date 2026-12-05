"""
Change Detector

Detects when referenced content has changed and triggers smart notifications.

Two entry points:
  - detect_changes(): Scans all tracked nodes for changes (for cron/background job)
  - detect_change_for_node(): Checks a specific node (for manual trigger / testing)

For now, changes are detected by comparing content hashes. In a future phase,
this will be driven by webhooks from Atlassian APIs.
"""

import json
import logging
import datetime
import hashlib
from typing import Any, Dict, List, Optional
from forge_api import storage

from . import referenced_nodes, relevance_scorer, preferences
# Import the Phase 1 notification creator
from collaboration.notifications import create_notification

logger = logging.getLogger()


# ==========================================
# HELPERS
# ==========================================

def _content_hash(content: str) -> str:
    if not content:
        return ""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def _now_iso() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


def _compute_magnitude(old_content: str, new_content: str) -> float:
    """
    Computes change magnitude as a fraction (0-1).
    
    Uses a simple character-level diff ratio. For production, you'd want
    something more semantic (e.g., sentence-level diff, or an LLM-based
    "how meaningful is this change" scorer).
    """
    if not old_content and not new_content:
        return 0.0
    if not old_content:
        return 1.0  # New content
    if not new_content:
        return 1.0  # Content deleted
    
    # Simple ratio based on length difference + character overlap
    old_len = len(old_content)
    new_len = len(new_content)
    max_len = max(old_len, new_len)
    
    if max_len == 0:
        return 0.0
    
    # Count common prefix and suffix (cheap proxy for "how much changed")
    common_prefix = 0
    for a, b in zip(old_content, new_content):
        if a == b:
            common_prefix += 1
        else:
            break
    
    common_suffix = 0
    for a, b in zip(reversed(old_content), reversed(new_content)):
        if a == b:
            common_suffix += 1
        else:
            break
    
    # Avoid double-counting overlap
    overlap = min(common_prefix + common_suffix, min(old_len, new_len))
    changed_chars = max_len - overlap
    magnitude = changed_chars / max_len
    
    return min(1.0, magnitude)


def _generate_id(prefix: str, *parts) -> str:
    import time
    timestamp = int(time.time() * 1000)
    content = ":".join(str(p) for p in parts) + f":{timestamp}"
    content_hash = hashlib.sha256(content.encode()).hexdigest()[:8]
    return f"{prefix}_{timestamp}_{content_hash}"


# ==========================================
# CHANGE DETECTION FOR A SINGLE NODE
# ==========================================

def detect_change_for_node(
    node_id: str,
    new_content: str,
    new_title: Optional[str] = None,
    new_url: Optional[str] = None
) -> Dict[str, Any]:
    """
    Detects whether a specific node has changed, and if so, notifies
    all relevant users.
    
    Returns a summary dict with:
      - changed: bool
      - magnitude: float
      - notifications_sent: int
      - affected_users: list of user IDs
    """
    node_data = referenced_nodes.get_node_data(node_id)
    if not node_data:
        return {
            "changed": False,
            "reason": "Node not tracked (no one has retrieved it yet)",
            "notifications_sent": 0,
            "affected_users": [],
        }
    
    old_hash = node_data.get("last_content_hash", "")
    new_hash = _content_hash(new_content)
    
    if not old_hash:
        # First time seeing content — just record it, don't notify
        node_data["last_content_hash"] = new_hash
        node_data["last_seen_at"] = _now_iso()
        if new_title:
            node_data["title"] = new_title
        if new_url:
            node_data["url"] = new_url
        storage.set(f"smart_notif_node_{node_id}", json.dumps(node_data))
        return {
            "changed": False,
            "reason": "First-seen content — recorded but not notified",
            "notifications_sent": 0,
            "affected_users": [],
        }
    
    if old_hash == new_hash:
        return {
            "changed": False,
            "reason": "Content hash unchanged",
            "notifications_sent": 0,
            "affected_users": [],
        }
    
    # Content changed — compute magnitude
    # We don't have the old content stored (only its hash), so we estimate
    # magnitude from the hash change. For accurate magnitude, we'd need to
    # store the old content. For now, use a default "moderate" magnitude.
    # 
    # TODO: Store old content (or a compressed version) for accurate magnitude.
    change_magnitude = 0.5  # Default: assume moderate change
    
    # Update node data
    node_data["last_content_hash"] = new_hash
    node_data["last_seen_at"] = _now_iso()
    node_data["last_changed_at"] = _now_iso()
    if new_title:
        node_data["title"] = new_title
    if new_url:
        node_data["url"] = new_url
    storage.set(f"smart_notif_node_{node_id}", json.dumps(node_data))
    
    # Notify affected users
    result = _notify_affected_users(
        node_id=node_id,
        node_data=node_data,
        change_magnitude=change_magnitude,
    )
    
    return {
        "changed": True,
        "magnitude": change_magnitude,
        "notifications_sent": result["notifications_sent"],
        "affected_users": result["affected_users"],
        "skipped_users": result["skipped_users"],
    }


# ==========================================
# NOTIFY AFFECTED USERS
# ==========================================

def _notify_affected_users(
    node_id: str,
    node_data: Dict[str, Any],
    change_magnitude: float
) -> Dict[str, Any]:
    """
    For each user who retrieved this node, compute their relevance score
    and send notifications via configured channels.

    Channels:
      - In-app: ALWAYS immediate (user can check bell anytime)
      - Slack: immediate OR queued for digest, based on user preference
    """
    from . import slack_dispatcher
    from . import digest as digest_module  # 🆕

    affected_users = []
    skipped_users = []
    notifications_sent = 0
    slack_immediate_users = []
    digest_queued_users = []  # 🆕

    users_who_retrieved = node_data.get("users_who_retrieved", [])
    node_title = node_data.get("title", node_id)
    node_type = node_data.get("type", "unknown")
    node_url = node_data.get("url", "")

    for user_id in users_who_retrieved:
        user_issues = referenced_nodes.get_issues_for_user(user_id)
        if not user_issues:
            skipped_users.append({"user_id": user_id, "reason": "No tracked issues"})
            continue

        relevance = relevance_scorer.compute_user_relevance(
            user_account_id=user_id,
            node_data=node_data,
            change_magnitude=change_magnitude,
            user_issue_keys=user_issues,
        )

        if not relevance.get("should_notify"):
            skipped_users.append({"user_id": user_id, "reason": "No affected issues"})
            continue

        prefs = preferences.get_user_preferences(user_id)
        threshold = prefs.get("threshold", 0.5)

        if relevance["score"] < threshold:
            skipped_users.append({
                "user_id": user_id,
                "reason": f"Score {relevance['score']:.2f} below threshold",
            })
            continue

        affected_for_user = relevance["affected_issues"]
        primary_issue = affected_for_user[0] if affected_for_user else "unknown"

        magnitude_label = (
            "minor update" if change_magnitude < 0.10
            else "meaningful change" if change_magnitude < 0.30
            else "significant rewrite" if change_magnitude < 0.70
            else "complete overhaul"
        )

        title = f"🔔 Context changed: {node_title}"
        message = (
            f"A {node_type} you depend on has been updated ({magnitude_label}, "
            f"{change_magnitude*100:.0f}% changed). "
            f"Affects {len(affected_for_user)} of your issue(s): "
            f"{', '.join(affected_for_user[:3])}"
            + (f" (+{len(affected_for_user)-3} more)" if len(affected_for_user) > 3 else "")
            + f". {relevance['explanation']}."
        )

        # 🆕 ALWAYS create in-app notification immediately
        try:
            create_notification(
                user_id=user_id,
                notification_type="context_changed",
                title=title,
                message=message,
                link=node_url or f"/browse/{primary_issue}",
                related_entity={
                    "type": "smart_notification",
                    "node_id": node_id,
                    "node_title": node_title,
                    "affected_issues": affected_for_user,
                    "relevance_score": relevance["score"],
                    "change_magnitude": change_magnitude,
                },
                actor_account_id="system",
                actor_display_name="ContextShip",
            )
            notifications_sent += 1
            affected_users.append({
                "user_id": user_id,
                "score": relevance["score"],
                "affected_issues": affected_for_user,
            })
        except Exception as e:
            logger.error(f"Failed to create in-app notification for {user_id}: {e}")
            skipped_users.append({"user_id": user_id, "reason": f"In-app failed: {e}"})
            continue

        # 🆕 Handle Slack based on delivery_mode
        delivery_mode = prefs.get("delivery_mode", "immediate")

        if not prefs.get("slack_enabled"):
            continue  # User hasn't opted in to Slack

        if delivery_mode == "off":
            continue  # User has disabled smart notifications

        if delivery_mode == "immediate":
            slack_immediate_users.append({
                "user_id": user_id,
                "affected_issues": affected_for_user,
                "relevance": relevance,
            })
        elif delivery_mode in ("daily", "weekly"):
            # 🆕 Queue for digest instead of sending immediately
            digest_entry = {
                "node_id": node_id,
                "node_title": node_title,
                "node_type": node_type,
                "node_url": node_url,
                "change_magnitude": change_magnitude,
                "affected_issues": affected_for_user,
                "relevance_score": relevance["score"],
                "explanation": relevance["explanation"],
            }
            digest_module.enqueue_notification(user_id, digest_entry)
            digest_queued_users.append(user_id)

    # Send immediate Slack (deduplicated, same as before)
    slack_result = {"sent": False, "error": None}
    if slack_immediate_users and slack_dispatcher.is_slack_configured():
        all_affected_issues = set()
        for su in slack_immediate_users:
            all_affected_issues.update(su["affected_issues"])

        primary_issue = sorted(all_affected_issues)[0] if all_affected_issues else "unknown"
        explanations = list(set(su["relevance"]["explanation"] for su in slack_immediate_users))
        combined_explanation = "; ".join(explanations[:2])

        try:
            slack_result = slack_dispatcher.send_to_slack(
                node_title=node_title,
                node_type=node_type,
                node_url=node_url,
                node_id=node_id,
                change_magnitude=change_magnitude,
                affected_issues=sorted(all_affected_issues),
                affected_users_count=len(slack_immediate_users),
                primary_issue=primary_issue,
                explanation=combined_explanation,
            )
        except Exception as e:
            logger.error(f"Slack dispatch failed: {e}")
            slack_result = {"sent": False, "error": str(e)}

    # 🆕 Emit webhook event for external systems (Sub-feature 5)
    try:
        from . import events
        events.emit_context_changed(
            node_id=node_id,
            node_title=node_title,
            node_type=node_type,
            node_url=node_url,
            change_magnitude=change_magnitude,
            affected_issues=node_data.get("issue_keys", []),
            affected_users=[u["user_id"] for u in affected_users],
        )
    except Exception as e:
        # Don't fail the main flow if event emission breaks
        logger.warning(f"Failed to emit context_changed event: {e}")

    return {
        "notifications_sent": notifications_sent,
        "affected_users": affected_users,
        "skipped_users": skipped_users,
        "slack": {
            "sent": slack_result.get("sent", False),
            "error": slack_result.get("error"),
            "immediate_users": len(slack_immediate_users),
            "digest_queued_users": len(digest_queued_users),  # 🆕
        },
    }


# ==========================================
# BULK CHANGE DETECTION
# ==========================================

def detect_changes(nodes_with_new_content: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Checks multiple nodes for changes and notifies affected users.
    
    Input format:
    [
        {"node_id": "...", "content": "...", "title": "...", "url": "..."},
        ...
    ]
    
    Returns a summary of all changes detected.
    """
    results = []
    total_changed = 0
    total_notifications = 0
    
    for node in nodes_with_new_content:
        node_id = node.get("node_id")
        if not node_id:
            continue
        
        result = detect_change_for_node(
            node_id=node_id,
            new_content=node.get("content", ""),
            new_title=node.get("title"),
            new_url=node.get("url"),
        )
        result["node_id"] = node_id
        results.append(result)
        
        if result.get("changed"):
            total_changed += 1
            total_notifications += result.get("notifications_sent", 0)
    
    return {
        "nodes_checked": len(nodes_with_new_content),
        "nodes_changed": total_changed,
        "notifications_sent": total_notifications,
        "details": results,
        "checked_at": _now_iso(),
    }
