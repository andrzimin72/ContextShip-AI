"""
Referenced Nodes Index

Maintains bidirectional mappings:
  - issue_key → [node_ids] it depends on
  - node_id → {issue_keys, users_who_retrieved, last_content_hash, last_seen}

Populated automatically by the main pipeline after each retrieval.
Consumed by the change detector to know who to notify when content changes.
"""

import json
import logging
import datetime
import hashlib
from typing import Any, Dict, List, Optional, Set
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# HELPERS
# ==========================================

def _content_hash(content: str) -> str:
    """Generate a stable hash of content for change detection."""
    if not content:
        return ""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def _now_iso() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


def _get_json(key: str, default=None):
    raw = storage.get(key)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.error(f"Failed to parse JSON for key: {key}")
        return default


def _set_json(key: str, value: Any):
    storage.set(key, json.dumps(value))


# ==========================================
# RECORD REFERENCES
# ==========================================

def record_references(
    issue_key: str,
    nodes: List[Dict[str, Any]],
    user_account_id: str
) -> int:
    """
    Records that `issue_key` depends on the given nodes, and that
    `user_account_id` retrieved this context.
    
    Called by the main pipeline after each successful retrieval.
    
    Returns the number of node references updated.
    """
    if not issue_key or not nodes:
        return 0
    
    # Update issue → nodes index
    issue_key_nodes = f"smart_notif_issue_nodes_{issue_key}"
    current_node_ids = _get_json(issue_key_nodes, [])
    new_node_ids = set(current_node_ids)
    
    for node in nodes:
        node_id = node.get("id")
        if not node_id:
            continue
        new_node_ids.add(node_id)
    
    _set_json(issue_key_nodes, list(new_node_ids))
    
    # Update each node's reverse index
    count = 0
    for node in nodes:
        node_id = node.get("id")
        if not node_id:
            continue
        
        node_key = f"smart_notif_node_{node_id}"
        node_data = _get_json(node_key, {
            "node_id": node_id,
            "title": node.get("title", ""),
            "type": node.get("type", "unknown"),
            "url": node.get("url", ""),
            "issue_keys": [],
            "users_who_retrieved": [],
            "last_content_hash": "",
            "last_seen_at": None,
            "last_changed_at": None,
        })
        
        # Add issue to the node's issue list (dedupe)
        if issue_key not in node_data["issue_keys"]:
            node_data["issue_keys"].append(issue_key)
        
        # Add user to the node's user list (dedupe, keep last 50)
        if user_account_id not in node_data["users_who_retrieved"]:
            node_data["users_who_retrieved"].append(user_account_id)
            node_data["users_who_retrieved"] = node_data["users_who_retrieved"][-50:]
        
        # Update content hash (for change detection)
        content = node.get("content", "")
        new_hash = _content_hash(content)
        if new_hash and new_hash != node_data.get("last_content_hash"):
            if node_data.get("last_content_hash"):
                # This is a real change, not first-seen
                node_data["last_changed_at"] = _now_iso()
            node_data["last_content_hash"] = new_hash
        
        node_data["last_seen_at"] = _now_iso()
        if node.get("title"):
            node_data["title"] = node["title"]
        if node.get("type"):
            node_data["type"] = node["type"]
        if node.get("url"):
            node_data["url"] = node["url"]
        
        _set_json(node_key, node_data)
        # 🆕 Register this node in the global index (for staleness scanning)
        from .staleness import register_node
        register_node(node_id)

        count += 1
    
    logger.info(
        f"Recorded {count} node references for issue {issue_key} "
        f"by user {user_account_id}"
    )
    return count


# ==========================================
# QUERIES
# ==========================================

def get_nodes_for_issue(issue_key: str) -> List[Dict[str, Any]]:
    """Returns all nodes that an issue depends on, with metadata."""
    node_ids = _get_json(f"smart_notif_issue_nodes_{issue_key}", [])
    
    nodes = []
    for node_id in node_ids:
        node_data = _get_json(f"smart_notif_node_{node_id}")
        if node_data:
            nodes.append(node_data)
    
    return nodes


def get_issues_for_node(node_id: str) -> List[str]:
    """Returns all issue keys that depend on this node."""
    node_data = _get_json(f"smart_notif_node_{node_id}")
    if not node_data:
        return []
    return node_data.get("issue_keys", [])


def get_node_data(node_id: str) -> Optional[Dict[str, Any]]:
    """Returns full metadata for a node."""
    return _get_json(f"smart_notif_node_{node_id}")


def get_users_who_retrieved_node(node_id: str) -> List[str]:
    """Returns user account IDs who retrieved this node."""
    node_data = _get_json(f"smart_notif_node_{node_id}")
    if not node_data:
        return []
    return node_data.get("users_who_retrieved", [])


def get_issues_for_user(user_account_id: str) -> List[str]:
    """
    Returns all issue keys this user has retrieved context for.
    Scans the global index (expensive but accurate).
    """
    # We maintain a reverse index: user → issues
    user_key = f"smart_notif_user_issues_{user_account_id}"
    return _get_json(user_key, [])


def record_user_issue(user_account_id: str, issue_key: str):
    """Records that a user retrieved context for an issue."""
    user_key = f"smart_notif_user_issues_{user_account_id}"
    issues = _get_json(user_key, [])
    if issue_key not in issues:
        issues.append(issue_key)
        # Keep last 100
        issues = issues[-100:]
        _set_json(user_key, issues)


# ==========================================
# CLEANUP
# ==========================================

def cleanup_stale_references(max_age_days: int = 90) -> int:
    """
    Removes references to nodes not seen in max_age_days.
    Returns the number of nodes cleaned up.
    """
    # This would require iterating all node keys — expensive.
    # For now, return 0. In production, run this as a weekly job
    # by maintaining a "last cleanup" timestamp and scanning incrementally.
    logger.info(f"Cleanup requested (max_age_days={max_age_days}) — not yet implemented")
    return 0
