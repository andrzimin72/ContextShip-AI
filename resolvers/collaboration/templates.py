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
# CONSTANTS
# ==========================================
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

VARIABLE_PATTERN = re.compile(r'\{\{([a-zA-Z0-9_]+)\}\}')
MAX_TEMPLATE_NAME_LENGTH = 100
MAX_TEMPLATE_CONTENT_LENGTH = 10000
MAX_TAGS = 10


# ==========================================
# VARIABLE EXTRACTION
# ==========================================
def extract_variables(content: str) -> List[str]:
    """Extracts {{variable}} placeholders from template content."""
    matches = VARIABLE_PATTERN.findall(content)
    return sorted(set(matches))


def render_template(content: str, variables: Dict[str, str]) -> str:
    """
    Renders a template by replacing {{variables}} with provided values.
    Unfilled variables remain as-is.
    """
    result = content
    for key, value in variables.items():
        placeholder = f"{{{{{key}}}}}"
        result = result.replace(placeholder, str(value))
    return result


# ==========================================
# CREATE TEMPLATE
# ==========================================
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
    
    # Generate ID
    timestamp = int(time.time() * 1000)
    content_hash = hashlib.sha256(f"{name}:{timestamp}".encode()).hexdigest()[:8]
    template_id = f"tmpl_{timestamp}_{content_hash}"
    
    now = datetime.datetime.utcnow().isoformat() + "Z"
    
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
    storage.set(f"template_{template_id}", json.dumps(template))
    
    # Add to global index
    _add_to_global_index(template_id)
    
    # Add to category index
    _add_to_category_index(category, template_id)
    
    # Add to tag indexes
    for tag in normalized_tags:
        _add_to_tag_index(tag, template_id)
    
    # Add to author index
    _add_to_author_index(author_account_id, template_id)
    
    logger.info(f"Created template {template_id}: {name}")
    
    return template


def _add_to_global_index(template_id: str):
    index_key = "templates_global_index"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if template_id not in index:
        index.append(template_id)
        storage.set(index_key, json.dumps(index))


def _add_to_category_index(category: str, template_id: str):
    index_key = f"templates_category_{category}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if template_id not in index:
        index.append(template_id)
        storage.set(index_key, json.dumps(index))


def _add_to_tag_index(tag: str, template_id: str):
    index_key = f"templates_tag_{tag}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if template_id not in index:
        index.append(template_id)
        storage.set(index_key, json.dumps(index))


def _add_to_author_index(account_id: str, template_id: str):
    index_key = f"templates_author_{account_id}"
    index_raw = storage.get(index_key)
    index = json.loads(index_raw) if index_raw else []
    
    if template_id not in index:
        index.append(template_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# GET TEMPLATES
# ==========================================
def get_template(template_id: str) -> Optional[Dict[str, Any]]:
    """Returns a single template by ID."""
    raw = storage.get(f"template_{template_id}")
    if not raw:
        return None
    return json.loads(raw)


def list_templates(
    category: Optional[str] = None,
    tag: Optional[str] = None,
    author_id: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "rating",  # "rating" | "usage" | "recent" | "name"
    limit: int = 50,
    offset: int = 0
) -> Dict[str, Any]:
    """
    Lists templates with filtering, searching, and sorting.
    """
    # Determine which index to use
    if category:
        index_key = f"templates_category_{category}"
    elif tag:
        index_key = f"templates_tag_{tag.lower()}"
    elif author_id:
        index_key = f"templates_author_{author_id}"
    else:
        index_key = "templates_global_index"
    
    index_raw = storage.get(index_key)
    if not index_raw:
        return {"templates": [], "total": 0}
    
    template_ids = json.loads(index_raw)
    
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


# ==========================================
# UPDATE TEMPLATE (creates new version)
# ==========================================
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
    """
    Updates a template. Only the author can update.
    If content changes, creates a new version.
    """
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    # Only author can update
    if template["author"]["accountId"] != user_account_id:
        raise PermissionError("Only the template author can update it")
    
    now = datetime.datetime.utcnow().isoformat() + "Z"
    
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
            _remove_from_category_index(old_category, template_id)
            _add_to_category_index(category, template_id)
        template["category"] = category
    
    if tags is not None:
        if len(tags) > MAX_TAGS:
            raise ValueError(f"Cannot have more than {MAX_TAGS} tags")
        # Update tag indexes
        old_tags = set(template.get("tags", []))
        new_tags = sorted(set(tag.strip().lower() for tag in tags if tag and tag.strip()))
        new_tags_set = set(new_tags)
        
        for removed_tag in old_tags - new_tags_set:
            _remove_from_tag_index(removed_tag, template_id)
        for added_tag in new_tags_set - old_tags:
            _add_to_tag_index(added_tag, template_id)
        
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
    storage.set(f"template_{template_id}", json.dumps(template))
    
    logger.info(f"Updated template {template_id} to version {template['version']}")
    
    return template


def _remove_from_category_index(category: str, template_id: str):
    index_key = f"templates_category_{category}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    index = json.loads(index_raw)
    if template_id in index:
        index.remove(template_id)
        storage.set(index_key, json.dumps(index))


def _remove_from_tag_index(tag: str, template_id: str):
    index_key = f"templates_tag_{tag}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    index = json.loads(index_raw)
    if template_id in index:
        index.remove(template_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# DELETE TEMPLATE
# ==========================================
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
    _remove_from_global_index(template_id)
    _remove_from_category_index(template["category"], template_id)
    for tag in template.get("tags", []):
        _remove_from_tag_index(tag, template_id)
    _remove_from_author_index(template["author"]["accountId"], template_id)
    
    logger.info(f"Deleted template {template_id}")
    return True


def _remove_from_global_index(template_id: str):
    index_key = "templates_global_index"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    index = json.loads(index_raw)
    if template_id in index:
        index.remove(template_id)
        storage.set(index_key, json.dumps(index))


def _remove_from_author_index(account_id: str, template_id: str):
    index_key = f"templates_author_{account_id}"
    index_raw = storage.get(index_key)
    if not index_raw:
        return
    index = json.loads(index_raw)
    if template_id in index:
        index.remove(template_id)
        storage.set(index_key, json.dumps(index))


# ==========================================
# RATING
# ==========================================
def rate_template(
    template_id: str,
    user_account_id: str,
    rating: int  # 1-5
) -> Dict[str, Any]:
    """
    Rates a template (1-5 stars).
    Each user can only rate once (their latest rating counts).
    """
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
    
    template["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    storage.set(f"template_{template_id}", json.dumps(template))
    
    return template


def get_user_rating(template_id: str, user_account_id: str) -> Optional[int]:
    """Returns the user's rating for a template, or None if not rated."""
    rating_key = f"template_rating_{template_id}_{user_account_id}"
    raw = storage.get(rating_key)
    if raw:
        return int(raw)
    return None


# ==========================================
# USAGE TRACKING
# ==========================================
def record_template_usage(template_id: str) -> Dict[str, Any]:
    """Increments the usage count for a template."""
    template = get_template(template_id)
    if not template:
        raise ValueError(f"Template not found: {template_id}")
    
    template["usage_count"] = template.get("usage_count", 0) + 1
    template["updated_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    storage.set(f"template_{template_id}", json.dumps(template))
    
    return template


# ==========================================
# VERSION HISTORY
# ==========================================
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


# ==========================================
# CATEGORIES
# ==========================================
def get_categories() -> List[Dict[str, Any]]:
    """Returns all categories with template counts."""
    categories = []
    for category in VALID_CATEGORIES:
        index_key = f"templates_category_{category}"
        index_raw = storage.get(index_key)
        count = len(json.loads(index_raw)) if index_raw else 0
        categories.append({
            "name": category,
            "count": count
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