"""
ContextShip Collaboration — Unified Implementation

This module provides all team collaboration features in a single file:
- Annotations: Team commentary on AI outputs and context nodes
- Discussions: Threaded conversations on context decisions
- Notifications: In-app alerts for mentions, replies, and updates
- Templates: Shared, versioned, rated context libraries

All functions use the forge_api.storage interface for persistence.
"""

import os
import json
import logging
import datetime
import time
import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# CONSTANTS & PATTERNS
# ==========================================

# Annotation target types
VALID_TARGET_TYPES = {
    "summary",           # The AI summary itself
    "context_node",      # A specific retrieved context node
    "visual_evidence",   # A diagram/screenshot analysis
    "action"             # An automated action decision
}

# Notification types
VALID_NOTIFICATION_TYPES = {
    "mention",              # Someone @mentioned the user
    "reply",                # Someone replied to user's discussion
    "annotation",           # New annotation on user's content
    "reaction",             # Someone reacted to user's annotation
    "discussion_created",   # New discussion on user's issue
    "resolved"              # User's discussion was resolved
}

# Template categories
VALID_CATEGORIES = {
    "security",
    "architecture",
    "performance",
    "process",
    "incident",
    "onboarding",
    "review",
    "custom"
}

# Template constraints
MAX_TEMPLATE_NAME_LENGTH = 100
MAX_TEMPLATE_CONTENT_LENGTH = 10000
MAX_TAGS = 10

# Regex patterns
MENTION_PATTERN = re.compile(r'@([a-zA-Z0-9_:\-]+)')
VARIABLE_PATTERN = re.compile(r'\{\{([a-zA-Z0-9_]+)\}\}')

# Stop words for keyword extraction (used in templates)
STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "must", "shall", "can", "need",
    "this", "that", "these", "those", "i", "you", "he", "she", "it",
    "we", "they", "what", "which", "who", "when", "where", "why", "how",
    "all", "each", "every", "both", "few", "more", "most", "other",
    "some", "such", "no", "not", "only", "own", "same", "so", "than",
    "too", "very", "just", "because", "as", "until", "while", "about",
    "between", "through", "during", "before", "after", "above", "below",
    "up", "down", "out", "off", "over", "under", "again", "further"
}


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def _generate_id(prefix: str, *parts) -> str:
    """Generates a unique ID with timestamp and content hash."""
    timestamp = int(time.time() * 1000)
    content = ":".join(str(p) for p in parts) + f":{timestamp}"
    content_hash = hashlib.sha256(content.encode()).hexdigest()[:8]
    return f"{prefix}_{timestamp}_{content_hash}"


def _now_iso() -> str:
    """Returns current UTC time in ISO format."""
    return datetime.datetime.utcnow().isoformat() + "Z"


def _get_storage_json(key: str, default=None):
    """Safely retrieves and parses JSON from storage."""
    raw = storage.get(key)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.error(f"Failed to parse JSON for key: {key}")
        return default


def _set_storage_json(key: str, value: Any):
    """Safely serializes and stores JSON."""
    storage.set(key, json.dumps(value))


def _add_to_index(index_key: str, entity_id: str):
    """Adds an entity ID to a list-based index."""
    index = _get_storage_json(index_key, [])
    if entity_id not in index:
        index.append(entity_id)
        _set_storage_json(index_key, index)


def _remove_from_index(index_key: str, entity_id: str):
    """Removes an entity ID from a list-based index."""
    index = _get_storage_json(index_key, [])
    if entity_id in index:
        index.remove(entity_id)
        _set_storage_json(index_key, index)


# ==========================================
# ANNOTATIONS
# ==========================================

def create_annotation(
    issue_key: str,
    target_type: str,
    target_id: str,
    author_account_id: str,
    author_display_name: str,
    content: str,
    stream_id: Optional[str] = None
) -> Dict[str, Any]:
    """Creates a new annotation on an AI output or context node."""
    if target_type not in VALID_TARGET_TYPES:
        raise ValueError(f"Invalid target_type: {target_type}. Must be one of {VALID_TARGET_TYPES}")
    
    if not content or not content.strip():
        raise ValueError("Annotation content cannot be empty")
    
    if len(content) > 2000:
        raise ValueError("Annotation content cannot exceed 2000 characters")
    
    annotation_id = _generate_id("ann", issue_key, target_id, content[:50])
    now = _now_iso()
    
    annotation = {
        "id": annotation_id,
        "issue_key": issue_key,
        "stream_id": stream_id,
        "target_type": target_type,
        "target_id": target_id,
        "author": {
            "accountId": author_account_id,
            "displayName": author_display_name
        },
        "content": content.strip(),
        "reactions": {},
        "created_at": now,
        "updated_at": now
    }
    
    # Store the annotation
    _set_storage_json(f"annotation_{annotation_id}", annotation)
    
    # Update indexes
    _add_to_index(f"collab_index_{issue_key}_annotations", annotation_id)
    _add_to_index(f"target_annotations_{target_id}", annotation_id)
    
    logger.info(f"Created annotation {annotation_id} on {target_type}:{target_id}")
    
    return annotation


def get_annotations_for_issue(issue_key: str) -> List[Dict[str, Any]]:
    """Returns all annotations for an issue, sorted by creation time (newest first)."""
    annotation_ids = _get_storage_json(f"collab_index_{issue_key}_annotations", [])
    
    annotations = []
    for ann_id in annotation_ids:
        ann = _get_storage_json(f"annotation_{ann_id}")
        if ann:
            annotations.append(ann)
    
    annotations.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return annotations


def get_annotations_for_target(target_id: str) -> List[Dict[str, Any]]:
    """Returns all annotations for a specific target (node, summary, etc.)."""
    annotation_ids = _get_storage_json(f"target_annotations_{target_id}", [])
    
    annotations = []
    for ann_id in annotation_ids:
        ann = _get_storage_json(f"annotation_{ann_id}")
        if ann:
            annotations.append(ann)
    
    annotations.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return annotations


def toggle_reaction(
    annotation_id: str,
    user_account_id: str,
    emoji: str
) -> Dict[str, Any]:
    """Toggles a reaction (emoji) on an annotation. Returns the updated annotation."""
    annotation = _get_storage_json(f"annotation_{annotation_id}")
    if not annotation:
        raise ValueError(f"Annotation not found: {annotation_id}")
    
    reactions = annotation.get("reactions", {})
    
    if emoji not in reactions:
        reactions[emoji] = []
    
    # Toggle: add if not present, remove if present
    if user_account_id in reactions[emoji]:
        reactions[emoji].remove(user_account_id)
        if not reactions[emoji]:
            del reactions[emoji]
    else:
        reactions[emoji].append(user_account_id)
    
    annotation["reactions"] = reactions
    annotation["updated_at"] = _now_iso()
    
    _set_storage_json(f"annotation_{annotation_id}", annotation)
    
    return annotation


def delete_annotation(annotation_id: str, user_account_id: str) -> bool:
    """Deletes an annotation. Only the author can delete their own annotations."""
    annotation = _get_storage_json(f"annotation_{annotation_id}")
    if not annotation:
        return False
    
    # Only author can delete
    if annotation["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the author can delete their annotation")
    
    # Remove from storage
    storage.delete(f"annotation_{annotation_id}")
    
    # Remove from indexes
    issue_key = annotation["issue_key"]
    target_id = annotation["target_id"]
    
    _remove_from_index(f"collab_index_{issue_key}_annotations", annotation_id)
    _remove_from_index(f"target_annotations_{target_id}", annotation_id)
    
    return True


# ==========================================
# DISCUSSIONS
# ==========================================

def extract_mentions(content: str) -> List[str]:
    """Extracts @mentions from content. Returns list of account IDs."""
    mentions = MENTION_PATTERN.findall(content)
    return list(set(m for m in mentions if m))


def create_discussion(
    issue_key: str,
    author_account_id: str,
    author_display_name: str,
    content: str,
    parent_id: Optional[str] = None,
    stream_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Creates a new discussion thread or reply.
    
    If parent_id is None, this is a top-level discussion.
    If parent_id is provided, this is a reply to that discussion.
    """
    if not content or not content.strip():
        raise ValueError("Discussion content cannot be empty")
    
    if len(content) > 5000:
        raise ValueError("Discussion content cannot exceed 5000 characters")
    
    discussion_id = _generate_id("disc", issue_key, content[:50])
    now = _now_iso()
    
    # Extract @mentions
    mentions = extract_mentions(content)
    
    # Determine root_id (for threading)
    if parent_id:
        # This is a reply - find the root
        parent = _get_storage_json(f"discussion_{parent_id}")
        if not parent:
            raise ValueError(f"Parent discussion not found: {parent_id}")
        root_id = parent.get("root_id") or parent_id
    else:
        root_id = discussion_id
    
    discussion = {
        "id": discussion_id,
        "issue_key": issue_key,
        "stream_id": stream_id,
        "parent_id": parent_id,
        "root_id": root_id,
        "author": {
            "accountId": author_account_id,
            "displayName": author_display_name
        },
        "content": content.strip(),
        "mentions": mentions,
        "resolved": False,
        "resolution": None,
        "resolved_by": None,
        "resolved_at": None,
        "reply_count": 0,
        "created_at": now,
        "updated_at": now
    }
    
    # Store the discussion
    _set_storage_json(f"discussion_{discussion_id}", discussion)
    
    # Update issue index
    _add_to_index(f"collab_index_{issue_key}_discussions", discussion_id)
    
    # If this is a reply, update parent's reply count and root's reply count
    if parent_id:
        _increment_reply_count(parent_id)
        if root_id != parent_id:
            _increment_reply_count(root_id)
    
    logger.info(f"Created discussion {discussion_id} (parent: {parent_id})")
    
    return discussion


def _increment_reply_count(discussion_id: str):
    """Increments the reply count for a discussion."""
    discussion = _get_storage_json(f"discussion_{discussion_id}")
    if not discussion:
        return
    
    discussion["reply_count"] = discussion.get("reply_count", 0) + 1
    discussion["updated_at"] = _now_iso()
    
    _set_storage_json(f"discussion_{discussion_id}", discussion)


def get_discussions_for_issue(issue_key: str) -> Dict[str, Any]:
    """
    Returns all discussions for an issue, organized as a tree.
    Returns: {"threads": [...], "total_count": N}
    """
    discussion_ids = _get_storage_json(f"collab_index_{issue_key}_discussions", [])
    
    # Load all discussions
    all_discussions = []
    for disc_id in discussion_ids:
        disc = _get_storage_json(f"discussion_{disc_id}")
        if disc:
            all_discussions.append(disc)
    
    # Build thread tree
    threads = _build_thread_tree(all_discussions)
    
    return {
        "threads": threads,
        "total_count": len(all_discussions)
    }


def _build_thread_tree(discussions: List[Dict]) -> List[Dict]:
    """Organizes discussions into a tree structure."""
    children_map = {}
    roots = []
    
    # First pass: identify roots and group children
    for disc in discussions:
        parent_id = disc.get("parent_id")
        if parent_id is None:
            roots.append(disc)
        else:
            if parent_id not in children_map:
                children_map[parent_id] = []
            children_map[parent_id].append(disc)
    
    # Second pass: attach children to parents (recursive)
    def attach_children(disc):
        disc_id = disc["id"]
        if disc_id in children_map:
            disc["replies"] = sorted(
                children_map[disc_id],
                key=lambda d: d.get("created_at", "")
            )
            for reply in disc["replies"]:
                attach_children(reply)
        else:
            disc["replies"] = []
    
    for root in roots:
        attach_children(root)
    
    # Sort roots by creation time (newest first)
    roots.sort(key=lambda d: d.get("created_at", ""), reverse=True)
    
    return roots


def get_discussion_thread(root_id: str) -> Optional[Dict[str, Any]]:
    """Returns a full discussion thread by its root ID."""
    root = _get_storage_json(f"discussion_{root_id}")
    if not root:
        return None
    
    # Find all replies
    issue_key = root.get("issue_key")
    if not issue_key:
        return root
    
    all_discussions = get_discussions_for_issue(issue_key)
    
    # Find the thread in the tree
    def find_thread(threads, target_id):
        for thread in threads:
            if thread["id"] == target_id:
                return thread
            found = find_thread(thread.get("replies", []), target_id)
            if found:
                return found
        return None
    
    return find_thread(all_discussions["threads"], root_id)


def resolve_discussion(
    discussion_id: str,
    user_account_id: str,
    user_display_name: str,
    resolution: Optional[str] = None
) -> Dict[str, Any]:
    """Marks a discussion as resolved."""
    discussion = _get_storage_json(f"discussion_{discussion_id}")
    if not discussion:
        raise ValueError(f"Discussion not found: {discussion_id}")
    
    # Use root_id for resolution (resolve the whole thread)
    target_id = discussion.get("root_id") or discussion_id
    target = _get_storage_json(f"discussion_{target_id}")
    if target:
        discussion = target
    
    discussion["resolved"] = True
    discussion["resolution"] = resolution
    discussion["resolved_by"] = {
        "accountId": user_account_id,
        "displayName": user_display_name
    }
    discussion["resolved_at"] = _now_iso()
    discussion["updated_at"] = discussion["resolved_at"]
    
    _set_storage_json(f"discussion_{target_id}", discussion)
    
    return discussion


def unresolve_discussion(discussion_id: str) -> Dict[str, Any]:
    """Reopens a resolved discussion."""
    discussion = _get_storage_json(f"discussion_{discussion_id}")
    if not discussion:
        raise ValueError(f"Discussion not found: {discussion_id}")
    
    target_id = discussion.get("root_id") or discussion_id
    target = _get_storage_json(f"discussion_{target_id}")
    if target:
        discussion = target
    
    discussion["resolved"] = False
    discussion["resolution"] = None
    discussion["resolved_by"] = None
    discussion["resolved_at"] = None
    discussion["updated_at"] = _now_iso()
    
    _set_storage_json(f"discussion_{target_id}", discussion)
    
    return discussion


# ==========================================
# NOTIFICATIONS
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
    """Creates a new notification for a user."""
    if notification_type not in VALID_NOTIFICATION_TYPES:
        raise ValueError(f"Invalid notification type: {notification_type}")
    
    notification_id = _generate_id("notif", user_id, title)
    now = _now_iso()
    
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
    _set_storage_json(f"notification_{notification_id}", notification)
    
    # Add to user's notification index (newest first)
    index_key = f"notifications_{user_id}"
    index = _get_storage_json(index_key, [])
    if notification_id not in index:
        index.insert(0, notification_id)
        # Keep only last 200 notifications per user
        index = index[:200]
        _set_storage_json(index_key, index)
    
    # Add to unread index
    unread_key = f"notifications_unread_{user_id}"
    unread = _get_storage_json(unread_key, [])
    if notification_id not in unread:
        unread.insert(0, notification_id)
        _set_storage_json(unread_key, unread)
    
    logger.info(f"Created notification {notification_id} for user {user_id}")
    
    return notification


def get_notifications_for_user(
    user_id: str,
    unread_only: bool = False,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """Returns notifications for a user."""
    index_key = f"notifications_unread_{user_id}" if unread_only else f"notifications_{user_id}"
    notification_ids = _get_storage_json(index_key, [])
    
    notifications = []
    for notif_id in notification_ids[:limit]:
        notif = _get_storage_json(f"notification_{notif_id}")
        if notif:
            notifications.append(notif)
    
    return notifications


def get_unread_count(user_id: str) -> int:
    """Returns the count of unread notifications for a user."""
    unread = _get_storage_json(f"notifications_unread_{user_id}", [])
    return len(unread)


def mark_as_read(notification_id: str, user_id: str) -> bool:
    """Marks a notification as read."""
    notification = _get_storage_json(f"notification_{notification_id}")
    if not notification:
        return False
    
    # Verify ownership
    if notification.get("user_id") != user_id:
        return False
    
    if notification.get("read"):
        return True  # Already read
    
    notification["read"] = True
    _set_storage_json(f"notification_{notification_id}", notification)
    
    # Remove from unread index
    unread_key = f"notifications_unread_{user_id}"
    unread = _get_storage_json(unread_key, [])
    if notification_id in unread:
        unread.remove(notification_id)
        _set_storage_json(unread_key, unread)
    
    return True


def mark_all_as_read(user_id: str) -> int:
    """Marks all notifications as read for a user. Returns count marked."""
    unread_key = f"notifications_unread_{user_id}"
    unread = _get_storage_json(unread_key, [])
    
    count = 0
    for notif_id in unread:
        if mark_as_read(notif_id, user_id):
            count += 1
    
    return count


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
) -> Optional[Dict[str, Any]]:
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
    """Notifies all subscribers of an issue about a new annotation. Excludes the author."""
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


# ==========================================
# TEMPLATES
# ==========================================

def extract_variables(content: str) -> List[str]:
    """Extracts {{variable}} placeholders from template content."""
    matches = VARIABLE_PATTERN.findall(content)
    return sorted(set(matches))


def render_template(content: str, variables: Dict[str, str]) -> str:
    """Renders a template by replacing {{variables}} with provided values."""
    result = content
    for key, value in variables.items():
        placeholder = f"{{{{{key}}}}}"
        result = result.replace(placeholder, str(value))
    return result


def create_template(
    name: str,
    description: str,
    content: str,
    category: str,
    author_account_id: str,
    author_display_name: str,
    tags: Optional[List[str]] = None,
    visibility: str = "team"  # "team" | "org" | "private"
) -> Dict[str, Any]:
    """Creates a new template."""
    
    # Validation
    if not name or not name.strip():
        raise ValueError("Template name is required")
    if len(name) > MAX_TEMPLATE_NAME_LENGTH:
        raise ValueError(f"Name cannot exceed {MAX_TEMPLATE_NAME_LENGTH} characters")
    if not content or not content.strip():
        raise ValueError("Template content is required")
    if len(content) > MAX_TEMPLATE_CONTENT_LENGTH:
        raise ValueError(f"Content cannot exceed {MAX_TEMPLATE_CONTENT_LENGTH} characters")
    if category not in VALID_CATEGORIES:
        raise ValueError(f"Invalid category. Must be one of: {VALID_CATEGORIES}")
    if tags and len(tags) > MAX_TAGS:
        raise ValueError(f"Cannot have more than {MAX_TAGS} tags")
    
    template_id = _generate_id("tmpl", name)
    now = _now_iso()
    
    # Extract variables from content
    variables = extract_variables(content)
    
    # Normalize tags
    normalized_tags = sorted(set(
        tag.strip().lower() for tag in (tags or [])
        if tag and tag.strip()
    ))
    
    template = {
        "id": template_id,
        "name": name.strip(),
        "description": (description or "").strip(),
        "category": category,
        "tags": normalized_tags,
        "content": content,
        "variables": variables,
        "visibility": visibility,
        "author": {
            "accountId": author_account_id,
            "displayName": author_display_name
        },
        "version": 1,
        "version_history": [
            {
                "version": 1,
                "content": content,
                "variables": variables,
                "changed_at": now,
                "changed_by": {
                    "accountId": author_account_id,
                    "displayName": author_display_name
                },
                "change_note": "Initial version"
            }
        ],
        "rating": 0.0,
        "rating_count": 0,
        "rating_sum": 0,
        "usage_count": 0,
        "created_at": now,
        "updated_at": now
    }
    
    # Store the template
    _set_storage_json(f"template_{template_id}", template)
    
    # Add to indexes
    _add_to_index("templates_global_index", template_id)
    _add_to_index(f"templates_category_{category}", template_id)
    for tag in normalized_tags:
        _add_to_index(f"templates_tag_{tag}", template_id)
    _add_to_index(f"templates_author_{author_account_id}", template_id)
    
    logger.info(f"Created template {template_id}: {name}")
    
    return template


def get_template(template_id: str) -> Optional[Dict[str, Any]]:
    """Returns a single template by ID."""
    return _get_storage_json(f"template_{template_id}")


def list_templates(
    category: Optional[str] = None,
    tag: Optional[str] = None,
    author_id: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "rating",  # "rating" | "usage" | "recent" | "name"
    limit: int = 50,
    offset: int = 0
) -> Dict[str, Any]:
    """Lists templates with filtering, searching, and sorting."""
    
    # Determine which index to use
    if category:
        index_key = f"templates_category_{category}"
    elif tag:
        index_key = f"templates_tag_{tag.lower()}"
    elif author_id:
        index_key = f"templates_author_{author_id}"
    else:
        index_key = "templates_global_index"
    
    template_ids = _get_storage_json(index_key, [])
    
    # Load all templates
    templates = []
    for tid in template_ids:
        template = get_template(tid)
        if template:
            templates.append(template)
    
    # Apply search filter
    if search:
        search_lower = search.lower()
        templates = [
            t for t in templates
            if search_lower in t["name"].lower()
            or search_lower in t.get("description", "").lower()
            or search_lower in t["content"].lower()
            or any(search_lower in tag for tag in t.get("tags", []))
        ]
    
    # Sort
    if sort_by == "rating":
        templates.sort(key=lambda t: (t.get("rating", 0), t.get("rating_count", 0)), reverse=True)
    elif sort_by == "usage":
        templates.sort(key=lambda t: t.get("usage_count", 0), reverse=True)
    elif sort_by == "recent":
        templates.sort(key=lambda t: t.get("updated_at", ""), reverse=True)
    elif sort_by == "name":
        templates.sort(key=lambda t: t["name"].lower())
    
    total = len(templates)
    templates = templates[offset:offset + limit]
    
    return {
        "templates": templates,
        "total": total,
        "limit": limit,
        "offset": offset
    }


def get_templates_by_author(account_id: str) -> List[Dict[str, Any]]:
    """Returns all templates created by a specific author."""
    result = list_templates(author_id=account_id, sort_by="recent")
    return result["templates"]


def update_template(
    template_id: str,
    user_account_id: str,
    user_display_name: str,
    name: Optional[str] = None,
    description: Optional[str] = None,
    content: Optional[str] = None,
    category: Optional[str] = None,
    tags: Optional[List[str]] = None,
    change_note: Optional[str] = None
) -> Dict[str, Any]:
    """Updates a template. Only the author can update. If content changes, creates a new version."""
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    # Only author can update
    if template["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the template author can update it")
    
    now = _now_iso()
    
    # Update basic fields
    if name is not None:
        if len(name) > MAX_TEMPLATE_NAME_LENGTH:
            raise ValueError(f"Name cannot exceed {MAX_TEMPLATE_NAME_LENGTH} characters")
        template["name"] = name.strip()
    
    if description is not None:
        template["description"] = description.strip()
    
    if category is not None:
        if category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {category}")
        # Update category index
        old_category = template["category"]
        if old_category != category:
            _remove_from_index(f"templates_category_{old_category}", template_id)
            _add_to_index(f"templates_category_{category}", template_id)
        template["category"] = category
    
    if tags is not None:
        if len(tags) > MAX_TAGS:
            raise ValueError(f"Cannot have more than {MAX_TAGS} tags")
        # Update tag indexes
        old_tags = set(template.get("tags", []))
        new_tags = sorted(set(tag.strip().lower() for tag in tags if tag and tag.strip()))
        new_tags_set = set(new_tags)
        
        for removed_tag in old_tags - new_tags_set:
            _remove_from_index(f"templates_tag_{removed_tag}", template_id)
        for added_tag in new_tags_set - old_tags:
            _add_to_index(f"templates_tag_{added_tag}", template_id)
        
        template["tags"] = new_tags
    
    # If content changed, create a new version
    if content is not None and content != template["content"]:
        if len(content) > MAX_TEMPLATE_CONTENT_LENGTH:
            raise ValueError(f"Content cannot exceed {MAX_TEMPLATE_CONTENT_LENGTH} characters")
        
        new_version = template["version"] + 1
        variables = extract_variables(content)
        
        template["content"] = content
        template["variables"] = variables
        template["version"] = new_version
        template["version_history"].append({
            "version": new_version,
            "content": content,
            "variables": variables,
            "changed_at": now,
            "changed_by": {
                "accountId": user_account_id,
                "displayName": user_display_name
            },
            "change_note": change_note or f"Updated to version {new_version}"
        })
    
    template["updated_at"] = now
    _set_storage_json(f"template_{template_id}", template)
    
    logger.info(f"Updated template {template_id} to version {template['version']}")
    
    return template


def delete_template(template_id: str, user_account_id: str) -> bool:
    """Deletes a template. Only the author can delete."""
    template = get_template(template_id)
    if not template:
        return False
    
    if template["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the template author can delete it")
    
    # Remove from storage
    storage.delete(f"template_{template_id}")
    
    # Remove from all indexes
    _remove_from_index("templates_global_index", template_id)
    _remove_from_index(f"templates_category_{template['category']}", template_id)
    for tag in template.get("tags", []):
        _remove_from_index(f"templates_tag_{tag}", template_id)
    _remove_from_index(f"templates_author_{template['author']['accountId']}", template_id)
    
    logger.info(f"Deleted template {template_id}")
    return True


def rate_template(
    template_id: str,
    user_account_id: str,
    rating: int  # 1-5
) -> Dict[str, Any]:
    """Rates a template (1-5 stars). Each user can only rate once (their latest rating counts)."""
    if not (1 <= rating <= 5):
        raise ValueError("Rating must be between 1 and 5")
    
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    # Check if user already rated
    rating_key = f"template_rating_{template_id}_{user_account_id}"
    existing_rating_raw = storage.get(rating_key)
    
    if existing_rating_raw:
        # Update existing rating
        old_rating = int(existing_rating_raw)
        template["rating_sum"] = template.get("rating_sum", 0) - old_rating + rating
        storage.set(rating_key, str(rating))
    else:
        # New rating
        template["rating_sum"] = template.get("rating_sum", 0) + rating
        template["rating_count"] = template.get("rating_count", 0) + 1
        storage.set(rating_key, str(rating))
    
    # Recalculate average
    if template["rating_count"] > 0:
        template["rating"] = round(template["rating_sum"] / template["rating_count"], 2)
    else:
        template["rating"] = 0.0
    
    template["updated_at"] = _now_iso()
    _set_storage_json(f"template_{template_id}", template)
    
    return template


def get_user_rating(template_id: str, user_account_id: str) -> Optional[int]:
    """Returns the user's rating for a template, or None if not rated."""
    rating_key = f"template_rating_{template_id}_{user_account_id}"
    raw = storage.get(rating_key)
    if raw:
        return int(raw)
    return None


def record_template_usage(template_id: str) -> Dict[str, Any]:
    """Increments the usage count for a template."""
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    template["usage_count"] = template.get("usage_count", 0) + 1
    template["updated_at"] = _now_iso()
    _set_storage_json(f"template_{template_id}", template)
    
    return template


def get_template_version(template_id: str, version: int) -> Optional[Dict[str, Any]]:
    """Returns a specific version of a template."""
    template = get_template(template_id)
    if not template:
        return None
    
    for v in template.get("version_history", []):
        if v["version"] == version:
            return v
    
    return None


def rollback_template(
    template_id: str,
    target_version: int,
    user_account_id: str,
    user_display_name: str
) -> Dict[str, Any]:
    """Rolls back a template to a previous version (creates a new version with old content)."""
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    if template["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the template author can rollback")
    
    target = get_template_version(template_id, target_version)
    if not target:
        raise ValueError(f"Version {target_version} not found")
    
    return update_template(
        template_id=template_id,
        user_account_id=user_account_id,
        user_display_name=user_display_name,
        content=target["content"],
        change_note=f"Rolled back to version {target_version}"
    )


def get_categories() -> List[Dict[str, Any]]:
    """Returns all categories with template counts."""
    categories = []
    for category in VALID_CATEGORIES:
        index_key = f"templates_category_{category}"
        templates = _get_storage_json(index_key, [])
        categories.append({
            "name": category,
            "count": len(templates)
        })
    
    # Sort by count descending
    categories.sort(key=lambda c: c["count"], reverse=True)
    return categories


def get_popular_tags(limit: int = 20) -> List[Dict[str, Any]]:
    """Returns the most popular tags across all templates."""
    # This requires scanning all templates - expensive but useful
    all_templates = list_templates(sort_by="recent", limit=1000)["templates"]
    
    tag_counts = {}
    for template in all_templates:
        for tag in template.get("tags", []):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
    
    # Sort by count and return top N
    sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
    return [
        {"tag": tag, "count": count}
        for tag, count in sorted_tags[:limit]
    ]


# ==========================================
# PUBLIC API
# ==========================================
__all__ = [
    # Constants
    "VALID_TARGET_TYPES",
    "VALID_NOTIFICATION_TYPES",
    "VALID_CATEGORIES",
    # Annotations
    "create_annotation",
    "get_annotations_for_issue",
    "get_annotations_for_target",
    "toggle_reaction",
    "delete_annotation",
    # Discussions
    "create_discussion",
    "get_discussions_for_issue",
    "get_discussion_thread",
    "resolve_discussion",
    "unresolve_discussion",
    "extract_mentions",
    # Notifications
    "create_notification",
    "get_notifications_for_user",
    "get_unread_count",
    "mark_as_read",
    "mark_all_as_read",
    "notify_mention",
    "notify_reply",
    "notify_new_annotation",
    # Templates
    "create_template",
    "get_template",
    "list_templates",
    "get_templates_by_author",
    "update_template",
    "delete_template",
    "rate_template",
    "get_user_rating",
    "record_template_usage",
    "get_template_version",
    "rollback_template",
    "get_categories",
    "get_popular_tags",
    "render_template",
    "extract_variables",
]