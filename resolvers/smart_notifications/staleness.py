"""
Staleness Alerts for Smart Notifications

Proactively identifies content that hasn't been updated in a long time
but is still actively referenced by issues and users.

Key design decisions:
  - Score = days_since_update × log(1 + refs) × log(1 + users)
  - Four severity levels: fresh / aging / stale / critical
  - Report is cached for 24 hours (expensive to compute)
  - Inline warnings shown in the main panel when displaying stale content
  - Periodic Slack digest for critical items (weekly)
"""

import json
import logging
import datetime
import math
from typing import Any, Dict, List, Optional, Tuple
from forge_api import storage

logger = logging.getLogger()


# ============================================================================
# CONFIGURATION (with sensible defaults)
# ============================================================================

# Severity thresholds (in days since last update)
FRESH_THRESHOLD_DAYS = 30
AGING_THRESHOLD_DAYS = 90
STALE_THRESHOLD_DAYS = 180
# Anything > STALE_THRESHOLD_DAYS is "critical"

# Report cache TTL (24 hours)
REPORT_CACHE_TTL = 24 * 3600

# Minimum reference count to be considered (avoid noise)
MIN_REFERENCE_COUNT = 1

# Maximum items to include in the report
MAX_REPORT_ITEMS = 100


# ============================================================================
# SEVERITY CLASSIFICATION
# ============================================================================

def classify_severity(days_since_update: float) -> str:
    """Classifies staleness severity based on age alone."""
    if days_since_update < FRESH_THRESHOLD_DAYS:
        return "fresh"
    elif days_since_update < AGING_THRESHOLD_DAYS:
        return "aging"
    elif days_since_update < STALE_THRESHOLD_DAYS:
        return "stale"
    else:
        return "critical"


def severity_to_emoji(severity: str) -> str:
    """Returns an emoji for the severity level."""
    return {
        "fresh": "🟢",
        "aging": "🟡",
        "stale": "🟠",
        "critical": "🔴",
    }.get(severity, "⚪")


# ============================================================================
# STALENESS SCORING
# ============================================================================

def compute_staleness_score(
    days_since_update: float,
    reference_count: int,
    user_count: int
) -> float:
    """
    Computes a staleness score combining age, references, and users.

    Formula: days × log(1 + refs) × log(1 + users)

    Higher score = more urgent to review.

    Examples:
      - 200 days old, 1 ref, 1 user: 200 × 0.69 × 0.69 ≈ 96
      - 200 days old, 10 refs, 5 users: 200 × 2.40 × 1.79 ≈ 860
      - 200 days old, 50 refs, 20 users: 200 × 3.93 × 3.04 ≈ 2390
    """
    if days_since_update <= 0:
        return 0.0

    ref_factor = math.log(1 + reference_count)
    user_factor = math.log(1 + user_count)

    return days_since_update * ref_factor * user_factor


def score_to_priority(score: float) -> str:
    """Converts a numeric score to a priority label."""
    if score >= 1000:
        return "critical"
    elif score >= 300:
        return "high"
    elif score >= 100:
        return "medium"
    else:
        return "low"


# ============================================================================
# DATA COLLECTION
# ============================================================================

def _get_all_tracked_nodes() -> List[Dict[str, Any]]:
    """
    Returns all tracked nodes by scanning the global index.

    In production, this would be optimized with a dedicated index.
    For now, we iterate the global index.
    """
    # We need to find all node keys in storage.
    # Since we don't have a global node index, we scan the issue indexes
    # and collect unique node IDs.

    # Alternative: maintain a global node index. For now, let's use
    # the issue indexes.

    # First, find all issue keys by scanning for collab_index_* keys
    # This is a limitation of the current storage design.
    # In production, maintain a "smart_notif_all_nodes" index.

    # For now, return empty list if no global index exists.
    # The caller should populate a global index as nodes are tracked.

    all_node_ids_raw = storage.get("smart_notif_all_node_ids")
    if not all_node_ids_raw:
        return []

    try:
        node_ids = json.loads(all_node_ids_raw)
    except json.JSONDecodeError:
        return []

    nodes = []
    for node_id in node_ids:
        node_data_raw = storage.get(f"smart_notif_node_{node_id}")
        if node_data_raw:
            try:
                nodes.append(json.loads(node_data_raw))
            except json.JSONDecodeError:
                continue

    return nodes


def _compute_days_since_update(node: Dict[str, Any]) -> float:
    """Computes days since the node was last updated."""
    # Prefer last_changed_at (when we detected a content change)
    # Fall back to last_seen_at (when we last retrieved it)
    timestamp_str = node.get("last_changed_at") or node.get("last_seen_at")

    if not timestamp_str:
        # No timestamp — treat as very old
        return 365.0

    try:
        ts = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        now = datetime.datetime.now(datetime.timezone.utc)
        delta = now - ts
        return delta.total_seconds() / 86400.0
    except (ValueError, TypeError):
        return 365.0


def _count_recent_users(node: Dict[str, Any], days: int = 30) -> int:
    """
    Counts users who retrieved this node in the last N days.

    Since we don't track per-user retrieval timestamps, we use the
    total user count as a proxy. In a more sophisticated version,
    we'd track (user_id, timestamp) pairs.
    """
    users = node.get("users_who_retrieved", [])
    return len(users)


# ============================================================================
# RECOMMENDATION GENERATOR
# ============================================================================

def generate_recommendation(node: Dict[str, Any], severity: str) -> str:
    """Generates an actionable recommendation for a stale node."""
    node_type = node.get("type", "unknown")
    node_title = node.get("title", node.get("node_id", "unknown"))
    issue_keys = node.get("issue_keys", [])
    users = node.get("users_who_retrieved", [])

    if severity == "critical":
        if len(issue_keys) > 5:
            return (
                f"🚨 URGENT: This {node_type} is severely outdated and affects "
                f"{len(issue_keys)} issues. Schedule a review with the team this week."
            )
        else:
            return (
                f"🚨 URGENT: This {node_type} is severely outdated. "
                f"Contact the original author or a domain expert to verify accuracy."
            )

    elif severity == "stale":
        if users:
            # Recommend contacting recent users
            return (
                f"⚠️ This {node_type} hasn't been updated in a while. "
                f"Reach out to recent users ({', '.join(users[:2])}) to verify "
                f"if it's still accurate."
            )
        else:
            return (
                f"⚠️ This {node_type} hasn't been updated in a while. "
                f"Consider scheduling a review with the owning team."
            )

    elif severity == "aging":
        return (
            f"📋 This {node_type} is getting old. Add it to the next team "
            f"meeting's agenda for a quick accuracy check."
        )

    else:  # fresh
        return "✅ Content is recent — no action needed."


# ============================================================================
# STALENESS REPORT GENERATION
# ============================================================================

def generate_staleness_report(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Generates a comprehensive staleness report.

    Results are cached for 24 hours unless force_refresh=True.

    Returns:
    {
        "generated_at": "...",
        "summary": {
            "total_nodes": N,
            "fresh": N,
            "aging": N,
            "stale": N,
            "critical": N
        },
        "items": [
            {
                "node_id": "...",
                "title": "...",
                "type": "...",
                "url": "...",
                "days_since_update": N,
                "reference_count": N,
                "user_count": N,
                "staleness_score": N,
                "severity": "...",
                "priority": "...",
                "affected_issues": [...],
                "recommendation": "..."
            },
            ...
        ],
        "top_recommendations": [...]
    }
    """
    # Check cache first
    if not force_refresh:
        cached = storage.get("smart_notif_staleness_report")
        if cached:
            try:
                return json.loads(cached)
            except json.JSONDecodeError:
                pass

    logger.info("Generating staleness report...")

    nodes = _get_all_tracked_nodes()
    if not nodes:
        empty_report = {
            "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
            "summary": {
                "total_nodes": 0,
                "fresh": 0,
                "aging": 0,
                "stale": 0,
                "critical": 0,
            },
            "items": [],
            "top_recommendations": [],
        }
        storage.set(
            "smart_notif_staleness_report",
            json.dumps(empty_report),
            ttl=REPORT_CACHE_TTL,
        )
        return empty_report

    items = []
    counts = {"fresh": 0, "aging": 0, "stale": 0, "critical": 0}

    for node in nodes:
        # Skip nodes with no references (no one cares)
        issue_keys = node.get("issue_keys", [])
        if len(issue_keys) < MIN_REFERENCE_COUNT:
            continue

        days_since_update = _compute_days_since_update(node)
        user_count = _count_recent_users(node)
        reference_count = len(issue_keys)

        severity = classify_severity(days_since_update)
        score = compute_staleness_score(days_since_update, reference_count, user_count)
        priority = score_to_priority(score)
        recommendation = generate_recommendation(node, severity)

        counts[severity] += 1

        items.append({
            "node_id": node.get("node_id"),
            "title": node.get("title", node.get("node_id")),
            "type": node.get("type", "unknown"),
            "url": node.get("url", ""),
            "days_since_update": round(days_since_update, 1),
            "reference_count": reference_count,
            "user_count": user_count,
            "staleness_score": round(score, 1),
            "severity": severity,
            "priority": priority,
            "affected_issues": issue_keys,
            "recommendation": recommendation,
        })

    # Sort by staleness_score descending (most urgent first)
    items.sort(key=lambda x: x["staleness_score"], reverse=True)

    # Limit to top N
    items = items[:MAX_REPORT_ITEMS]

    # Build top recommendations (one per critical/stale item, max 5)
    top_recommendations = []
    for item in items:
        if item["severity"] in ("critical", "stale"):
            top_recommendations.append({
                "node_id": item["node_id"],
                "title": item["title"],
                "severity": item["severity"],
                "recommendation": item["recommendation"],
                "url": item["url"],
            })
        if len(top_recommendations) >= 5:
            break

    report = {
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "summary": {
            "total_nodes": len(nodes),
            "fresh": counts["fresh"],
            "aging": counts["aging"],
            "stale": counts["stale"],
            "critical": counts["critical"],
        },
        "items": items,
        "top_recommendations": top_recommendations,
    }

    # Cache the report
    storage.set(
        "smart_notif_staleness_report",
        json.dumps(report),
        ttl=REPORT_CACHE_TTL,
    )

    logger.info(
        f"Staleness report generated: {len(items)} items, "
        f"{counts['critical']} critical, {counts['stale']} stale"
    )

    return report


# ============================================================================
# NODE-LEVEL STALENESS CHECK
# ============================================================================

def check_node_staleness(node_id: str) -> Optional[Dict[str, Any]]:
    """
    Checks the staleness of a specific node.

    Returns None if the node isn't tracked.
    Otherwise returns a dict with staleness info.
    """
    node_data_raw = storage.get(f"smart_notif_node_{node_id}")
    if not node_data_raw:
        return None

    try:
        node = json.loads(node_data_raw)
    except json.JSONDecodeError:
        return None

    days_since_update = _compute_days_since_update(node)
    user_count = _count_recent_users(node)
    reference_count = len(node.get("issue_keys", []))
    severity = classify_severity(days_since_update)
    score = compute_staleness_score(days_since_update, reference_count, user_count)
    priority = score_to_priority(score)
    recommendation = generate_recommendation(node, severity)

    return {
        "node_id": node_id,
        "title": node.get("title", node_id),
        "type": node.get("type", "unknown"),
        "url": node.get("url", ""),
        "days_since_update": round(days_since_update, 1),
        "reference_count": reference_count,
        "user_count": user_count,
        "staleness_score": round(score, 1),
        "severity": severity,
        "priority": priority,
        "affected_issues": node.get("issue_keys", []),
        "recommendation": recommendation,
        "last_seen_at": node.get("last_seen_at"),
        "last_changed_at": node.get("last_changed_at"),
    }


# ============================================================================
# GLOBAL NODE INDEX MAINTENANCE
# ============================================================================

def register_node(node_id: str):
    """
    Adds a node ID to the global index.
    Called by referenced_nodes.record_references().
    """
    all_ids_raw = storage.get("smart_notif_all_node_ids")
    if all_ids_raw:
        try:
            all_ids = json.loads(all_ids_raw)
        except json.JSONDecodeError:
            all_ids = []
    else:
        all_ids = []

    if node_id not in all_ids:
        all_ids.append(node_id)
        storage.set("smart_notif_all_node_ids", json.dumps(all_ids))


def unregister_node(node_id: str):
    """Removes a node ID from the global index."""
    all_ids_raw = storage.get("smart_notif_all_node_ids")
    if not all_ids_raw:
        return

    try:
        all_ids = json.loads(all_ids_raw)
    except json.JSONDecodeError:
        return

    if node_id in all_ids:
        all_ids.remove(node_id)
        storage.set("smart_notif_all_node_ids", json.dumps(all_ids))


# ============================================================================
# PUBLIC API
# ============================================================================

__all__ = [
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
]