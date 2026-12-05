import os
import json
import logging
import datetime
import time
import hashlib
import re
from typing import Any, Dict, List, Optional
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# MENTION PARSING
# ==========================================
MENTION_PATTERN = re.compile(r'@([a-zA-Z0-9_:\-]+)')


def extract_mentions(content: str) -> List[str]:
    """Extracts @mentions from content. Returns list of account IDs."""
    mentions = MENTION_PATTERN.findall(content)
    # Clean up mentions (remove duplicates, empty strings)
    return list(set(m for m in mentions if m))


# ==========================================
# CREATE DISCUSSION
# ==========================================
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
    
    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(f"{issue_key}:{content}:{timestamp}".encode()).hexdigest()[:8]
    discussion_id = f"disc_{timestamp}_{content_hash}"
    
    now = datetime.datetime.utcnow().isoformat() + "Z"
    
    # Extract @mentions
    mentions = extract_mentions(content)
    
    # Determine root_id (for threading)
    if parent_id:
        # This is a reply - find the root
        parent_raw = storage.get(f"discussion_{parent_id}")
        if not parent_raw:
            raise ValueError(f"Parent discussion not found: {parent_id}")
        parent = json.loads(parent_raw)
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
    storage.set(f"discussion_{discussion_id}", json.dumps(discussion))
    
    # Update issue index
    _add_discussion_to_issue_index(issue_key, discussion_id)
    
    # If this is a reply, update parent's reply count and root's reply count
    if parent_id:
        _increment_reply_count(parent_id)
        if root_id != parent_id:
            _increment_reply_count(root_id)
    
    logger.info(f"Created discussion {discussion_id} (parent: {parent_id})")
    
    return discussion


def _add_discussion_to_issue_index(issue_key: str, discussion_id: str):
    index_key = f"collab_index_{issue_key}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else {"annotations": [], "discussions": []}
    
    if discussion_id not in index["discussions"]:
        index["discussions"].append(discussion_id)
    
    storage.set(index_key, json.dumps(index))


def _increment_reply_count(discussion_id: str):
    disc_raw = storage.get(f"discussion_{discussion_id}")
    if not disc_raw:
        return
    
    discussion = json.loads(disc_raw)
    discussion["reply_count"] = discussion.get("reply_count", 0) + 1
    discussion["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    
    storage.set(f"discussion_{discussion_id}", json.dumps(discussion))


# ==========================================
# GET DISCUSSIONS
# ==========================================
def get_discussions_for_issue(issue_key: str) -> Dict[str, Any]:
    """
    Returns all discussions for an issue, organized as a tree.
    Returns: {"threads": [...], "total_count": N}
    """
    index_key = f"collab_index_{issue_key}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return {"threads": [], "total_count": 0}
    
    index = json.loads(index_raw)
    discussion_ids = index.get("discussions", [])
    
    # Load all discussions
    all_discussions = []
    for disc_id in discussion_ids:
        disc_raw = storage.get(f"discussion_{disc_id}")
        if disc_raw:
            all_discussions.append(json.loads(disc_raw))
    
    # Build thread tree
    threads = _build_thread_tree(all_discussions)
    
    return {
        "threads": threads,
        "total_count": len(all_discussions)
    }


def _build_thread_tree(discussions: List[Dict]) -> List[Dict]:
    """
    Organizes discussions into a tree structure.
    Top-level discussions (parent_id=None) are roots.
    """
    by_id = {d["id"]: d for d in discussions}
    roots = []
    children_map = {}
    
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
    disc_raw = storage.get(f"discussion_{root_id}")
    if not disc_raw:
        return None
    
    root = json.loads(disc_raw)
    
    # Find all replies
    # We need to scan the issue's discussions to find children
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


# ==========================================
# RESOLVE DISCUSSION
# ==========================================
def resolve_discussion(
    discussion_id: str,
    user_account_id: str,
    user_display_name: str,
    resolution: Optional[str] = None
) -> Dict[str, Any]:
    """Marks a discussion as resolved."""
    disc_raw = storage.get(f"discussion_{discussion_id}")
    if not disc_raw:
        raise ValueError(f"Discussion not found: {discussion_id}")
    
    discussion = json.loads(disc_raw)
    
    # Use root_id for resolution (resolve the whole thread)
    target_id = discussion.get("root_id") or discussion_id
    target_raw = storage.get(f"discussion_{target_id}")
    if target_raw:
        discussion = json.loads(target_raw)
    
    discussion["resolved"] = True
    discussion["resolution"] = resolution
    discussion["resolved_by"] = {
        "accountId": user_account_id,
        "displayName": user_display_name
    }
    discussion["resolved_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    discussion["updated_at"] = discussion["resolved_at"]
    
    storage.set(f"discussion_{target_id}", json.dumps(discussion))
    
    return discussion


def unresolve_discussion(discussion_id: str) -> Dict[str, Any]:
    """Reopens a resolved discussion."""
    disc_raw = storage.get(f"discussion_{discussion_id}")
    if not disc_raw:
        raise ValueError(f"Discussion not found: {discussion_id}")
    
    discussion = json.loads(disc_raw)
    target_id = discussion.get("root_id") or discussion_id
    target_raw = storage.get(f"discussion_{target_id}")
    if target_raw:
        discussion = json.loads(target_raw)
    
    discussion["resolved"] = False
    discussion["resolution"] = None
    discussion["resolved_by"] = None
    discussion["resolved_at"] = None
    discussion["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    
    storage.set(f"discussion_{target_id}", json.dumps(discussion))
    
    return discussion