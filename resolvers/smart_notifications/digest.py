"""
Smart Notifications — Digest Mode (Sub-feature 3)
==================================================

Batches notifications into daily/weekly summaries instead of immediate delivery.

Key design decisions:
  - In-app notifications are ALWAYS immediate (user can check bell anytime)
  - External channels (Slack) respect the digest schedule
  - Users configure: delivery_mode, digest_time, digest_day, timezone
  - Notifications older than 14 days are auto-pruned (stale)
  - Processing is idempotent — safe to call hourly via external cron
  - Intelligent grouping: multiple changes to same node appear as one entry

Architecture:
  1. Change detected → enqueue_notification() adds to user's queue
  2. External cron calls process_all_digests() hourly
  3. For each user: should_send_digest_now() checks schedule
  4. compile_digest() groups entries by node_id
  5. format_digest_for_slack() creates Slack message
  6. Slack dispatcher sends (or in-app notification created)
  7. Queue cleared, last_sent timestamp updated
"""

import json
import logging
import datetime
import hashlib
from typing import Any, Dict, List, Optional
from collections import defaultdict

try:
    from zoneinfo import ZoneInfo
except ImportError:
    # Python < 3.9 fallback
    try:
        from backports.zoneinfo import ZoneInfo
    except ImportError:
        # If no zoneinfo available, use UTC only
        ZoneInfo = None
        logging.warning("zoneinfo not available — timezone support limited to UTC")

from forge_api import storage

from . import slack_dispatcher

logger = logging.getLogger()


# ============================================================================
# CONSTANTS
# ============================================================================
VALID_DELIVERY_MODES = {"immediate", "daily", "weekly", "off"}
VALID_DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
DEFAULT_DIGEST_TIME = "09:00"
DEFAULT_TIMEZONE = "UTC"
DEFAULT_DELIVERY_MODE = "immediate"
STALE_THRESHOLD_DAYS = 14  # Drop notifications older than this


# ============================================================================
# QUEUE MANAGEMENT
# ============================================================================

def _queue_key(user_id: str) -> str:
    """Returns the storage key for a user's digest queue."""
    return f"smart_notif_digest_queue_{user_id}"


def _last_sent_key(user_id: str) -> str:
    """Returns the storage key for when a user's last digest was sent."""
    return f"smart_notif_digest_last_sent_{user_id}"


def enqueue_notification(user_id: str, entry: Dict[str, Any]) -> bool:
    """
    Adds a notification entry to the user's digest queue.

    Entry format:
    {
        "node_id": "...",
        "node_title": "...",
        "node_type": "confluence",
        "node_url": "...",
        "change_magnitude": 0.5,
        "affected_issues": ["ENG-101", "ENG-102"],
        "relevance_score": 0.72,
        "explanation": "...",
        "enqueued_at": "2026-12-01T10:00:00Z"
    }

    Deduplication: If the same node+issues combo is already queued,
    updates the magnitude if the new one is larger (instead of duplicating).

    Returns True if successfully enqueued.
    """
    if not user_id or not entry:
        return False

    key = _queue_key(user_id)
    raw = storage.get(key)
    queue = json.loads(raw) if raw else []

    # Add timestamp if not present
    if "enqueued_at" not in entry:
        entry["enqueued_at"] = datetime.datetime.utcnow().isoformat() + "Z"

    # Deduplicate: check if this exact node+issue combo is already queued
    entry_sig = f"{entry.get('node_id')}:{','.join(sorted(entry.get('affected_issues', [])))}"
    for existing in queue:
        existing_sig = f"{existing.get('node_id')}:{','.join(sorted(existing.get('affected_issues', [])))}"
        if existing_sig == entry_sig:
            # Already queued — update magnitude if new one is larger
            if entry.get("change_magnitude", 0) > existing.get("change_magnitude", 0):
                existing["change_magnitude"] = entry["change_magnitude"]
                existing["enqueued_at"] = entry["enqueued_at"]
            storage.set(key, json.dumps(queue))
            logger.debug(f"Updated existing digest entry for user {user_id}, node {entry.get('node_id')}")
            return True

    # Not a duplicate — add new entry
    queue.append(entry)
    storage.set(key, json.dumps(queue))
    logger.info(f"Enqueued digest entry for user {user_id}: node {entry.get('node_id')}")
    return True


def get_queue(user_id: str) -> List[Dict[str, Any]]:
    """Returns the user's pending digest queue."""
    raw = storage.get(_queue_key(user_id))
    if not raw:
        return []
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.error(f"Failed to parse digest queue for user {user_id}")
        return []


def clear_queue(user_id: str) -> int:
    """Clears the user's digest queue. Returns count of entries cleared."""
    queue = get_queue(user_id)
    count = len(queue)
    storage.delete(_queue_key(user_id))
    logger.info(f"Cleared {count} digest entries for user {user_id}")
    return count


def prune_stale_entries(user_id: str) -> int:
    """
    Removes entries older than STALE_THRESHOLD_DAYS.
    Returns count of entries pruned.
    """
    queue = get_queue(user_id)
    if not queue:
        return 0

    cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=STALE_THRESHOLD_DAYS)
    fresh = []
    pruned = 0

    for entry in queue:
        enqueued_at = entry.get("enqueued_at", "")
        try:
            ts = datetime.datetime.fromisoformat(enqueued_at.replace("Z", "+00:00"))
            ts_naive = ts.replace(tzinfo=None)
            if ts_naive < cutoff:
                pruned += 1
                continue
        except (ValueError, TypeError):
            # Can't parse timestamp — keep it (defensive)
            pass
        fresh.append(entry)

    if pruned > 0:
        storage.set(_queue_key(user_id), json.dumps(fresh))
        logger.info(f"Pruned {pruned} stale digest entries for user {user_id}")

    return pruned


# ============================================================================
# LAST-SENT TRACKING (for idempotency)
# ============================================================================

def get_last_sent(user_id: str) -> Optional[str]:
    """Returns the ISO timestamp of the user's last digest delivery."""
    return storage.get(_last_sent_key(user_id))


def set_last_sent(user_id: str, timestamp: str):
    """Records when the user's last digest was delivered."""
    storage.set(_last_sent_key(user_id), timestamp)


def should_send_digest_now(user_id: str, prefs: Dict[str, Any]) -> bool:
    """
    Determines whether it's time to send this user's digest.

    Logic:
      - daily mode: send if we haven't sent today (in user's timezone)
      - weekly mode: send if today is the user's digest_day AND we haven't sent this week
      - Otherwise: don't send

    Returns True if it's time to send, False otherwise.
    """
    delivery_mode = prefs.get("delivery_mode", DEFAULT_DELIVERY_MODE)
    if delivery_mode not in ("daily", "weekly"):
        return False

    tz_name = prefs.get("timezone", DEFAULT_TIMEZONE)
    if ZoneInfo:
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            logger.warning(f"Invalid timezone {tz_name}, falling back to UTC")
            tz = ZoneInfo("UTC")
    else:
        # No zoneinfo available — assume UTC
        tz = None

    now_utc = datetime.datetime.utcnow()
    if tz:
        now_local = now_utc.replace(tzinfo=datetime.timezone.utc).astimezone(tz)
    else:
        now_local = now_utc

    last_sent = get_last_sent(user_id)
    if last_sent:
        try:
            last_dt = datetime.datetime.fromisoformat(last_sent.replace("Z", "+00:00"))
            if tz:
                last_local = last_dt.astimezone(tz)
            else:
                last_local = last_dt.replace(tzinfo=None)
        except (ValueError, TypeError):
            last_local = None
    else:
        last_local = None

    digest_time_str = prefs.get("digest_time", DEFAULT_DIGEST_TIME)
    try:
        hour, minute = map(int, digest_time_str.split(":"))
    except (ValueError, TypeError):
        hour, minute = 9, 0

    # Check if current time is past the digest time today
    if now_local.hour < hour or (now_local.hour == hour and now_local.minute < minute):
        return False

    if delivery_mode == "daily":
        # Send if we haven't sent today (in user's timezone)
        if last_local and last_local.date() == now_local.date():
            return False
        return True

    elif delivery_mode == "weekly":
        digest_day = prefs.get("digest_day", "monday").lower()
        if digest_day not in VALID_DAYS:
            digest_day = "monday"

        # Day-of-week mapping (Monday=0, Sunday=6)
        day_map = {
            "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6,
        }
        target_weekday = day_map[digest_day]

        if now_local.weekday() != target_weekday:
            return False

        # Send if we haven't sent this ISO week
        if last_local:
            last_iso = last_local.isocalendar()
            now_iso = now_local.isocalendar()
            if last_iso[0] == now_iso[0] and last_iso[1] == now_iso[1]:
                return False
        return True

    return False


# ============================================================================
# DIGEST COMPILATION
# ============================================================================

def compile_digest(user_id: str, queue: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Compiles a queue of pending notifications into a single digest.

    Groups entries by node_id so multiple changes to the same content
    appear as one entry with aggregate stats.

    Returns:
    {
        "user_id": "...",
        "period_start": "...",
        "period_end": "...",
        "total_changes": N,
        "unique_nodes": N,
        "total_affected_issues": N,
        "groups": [
            {
                "node_id": "...",
                "node_title": "...",
                "node_type": "...",
                "node_url": "...",
                "change_count": 3,
                "max_magnitude": 0.7,
                "affected_issues": ["ENG-101", "ENG-102"],
                "first_seen": "...",
                "last_seen": "..."
            },
            ...
        ]
    }
    """
    if not queue:
        return {
            "user_id": user_id,
            "total_changes": 0,
            "unique_nodes": 0,
            "total_affected_issues": 0,
            "groups": [],
        }

    # Group by node_id
    groups: Dict[str, Dict[str, Any]] = {}
    for entry in queue:
        node_id = entry.get("node_id")
        if not node_id:
            continue

        if node_id not in groups:
            groups[node_id] = {
                "node_id": node_id,
                "node_title": entry.get("node_title", node_id),
                "node_type": entry.get("node_type", "unknown"),
                "node_url": entry.get("node_url", ""),
                "change_count": 0,
                "max_magnitude": 0.0,
                "affected_issues": set(),
                "first_seen": entry.get("enqueued_at"),
                "last_seen": entry.get("enqueued_at"),
            }

        g = groups[node_id]
        g["change_count"] += 1
        g["max_magnitude"] = max(g["max_magnitude"], entry.get("change_magnitude", 0))
        g["affected_issues"].update(entry.get("affected_issues", []))

        # Update time range
        ts = entry.get("enqueued_at", "")
        if ts < g["first_seen"]:
            g["first_seen"] = ts
        if ts > g["last_seen"]:
            g["last_seen"] = ts

    # Convert sets to sorted lists
    for g in groups.values():
        g["affected_issues"] = sorted(g["affected_issues"])

    # Sort groups by max_magnitude descending (most impactful first)
    sorted_groups = sorted(
        groups.values(),
        key=lambda g: g["max_magnitude"],
        reverse=True,
    )

    total_affected = len(set(
        issue for g in sorted_groups for issue in g["affected_issues"]
    ))

    # Compute period (earliest to latest entry)
    all_times = [e.get("enqueued_at", "") for e in queue if e.get("enqueued_at")]
    period_start = min(all_times) if all_times else None
    period_end = max(all_times) if all_times else None

    return {
        "user_id": user_id,
        "period_start": period_start,
        "period_end": period_end,
        "total_changes": len(queue),
        "unique_nodes": len(sorted_groups),
        "total_affected_issues": total_affected,
        "groups": sorted_groups,
    }


# ============================================================================
# DIGEST FORMATTING
# ============================================================================

def format_digest_for_slack(digest: Dict[str, Any], delivery_mode: str) -> Optional[Dict[str, Any]]:
    """
    Formats a compiled digest as a Slack Block Kit message.

    Returns None if there's nothing to report (empty digest).
    """
    period_label = "daily" if delivery_mode == "daily" else "weekly"

    if not digest["groups"]:
        # Nothing to report — don't send a digest at all
        return None

    # Header
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"📬 Your {period_label.title()} Context Digest",
                "emoji": True,
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*{digest['unique_nodes']}* piece(s) of context you depend on changed, "
                    f"affecting *{digest['total_affected_issues']}* of your issue(s) "
                    f"across *{digest['total_changes']}* total change(s)."
                ),
            },
        },
        {"type": "divider"},
    ]

    # One section per changed node (max 10 to avoid Slack message size limits)
    for group in digest["groups"][:10]:
        magnitude = group["max_magnitude"]
        if magnitude < 0.10:
            emoji = "📝"
            magnitude_text = "minor"
        elif magnitude < 0.30:
            emoji = "📋"
            magnitude_text = "meaningful"
        elif magnitude < 0.70:
            emoji = "⚠️"
            magnitude_text = "significant"
        else:
            emoji = "🚨"
            magnitude_text = "major"

        issues_text = ", ".join(group["affected_issues"][:5])
        if len(group["affected_issues"]) > 5:
            issues_text += f" (+{len(group['affected_issues']) - 5} more)"

        change_word = "change" if group["change_count"] == 1 else "changes"

        text = (
            f"{emoji} *{group['node_title']}* ({group['node_type']})\n"
            f"• {group['change_count']} {change_word}, largest: {magnitude_text} ({magnitude * 100:.0f}%)\n"
            f"• Affects: {issues_text}"
        )

        section_block = {
            "type": "section",
            "text": {"type": "mrkdwn", "text": text},
        }

        # Add button if URL available
        if group.get("node_url"):
            section_block["accessory"] = {
                "type": "button",
                "text": {"type": "plain_text", "text": "View"},
                "url": group["node_url"],
                "action_id": f"view_{group['node_id']}",
            }

        blocks.append(section_block)

    if len(digest["groups"]) > 10:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"_…and {len(digest['groups']) - 10} more. View full digest in ContextShip._",
            },
        })

    # Footer
    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": (
                    f"🧠 ContextShip • {period_label.title()} Digest • "
                    f"{datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}"
                ),
            }
        ],
    })

    # Fallback text for notifications
    fallback = (
        f"📬 Your {period_label} Context Digest: "
        f"{digest['unique_nodes']} changes affecting {digest['total_affected_issues']} issues"
    )

    return {"blocks": blocks, "text": fallback}


def format_digest_for_inapp(digest: Dict[str, Any], delivery_mode: str) -> Optional[Dict[str, Any]]:
    """
    Formats a compiled digest as an in-app notification.
    Returns a dict suitable for create_notification().

    Returns None if there's nothing to report.
    """
    period_label = "daily" if delivery_mode == "daily" else "weekly"

    if not digest["groups"]:
        return None

    # Top 3 most impactful changes
    top_changes = digest["groups"][:3]
    summary_parts = []
    for g in top_changes:
        summary_parts.append(f"• {g['node_title']} ({g['change_count']} change(s))")

    more_text = ""
    if len(digest["groups"]) > 3:
        more_text = f"\n…and {len(digest['groups']) - 3} more"

    title = f"📬 Your {period_label.title()} Context Digest"
    message = (
        f"{digest['unique_nodes']} piece(s) of context changed, "
        f"affecting {digest['total_affected_issues']} of your issue(s).\n\n"
        + "\n".join(summary_parts)
        + more_text
    )

    return {
        "notification_type": "digest",
        "title": title,
        "message": message,
        "link": "/contextship/analytics",
        "related_entity": {
            "type": "digest",
            "delivery_mode": delivery_mode,
            "unique_nodes": digest["unique_nodes"],
            "total_changes": digest["total_changes"],
            "total_affected_issues": digest["total_affected_issues"],
        },
    }


# ============================================================================
# DIGEST PROCESSING (called by external cron)
# ============================================================================

def process_all_digests(user_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Processes digests for all users (or a specific list) whose schedule is due.

    Called by an external cron job (e.g., GitHub Actions hourly).
    Idempotent — safe to call frequently.

    Returns summary of what was processed:
    {
        "processed": N,
        "sent": N,
        "skipped": N,
        "errors": N
    }
    """
    from . import preferences

    # If no user list provided, we can't do anything
    if not user_ids:
        logger.warning("process_all_digests called without user list — nothing to do")
        return {
            "processed": 0,
            "sent": 0,
            "skipped": 0,
            "errors": 0,
        }

    sent = 0
    skipped = 0
    errors = 0

    for user_id in user_ids:
        try:
            result = process_user_digest(user_id)
            if result.get("sent"):
                sent += 1
            else:
                skipped += 1
        except Exception as e:
            logger.error(f"Failed to process digest for user {user_id}: {e}", exc_info=True)
            errors += 1

    logger.info(
        f"Digest processing complete: {sent} sent, {skipped} skipped, {errors} errors"
    )

    return {
        "processed": len(user_ids),
        "sent": sent,
        "skipped": skipped,
        "errors": errors,
    }


def process_user_digest(user_id: str) -> Dict[str, Any]:
    """
    Processes the digest for a single user, if it's time.

    Returns:
    {
        "sent": bool,
        "reason": str,
        "slack_sent": bool,
        "inapp_sent": bool,
        "digest_summary": {...} or None
    }
    """
    from . import preferences

    prefs = preferences.get_user_preferences(user_id)

    # Check if digest mode is enabled
    delivery_mode = prefs.get("delivery_mode", DEFAULT_DELIVERY_MODE)
    if delivery_mode not in ("daily", "weekly"):
        return {"sent": False, "reason": f"delivery_mode is '{delivery_mode}', not digest"}

    # Check if it's time
    if not should_send_digest_now(user_id, prefs):
        return {"sent": False, "reason": "Not yet time for digest"}

    # Prune stale entries first
    prune_stale_entries(user_id)

    # Get the queue
    queue = get_queue(user_id)
    if not queue:
        return {"sent": False, "reason": "Queue empty — nothing to digest"}

    # Compile the digest
    digest = compile_digest(user_id, queue)

    # Send via Slack (if user opted in and webhook is configured)
    slack_sent = False
    slack_error = None
    if prefs.get("slack_enabled") and slack_dispatcher.is_slack_configured():
        slack_message = format_digest_for_slack(digest, delivery_mode)
        if slack_message:
            try:
                # Use the custom_message parameter if supported
                result = slack_dispatcher.send_to_slack(
                    node_title=f"{digest['unique_nodes']} context changes",
                    node_type="digest",
                    node_url="",
                    node_id=f"digest_{user_id}",
                    change_magnitude=0.0,
                    affected_issues=[],
                    affected_users_count=1,
                    primary_issue="",
                    explanation=f"Digest of {digest['total_changes']} changes",
                    custom_message=slack_message,
                )
                slack_sent = result.get("sent", False)
                slack_error = result.get("error")
            except TypeError:
                # Fallback if custom_message parameter not supported
                # This shouldn't happen in production, but defensive coding
                logger.warning("slack_dispatcher.send_to_slack doesn't support custom_message")
                slack_sent = False
                slack_error = "custom_message parameter not supported"

    # Send in-app notification
    inapp_sent = False
    inapp_message = format_digest_for_inapp(digest, delivery_mode)
    if inapp_message:
        try:
            from collaboration.notifications import create_notification
            create_notification(
                user_id=user_id,
                notification_type=inapp_message["notification_type"],
                title=inapp_message["title"],
                message=inapp_message["message"],
                link=inapp_message["link"],
                related_entity=inapp_message["related_entity"],
                actor_account_id="system",
                actor_display_name="ContextShip",
            )
            inapp_sent = True
        except Exception as e:
            logger.error(f"Failed to send in-app digest to {user_id}: {e}")

    # Clear the queue (only if at least one channel succeeded)
    if slack_sent or inapp_sent:
        clear_queue(user_id)
        set_last_sent(user_id, datetime.datetime.utcnow().isoformat() + "Z")

    return {
        "sent": slack_sent or inapp_sent,
        "slack_sent": slack_sent,
        "slack_error": slack_error,
        "inapp_sent": inapp_sent,
        "digest_summary": {
            "unique_nodes": digest["unique_nodes"],
            "total_changes": digest["total_changes"],
            "total_affected_issues": digest["total_affected_issues"],
        },
    }


# ============================================================================
# PUBLIC API
# ============================================================================

__all__ = [
    "enqueue_notification",
    "get_queue",
    "clear_queue",
    "prune_stale_entries",
    "get_last_sent",
    "set_last_sent",
    "should_send_digest_now",
    "compile_digest",
    "format_digest_for_slack",
    "format_digest_for_inapp",
    "process_all_digests",
    "process_user_digest",
    "VALID_DELIVERY_MODES",
    "VALID_DAYS",
    "DEFAULT_DELIVERY_MODE",
    "DEFAULT_DIGEST_TIME",
    "DEFAULT_TIMEZONE",
    "STALE_THRESHOLD_DAYS",
]