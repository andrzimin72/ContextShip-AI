"""
ContextShip Collaboration — Forge Entry Points

This module defines the handler functions that the Forge proxy
(or FastAPI wrapper) calls for each collaboration endpoint.

Each handler:
1. Extracts the current user from Forge context
2. Dispatches to the appropriate collaboration function
3. Returns a standardized { statusCode, body } response
4. Handles errors consistently with appropriate HTTP status codes
"""

import json
import logging
from forge_api import storage

from collaboration import (
    # Annotations
    create_annotation,
    get_annotations_for_issue,
    get_annotations_for_target,
    toggle_reaction,
    delete_annotation,
    # Discussions
    create_discussion,
    get_discussions_for_issue,
    resolve_discussion,
    unresolve_discussion,
    extract_mentions,
    # Notifications
    get_notifications_for_user,
    get_unread_count,
    mark_as_read,
    mark_all_as_read,
    notify_mention,
    notify_reply,
    # Templates
    create_template,
    get_template,
    list_templates,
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
)

logger = logging.getLogger()


# ==========================================
# HELPER: Extract current user from context
# ==========================================
def _get_current_user(context):
    """
    Extracts current user info from Forge context.
    
    Returns a dict with accountId, displayName, and email.
    Falls back to 'unknown' if context is unavailable.
    """
    try:
        client_context = context.get('clientContext', {}) if context else {}
        current_user = client_context.get('currentUser', {})
        return {
            "accountId": current_user.get('accountId', 'unknown'),
            "displayName": current_user.get('displayName', 'Unknown User'),
            "email": current_user.get('email', ''),
        }
    except Exception:
        return {
            "accountId": "unknown",
            "displayName": "Unknown User",
            "email": "",
        }


def _success(data):
    """Builds a standardized success response."""
    return {
        "statusCode": 200,
        "body": json.dumps({"success": True, **data}),
    }


def _error(status_code, message):
    """Builds a standardized error response."""
    return {
        "statusCode": status_code,
        "body": json.dumps({"success": False, "error": message}),
    }


# ==========================================
# ANNOTATIONS ENDPOINT
# ==========================================
def handle_annotation(event, context):
    """
    Handles annotation CRUD operations.
    
    Actions:
    - create: Create a new annotation
    - list: List annotations (by issue or target)
    - react: Toggle a reaction on an annotation
    - delete: Delete an annotation (author only)
    """
    try:
        payload = event.get('payload', {})
        action = payload.get('action')
        user = _get_current_user(context)
        
        if action == 'create':
            annotation = create_annotation(
                issue_key=payload.get('issueKey'),
                target_type=payload.get('targetType'),
                target_id=payload.get('targetId'),
                author_account_id=user['accountId'],
                author_display_name=user['displayName'],
                content=payload.get('content'),
                stream_id=payload.get('streamId'),
            )
            return _success({"annotation": annotation})
        
        elif action == 'list':
            issue_key = payload.get('issueKey')
            target_id = payload.get('targetId')
            
            if target_id:
                annotations = get_annotations_for_target(target_id)
            else:
                annotations = get_annotations_for_issue(issue_key)
            
            return _success({"annotations": annotations})
        
        elif action == 'react':
            annotation = toggle_reaction(
                annotation_id=payload.get('annotationId'),
                user_account_id=user['accountId'],
                emoji=payload.get('emoji'),
            )
            return _success({"annotation": annotation})
        
        elif action == 'delete':
            success = delete_annotation(
                annotation_id=payload.get('annotationId'),
                user_account_id=user['accountId'],
            )
            return _success({"deleted": success})
        
        return _error(400, f"Unknown action: {action}")
    
    except PermissionError as e:
        return _error(403, str(e))
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"Annotation error: {str(e)}", exc_info=True)
        return _error(500, f"Internal error: {str(e)}")


# ==========================================
# DISCUSSIONS ENDPOINT
# ==========================================
def handle_discussion(event, context):
    """
    Handles discussion CRUD operations.
    
    Actions:
    - create: Create a new discussion or reply
    - list: List all discussions for an issue (as threads)
    - resolve: Mark a discussion thread as resolved
    - unresolve: Reopen a resolved discussion
    """
    try:
        payload = event.get('payload', {})
        action = payload.get('action')
        user = _get_current_user(context)
        
        if action == 'create':
            discussion = create_discussion(
                issue_key=payload.get('issueKey'),
                author_account_id=user['accountId'],
                author_display_name=user['displayName'],
                content=payload.get('content'),
                parent_id=payload.get('parentId'),
                stream_id=payload.get('streamId'),
            )
            
            # Send notifications for @mentions
            mentions = extract_mentions(payload.get('content', ''))
            content_snippet = payload.get('content', '')[:100]
            
            for mentioned_id in mentions:
                try:
                    notify_mention(
                        mentioned_user_id=mentioned_id,
                        actor_account_id=user['accountId'],
                        actor_display_name=user['displayName'],
                        issue_key=payload.get('issueKey'),
                        discussion_id=discussion['id'],
                        content_snippet=content_snippet,
                    )
                except Exception as e:
                    logger.warning(f"Failed to notify mention {mentioned_id}: {e}")
            
            # Notify parent author of reply
            if discussion.get('parent_id'):
                parent_raw = storage.get(f"discussion_{discussion['parent_id']}")
                if parent_raw:
                    parent = json.loads(parent_raw)
                    try:
                        notify_reply(
                            parent_author_id=parent['author']['accountId'],
                            replier_account_id=user['accountId'],
                            replier_display_name=user['displayName'],
                            issue_key=payload.get('issueKey'),
                            discussion_id=discussion['id'],
                            content_snippet=content_snippet,
                        )
                    except Exception as e:
                        logger.warning(f"Failed to notify parent: {e}")
            
            return _success({"discussion": discussion})
        
        elif action == 'list':
            result = get_discussions_for_issue(payload.get('issueKey'))
            return _success(result)
        
        elif action == 'resolve':
            discussion = resolve_discussion(
                discussion_id=payload.get('discussionId'),
                user_account_id=user['accountId'],
                user_display_name=user['displayName'],
                resolution=payload.get('resolution'),
            )
            return _success({"discussion": discussion})
        
        elif action == 'unresolve':
            discussion = unresolve_discussion(payload.get('discussionId'))
            return _success({"discussion": discussion})
        
        return _error(400, f"Unknown action: {action}")
    
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"Discussion error: {str(e)}", exc_info=True)
        return _error(500, f"Internal error: {str(e)}")


# ==========================================
# NOTIFICATIONS ENDPOINT
# ==========================================
def handle_notifications(event, context):
    """
    Handles notification operations.
    
    Actions:
    - list: List notifications for the current user
    - markRead: Mark a single notification as read
    - markAllRead: Mark all notifications as read
    - unreadCount: Get the count of unread notifications
    """
    try:
        payload = event.get('payload', {})
        action = payload.get('action')
        user = _get_current_user(context)
        
        if action == 'list':
            unread_only = payload.get('unreadOnly', False)
            limit = payload.get('limit', 50)
            notifications = get_notifications_for_user(
                user_id=user['accountId'],
                unread_only=unread_only,
                limit=limit,
            )
            unread_count = get_unread_count(user['accountId'])
            
            return _success({
                "notifications": notifications,
                "unreadCount": unread_count,
            })
        
        elif action == 'markRead':
            success = mark_as_read(
                notification_id=payload.get('notificationId'),
                user_id=user['accountId'],
            )
            return _success({"marked": success})
        
        elif action == 'markAllRead':
            count = mark_all_as_read(user['accountId'])
            return _success({"markedCount": count})
        
        elif action == 'unreadCount':
            count = get_unread_count(user['accountId'])
            return _success({"unreadCount": count})
        
        return _error(400, f"Unknown action: {action}")
    
    except Exception as e:
        logger.error(f"Notification error: {str(e)}", exc_info=True)
        return _error(500, f"Internal error: {str(e)}")


# ==========================================
# TEMPLATES ENDPOINT
# ==========================================
def handle_templates(event, context):
    """
    Handles template CRUD and operations.
    
    Actions:
    - list: List templates with filters, search, and sorting
    - get: Get a single template (includes user's rating)
    - create: Create a new template
    - update: Update a template (creates new version if content changes)
    - delete: Delete a template (author only)
    - rate: Rate a template (1-5 stars)
    - use: Record a template usage
    - render: Render a template with provided variables
    - version: Get a specific version of a template
    - rollback: Rollback a template to a previous version
    - categories: Get all categories with template counts
    - popularTags: Get the most popular tags
    """
    try:
        payload = event.get('payload', {})
        action = payload.get('action')
        user = _get_current_user(context)
        
        # ==========================================
        # LIST TEMPLATES
        # ==========================================
        if action == 'list':
            result = list_templates(
                category=payload.get('category'),
                tag=payload.get('tag'),
                author_id=payload.get('authorId'),
                search=payload.get('search'),
                sort_by=payload.get('sortBy', 'rating'),
                limit=payload.get('limit', 50),
                offset=payload.get('offset', 0),
            )
            return _success(result)
        
        # ==========================================
        # GET SINGLE TEMPLATE
        # ==========================================
        elif action == 'get':
            template = get_template(payload.get('templateId'))
            if not template:
                return _error(404, "Template not found")
            
            # Include user's rating if available
            user_rating = get_user_rating(
                payload.get('templateId'),
                user['accountId'],
            )
            template['user_rating'] = user_rating
            
            return _success({"template": template})
        
        # ==========================================
        # CREATE TEMPLATE
        # ==========================================
        elif action == 'create':
            template = create_template(
                name=payload.get('name'),
                description=payload.get('description', ''),
                content=payload.get('content'),
                category=payload.get('category'),
                tags=payload.get('tags', []),
                visibility=payload.get('visibility', 'team'),
                author_account_id=user['accountId'],
                author_display_name=user['displayName'],
            )
            return _success({"template": template})
        
        # ==========================================
        # UPDATE TEMPLATE
        # ==========================================
        elif action == 'update':
            template = update_template(
                template_id=payload.get('templateId'),
                user_account_id=user['accountId'],
                user_display_name=user['displayName'],
                name=payload.get('name'),
                description=payload.get('description'),
                content=payload.get('content'),
                category=payload.get('category'),
                tags=payload.get('tags'),
                change_note=payload.get('changeNote'),
            )
            return _success({"template": template})
        
        # ==========================================
        # DELETE TEMPLATE
        # ==========================================
        elif action == 'delete':
            success = delete_template(
                template_id=payload.get('templateId'),
                user_account_id=user['accountId'],
            )
            return _success({"deleted": success})
        
        # ==========================================
        # RATE TEMPLATE
        # ==========================================
        elif action == 'rate':
            template = rate_template(
                template_id=payload.get('templateId'),
                user_account_id=user['accountId'],
                rating=payload.get('rating'),
            )
            return _success({"template": template})
        
        # ==========================================
        # RECORD USAGE
        # ==========================================
        elif action == 'use':
            template = record_template_usage(payload.get('templateId'))
            return _success({"template": template})
        
        # ==========================================
        # RENDER TEMPLATE
        # ==========================================
        elif action == 'render':
            template = get_template(payload.get('templateId'))
            if not template:
                return _error(404, "Template not found")
            
            variables = payload.get('variables', {})
            rendered = render_template(template['content'], variables)
            
            return _success({
                "rendered": rendered,
                "template": template,
            })
        
        # ==========================================
        # GET SPECIFIC VERSION
        # ==========================================
        elif action == 'version':
            version = get_template_version(
                payload.get('templateId'),
                payload.get('versionNumber'),
            )
            if not version:
                return _error(404, "Version not found")
            return _success({"version": version})
        
        # ==========================================
        # ROLLBACK TEMPLATE
        # ==========================================
        elif action == 'rollback':
            template = rollback_template(
                template_id=payload.get('templateId'),
                target_version=payload.get('targetVersion'),
                user_account_id=user['accountId'],
                user_display_name=user['displayName'],
            )
            return _success({"template": template})
        
        # ==========================================
        # GET CATEGORIES
        # ==========================================
        elif action == 'categories':
            categories = get_categories()
            return _success({"categories": categories})
        
        # ==========================================
        # GET POPULAR TAGS
        # ==========================================
        elif action == 'popularTags':
            tags = get_popular_tags(limit=payload.get('limit', 20))
            return _success({"tags": tags})
        
        return _error(400, f"Unknown action: {action}")
    
    except PermissionError as e:
        return _error(403, str(e))
    except ValueError as e:
        return _error(400, str(e))
    except Exception as e:
        logger.error(f"Template error: {str(e)}", exc_info=True)
        return _error(500, f"Internal error: {str(e)}")