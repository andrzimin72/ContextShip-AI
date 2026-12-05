"""
Smart Notifications Package

Proactive notifications based on content changes in the Teamwork Graph.
Sub-feature 1: change detection + in-app notifications.
"""

from .referenced_nodes import (
    record_references,
    get_nodes_for_issue,
    get_issues_for_node,
    get_node_data,
    get_users_who_retrieved_node,
    get_issues_for_user,
    record_user_issue,
)

from .relevance_scorer import (
    compute_relevance_score,
    compute_user_relevance,
    score_recency,
    score_breadth,
    score_magnitude,
)

from .change_detector import (
    detect_change_for_node,
    detect_changes,
)

from .preferences import (
    get_user_preferences,
    set_user_preferences,
    apply_preset,
    PRESETS,
    DEFAULT_PREFERENCES,
)

__all__ = [
    # Referenced nodes
    "record_references",
    "get_nodes_for_issue",
    "get_issues_for_node",
    "get_node_data",
    "get_users_who_retrieved_node",
    "get_issues_for_user",
    "record_user_issue",
    # Relevance scorer
    "compute_relevance_score",
    "compute_user_relevance",
    "score_recency",
    "score_breadth",
    "score_magnitude",
    # Change detector
    "detect_change_for_node",
    "detect_changes",
    # Preferences
    "get_user_preferences",
    "set_user_preferences",
    "apply_preset",
    "PRESETS",
    "DEFAULT_PREFERENCES",
)

from .slack_dispatcher import (
    get_webhook_url,
    set_webhook_url,
    clear_webhook_url,
    is_slack_configured,
    send_to_slack,
    send_test_message,
    format_slack_message,
)

__all__ = [
    # ... existing exports ...
    # Slack dispatcher
    "get_webhook_url",
    "set_webhook_url",
    "clear_webhook_url",
    "is_slack_configured",
    "send_to_slack",
    "send_test_message",
    "format_slack_message",
)

from .digest import (
    enqueue_notification,
    get_queue,
    clear_queue,
    prune_stale_entries,
    compile_digest,
    format_digest_for_slack,
    format_digest_for_inapp,
    process_all_digests,
    process_user_digest,
    should_send_digest_now,
    VALID_DELIVERY_MODES,
    VALID_DAYS,
    DEFAULT_DELIVERY_MODE,
    DEFAULT_DIGEST_TIME,
    DEFAULT_TIMEZONE,
    STALE_THRESHOLD_DAYS,
)

__all__ = [
    # ... existing exports ...
    # Digest
    "enqueue_notification",
    "get_queue",
    "clear_queue",
    "prune_stale_entries",
    "compile_digest",
    "format_digest_for_slack",
    "format_digest_for_inapp",
    "process_all_digests",
    "process_user_digest",
    "should_send_digest_now",
    "VALID_DELIVERY_MODES",
    "VALID_DAYS",
    "DEFAULT_DELIVERY_MODE",
    "DEFAULT_DIGEST_TIME",
    "DEFAULT_TIMEZONE",
    "STALE_THRESHOLD_DAYS",
)

from .staleness import (
    generate_staleness_report,
    check_node_staleness,
    classify_severity,
    compute_staleness_score,
    score_to_priority,
    severity_to_emoji,
    generate_recommendation,
    register_node,
    unregister_node,
    FRESH_THRESHOLD_DAYS,
    AGING_THRESHOLD_DAYS,
    STALE_THRESHOLD_DAYS,
    REPORT_CACHE_TTL,
)

__all__ = [
    # ... existing exports ...
    # Staleness
    "generate_staleness_report",
    "check_node_staleness",
    "classify_severity",
    "compute_staleness_score",
    "score_to_priority",
    "severity_to_emoji",
    "generate_recommendation",
    "register_node",
    "unregister_node",
    "FRESH_THRESHOLD_DAYS",
    "AGING_THRESHOLD_DAYS",
    "STALE_THRESHOLD_DAYS",
    "REPORT_CACHE_TTL",

from .events import (
    VALID_EVENT_TYPES,
    create_event,
    emit_event,
    emit_context_changed,
    emit_digest_sent,
    emit_staleness_detected,
    emit_template_applied,
    emit_discussion_created,
    emit_feedback_submitted,
)

from .webhooks import (
    create_webhook,
    get_webhook,
    list_webhooks,
    update_webhook,
    delete_webhook,
    regenerate_secret,
    get_webhooks_for_event,
    sign_payload,
    verify_signature,
    deliver_event,
    send_test_event,
    MAX_WEBHOOKS_PER_INSTALL,
)

__all__ = [
    # ... existing exports ...
    # Events
    "VALID_EVENT_TYPES",
    "create_event",
    "emit_event",
    "emit_context_changed",
    "emit_digest_sent",
    "emit_staleness_detected",
    "emit_template_applied",
    "emit_discussion_created",
    "emit_feedback_submitted",
    # Webhooks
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
