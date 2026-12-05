"""
ContextShip Collaboration Package

Provides team collaboration features:
- Annotations: Team commentary on AI outputs and context nodes
- Discussions: Threaded conversations on context decisions
- Notifications: In-app alerts for mentions, replies, and updates
- Templates: Shared, versioned, rated context libraries
"""

# ==========================================
# ANNOTATIONS
# ==========================================
from .annotations import (
    create_annotation,
    get_annotations_for_issue,
    get_annotations_for_target,
    toggle_reaction,
    delete_annotation,
    VALID_TARGET_TYPES,
)

# ==========================================
# DISCUSSIONS
# ==========================================
from .discussions import (
    create_discussion,
    get_discussions_for_issue,
    get_discussion_thread,
    resolve_discussion,
    unresolve_discussion,
    extract_mentions,
)

# ==========================================
# NOTIFICATIONS
# ==========================================
from .notifications import (
    create_notification,
    get_notifications_for_user,
    get_unread_count,
    mark_as_read,
    mark_all_as_read,
    notify_mention,
    notify_reply,
    notify_new_annotation,
    VALID_NOTIFICATION_TYPES,
)

# ==========================================
# TEMPLATES
# ==========================================
from .templates import (
    create_template,
    get_template,
    list_templates,
    get_templates_by_author,
    update_template,
    delete_template,
    rate_template,
    get_user_rating,
    record_template_usage,
    get_template_version,
    rollback_template,
    get_categories,
    get_popular_tags,
    render_template,
    extract_variables,
    VALID_CATEGORIES,
)

# ==========================================
# PUBLIC API
# ==========================================
__all__ = [
    # Annotations
    "create_annotation",
    "get_annotations_for_issue",
    "get_annotations_for_target",
    "toggle_reaction",
    "delete_annotation",
    "VALID_TARGET_TYPES",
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
    "VALID_NOTIFICATION_TYPES",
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
    "VALID_CATEGORIES",
]