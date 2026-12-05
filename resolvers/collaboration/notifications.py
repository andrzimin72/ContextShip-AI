import os
import json
import logging
import datetime
import time
import hashlib
from typing import Any, Dict, List, Optional
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# NOTIFICATION TYPES
# ==========================================
VALID_NOTIFICATION_TYPES = {
    "mention",              # Someone @mentioned the user
    "reply",                # Someone replied to user's discussion
    "annotation",           # New annotation on user's content
    "reaction",             # Someone reacted to user's annotation
    "discussion_created",   # New discussion on user's issue
    "resolved"              # User's discussion was resolved
}


# ==========================================
# CREATE NOTIFICATION
# ==========================================
def create_notification(
    user_id: str,
    notification_type: str,
    title: str,
    message: str,
    link: str,
    related_entity: Optional[Dict[str, str]] = None,
    actor_account_id: Optional[str] = None,
    actor_display_name: Optional[str] = None
) -> Dict[str, Any]:
    """
    Creates a new notification for a user.
    """
    if notification_type not in VALID_NOTIFICATION_TYPES:
        raise ValueError(f"Invalid notification type: {notification_type}")
    
    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(f"{user_id}:{title}:{timestamp}".encode()).hexdigest()[:8]
    notification_id = f"notif_{timestamp}_{content_hash}"
    
    now = datetime.datetime.utcnow().isoformat() + "Z"
    
    notification = {
        "id": notification_id,
        "user_id": user_id,
        "type": notification_type,
        "title": title,
        "message": message,
        "link": link,
        "related_entity": related_entity or {},
        "actor": {
            "accountId": actor_account_id,
            "displayName": actor_display_name
        } if actor_account_id else None,
        "read": False,
        "created_at": now
    }
    
    # Store the notification
    storage.set(f"notification_{notification_id}", json.dumps(notification))
    
    # Add to user's notification index
    _add_to_user_index(user_id, notification_id)
    
    # Add to unread index
    _add_to_unread_index(user_id, notification_id)
    
    logger.info(f"Created notification {notification_id} for user {user_id}")
    
    return notification


def _add_to_user_index(user_id: str, notification_id: str):
    index_key = f"notifications_{user_id}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if notification_id not in index:
        index.insert(0, notification_id)  # Newest first
        # Keep only last 200 notifications per user
        index = index[:200]
        storage.set(index_key, json.dumps(index))


def _add_to_unread_index(user_id: str, notification_id: str):
    index_key = f"notifications_unread_{user_id}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if notification_id not in index:
        index.insert(0, notification_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# GET NOTIFICATIONS
# ==========================================
def get_notifications_for_user(
    user_id: str,
    unread_only: bool = False,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """Returns notifications for a user."""
    index_key = f"notifications_unread_{user_id}" if unread_only else f"notifications_{user_id}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return []
    
    notification_ids = json.loads(index_raw)
    
    notifications = []
    for notif_id in notification_ids[:limit]:
        notif_raw = storage.get(f"notification_{notif_id}")
        if notif_raw:
            notifications.append(json.loads(notif_raw))
    
    return notifications


def get_unread_count(user_id: str) -> int:
    """Returns the count of unread notifications for a user."""
    index_key = f"notifications_unread_{user_id}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return 0
    
    return len(json.loads(index_raw))


# ==========================================
# MARK AS READ
# ==========================================
def mark_as_read(notification_id: str, user_id: str) -> bool:
    """Marks a notification as read."""
    notif_raw = storage.get(f"notification_{notification_id}")
    if not notif_raw:
        return False
    
    notification = json.loads(notif_raw)
    
    # Verify ownership
    if notification.get("user_id") != user_id:
        return False
    
    if notification.get("read"):
        return True  # Already read
    
    notification["read"] = True
    storage.set(f"notification_{notification_id}", json.dumps(notification))
    
    # Remove from unread index
    _remove_from_unread_index(user_id, notification_id)
    
    return True


def mark_all_as_read(user_id: str) -> int:
    """Marks all notifications as read for a user. Returns count marked."""
    index_key = f"notifications_unread_{user_id}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return 0
    
    notification_ids = json.loads(index_raw)
    count = 0
    
    for notif_id in notification_ids:
        if mark_as_read(notif_id, user_id):
            count += 1
    
    return count


def _remove_from_unread_index(user_id: str, notification_id: str):
    index_key = f"notifications_unread_{user_id}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    
    index = json.loads(index_raw)
    if notification_id in index:
        index.remove(notification_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# SMART NOTIFICATION GENERATORS
# ==========================================
def notify_mention(
    mentioned_user_id: str,
    actor_account_id: str,
    actor_display_name: str,
    issue_key: str,
    discussion_id: str,
    content_snippet: str
) -> Dict[str, Any]:
    """Creates a mention notification."""
    return create_notification(
        user_id=mentioned_user_id,
        notification_type="mention",
        title=f"{actor_display_name} mentioned you",
        message=f"in {issue_key}: \"{content_snippet[:100]}...\"",
        link=f"/browse/{issue_key}",
        related_entity={"type": "discussion", "id": discussion_id},
        actor_account_id=actor_account_id,
        actor_display_name=actor_display_name
    )


def notify_reply(
    parent_author_id: str,
    replier_account_id: str,
    replier_display_name: str,
    issue_key: str,
    discussion_id: str,
    content_snippet: str
) -> Dict[str, Any]:
    """Creates a reply notification (don't notify yourself)."""
    if parent_author_id == replier_account_id:
        return None  # Don't notify yourself
    
    return create_notification(
        user_id=parent_author_id,
        notification_type="reply",
        title=f"{replier_display_name} replied to your discussion",
        message=f"in {issue_key}: \"{content_snippet[:100]}...\"",
        link=f"/browse/{issue_key}",
        related_entity={"type": "discussion", "id": discussion_id},
        actor_account_id=replier_account_id,
        actor_display_name=replier_display_name
    )


def notify_new_annotation(
    issue_key: str,
    annotation_id: str,
    actor_account_id: str,
    actor_display_name: str,
    target_type: str,
    content_snippet: str,
    subscribers: List[str]
) -> List[Dict[str, Any]]:
    """
    Notifies all subscribers of an issue about a new annotation.
    Excludes the author.
    """
    notifications = []
    for subscriber_id in subscribers:
        if subscriber_id == actor_account_id:
            continue  # Don't notify the author
        
        notif = create_notification(
            user_id=subscriber_id,
            notification_type="annotation",
            title=f"{actor_display_name} added an annotation",
            message=f"on {target_type} in {issue_key}: \"{content_snippet[:100]}...\"",
            link=f"/browse/{issue_key}",
            related_entity={"type": "annotation", "id": annotation_id},
            actor_account_id=actor_account_id,
            actor_display_name=actor_display_name
        )
        notifications.append(notif)
    
    return notifications