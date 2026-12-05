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
# VALID TARGET TYPES
# ==========================================
VALID_TARGET_TYPES = {
    "summary",           # The AI summary itself
    "context_node",      # A specific retrieved context node
    "visual_evidence",   # A diagram/screenshot analysis
    "action"             # An automated action decision
}


# ==========================================
# CREATE ANNOTATION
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
    """
    Creates a new annotation on an AI output or context node.
    """
    if target_type not in VALID_TARGET_TYPES:
        raise ValueError(f"Invalid target_type: {target_type}. Must be one of {VALID_TARGET_TYPES}")
    
    if not content or not content.strip():
        raise ValueError("Annotation content cannot be empty")
    
    if len(content) > 2000:
        raise ValueError("Annotation content cannot exceed 2000 characters")
    
    # Generate unique ID
    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(f"{issue_key}:{target_id}:{timestamp}".encode()).hexdigest()[:8]
    annotation_id = f"ann_{timestamp}_{content_hash}"
    
    now = datetime.datetime.utcnow().isoformat() + "Z"
    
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
    storage.set(f"annotation_{annotation_id}", json.dumps(annotation))
    
    # Update the issue-level index
    _add_to_issue_index(issue_key, annotation_id, "annotation")
    
    # Update the target-specific index
    _add_to_target_index(target_id, annotation_id)
    
    logger.info(f"Created annotation {annotation_id} on {target_type}:{target_id}")
    
    return annotation


def _add_to_issue_index(issue_key: str, entity_id: str, entity_type: str):
    """Adds an entity ID to the issue-level index."""
    index_key = f"collab_index_{issue_key}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else {"annotations": [], "discussions": []}
    
    if entity_type == "annotation":
        if entity_id not in index["annotations"]:
            index["annotations"].append(entity_id)
    elif entity_type == "discussion":
        if entity_id not in index["discussions"]:
            index["discussions"].append(entity_id)
    
    storage.set(index_key, json.dumps(index))


def _add_to_target_index(target_id: str, annotation_id: str):
    """Adds an annotation to the target-specific index."""
    index_key = f"target_annotations_{target_id}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if annotation_id not in index:
        index.append(annotation_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# GET ANNOTATIONS
# ==========================================
def get_annotations_for_issue(issue_key: str) -> List[Dict[str, Any]]:
    """Returns all annotations for an issue, sorted by creation time."""
    index_key = f"collab_index_{issue_key}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return []
    
    index = json.loads(index_raw)
    annotation_ids = index.get("annotations", [])
    
    annotations = []
    for ann_id in annotation_ids:
        ann_raw = storage.get(f"annotation_{ann_id}")
        if ann_raw:
            annotations.append(json.loads(ann_raw))
    
    # Sort by creation time (newest first)
    annotations.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    
    return annotations


def get_annotations_for_target(target_id: str) -> List[Dict[str, Any]]:
    """Returns all annotations for a specific target (node, summary, etc.)."""
    index_key = f"target_annotations_{target_id}"
    index_raw = storage.get(index_key)
    
    if not index_raw:
        return []
    
    annotation_ids = json.loads(index_raw)
    
    annotations = []
    for ann_id in annotation_ids:
        ann_raw = storage.get(f"annotation_{ann_id}")
        if ann_raw:
            annotations.append(json.loads(ann_raw))
    
    annotations.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return annotations


# ==========================================
# REACTIONS
# ==========================================
def toggle_reaction(
    annotation_id: str,
    user_account_id: str,
    emoji: str
) -> Dict[str, Any]:
    """
    Toggles a reaction (emoji) on an annotation.
    Returns the updated annotation.
    """
    ann_raw = storage.get(f"annotation_{annotation_id}")
    if not ann_raw:
        raise ValueError(f"Annotation not found: {annotation_id}")
    
    annotation = json.loads(ann_raw)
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
    annotation["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    
    storage.set(f"annotation_{annotation_id}", json.dumps(annotation))
    
    return annotation


# ==========================================
# DELETE ANNOTATION
# ==========================================
def delete_annotation(annotation_id: str, user_account_id: str) -> bool:
    """
    Deletes an annotation. Only the author can delete their own annotations.
    """
    ann_raw = storage.get(f"annotation_{annotation_id}")
    if not ann_raw:
        return False
    
    annotation = json.loads(ann_raw)
    
    # Only author can delete
    if annotation["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the author can delete their annotation")
    
    # Remove from storage
    storage.delete(f"annotation_{annotation_id}")
    
    # Remove from indexes
    issue_key = annotation["issue_key"]
    target_id = annotation["target_id"]
    
    _remove_from_issue_index(issue_key, annotation_id, "annotation")
    _remove_from_target_index(target_id, annotation_id)
    
    return True


def _remove_from_issue_index(issue_key: str, entity_id: str, entity_type: str):
    index_key = f"collab_index_{issue_key}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    
    index = json.loads(index_raw)
    if entity_type == "annotation" and entity_id in index.get("annotations", []):
        index["annotations"].remove(entity_id)
    elif entity_type == "discussion" and entity_id in index.get("discussions", []):
        index["discussions"].remove(entity_id)
    
    storage.set(index_key, json.dumps(index))


def _remove_from_target_index(target_id: str, annotation_id: str):
    index_key = f"target_annotations_{target_id}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    
    index = json.loads(index_raw)
    if annotation_id in index:
        index.remove(annotation_id)
        storage.set(index_key, json.dumps(index))