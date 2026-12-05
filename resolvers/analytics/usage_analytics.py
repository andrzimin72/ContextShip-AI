import os
import json
import logging
import datetime
from typing import Any, Dict, List, Optional
from collections import defaultdict
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
USAGE_ANALYTICS_CACHE_TTL = int(os.environ.get("USAGE_ANALYTICS_CACHE_TTL", "1800"))  # 30 min


# ==========================================
# TEAM MAPPING (Configurable)
# ==========================================
def get_team_for_issue(issue_key: str) -> str:
    """
    Determines which team owns an issue based on its project prefix.
    In production, this could query Jira for team metadata.
    """
    # Simple prefix-based mapping (customize for your org)
    project_to_team = {
        "ENG": "engineering",
        "SEC": "security",
        "DATA": "data-engineering",
        "PLAT": "platform",
        "FE": "frontend",
        "BE": "backend",
        "AI": "ai-ml",
        "QA": "quality",
        "INFRA": "infrastructure",
        "PROD": "product"
    }
    
    prefix = issue_key.split("-")[0] if "-" in issue_key else "UNKNOWN"
    return project_to_team.get(prefix, "unknown")


# ==========================================
# DATA EXTRACTION
# ==========================================
def get_audit_events_for_period(
    start_date: str,
    end_date: str,
    event_types: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """
    Retrieves audit events within a date range.
    Dates should be in YYYY-MM-DD format.
    """
    events = []
    
    # Iterate through each day in the range
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        index_key = f"audit_index_{date_str}"
        index_raw = storage.get(index_key)
        
        if index_raw:
            try:
                index = json.loads(index_raw)
                for event_info in index.get("events", []):
                    # Filter by event type if specified
                    if event_types and event_info.get("event_type") not in event_types:
                        continue
                    
                    # Fetch full event
                    event_key = f"audit_{date_str}_{event_info['event_id']}"
                    event_raw = storage.get(event_key)
                    if event_raw:
                        events.append(json.loads(event_raw))
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse audit index for {date_str}: {e}")
        
        current += datetime.timedelta(days=1)
    
    return events


def get_metrics_summaries_for_period(start_date: str, end_date: str) -> List[Dict]:
    """Retrieves metrics summaries for a date range."""
    summaries = []
    
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        # Look for metrics summary keys
        # In production, maintain a date index for faster lookup
        index_key = f"metrics_date_index_{date_str}"
        index_raw = storage.get(index_key)
        
        if index_raw:
            try:
                stream_ids = json.loads(index_raw)
                for stream_id in stream_ids:
                    summary_key = f"metrics_summary_{date_str}_{stream_id}"
                    summary_raw = storage.get(summary_key)
                    if summary_raw:
                        summaries.append(json.loads(summary_raw))
            except json.JSONDecodeError:
                pass
        
        current += datetime.timedelta(days=1)
    
    return summaries


# ==========================================
# USAGE ANALYTICS COMPUTATION
# ==========================================
def compute_usage_analytics(
    start_date: str,
    end_date: str
) -> Dict[str, Any]:
    """
    Computes comprehensive usage analytics for a date range.
    
    Returns:
        {
            "period": {"start": "...", "end": "..."},
            "summary": {...},
            "by_team": {...},
            "by_user": {...},
            "by_feature": {...},
            "daily_trend": [...],
            "top_issues": [...]
        }
    """
    logger.info(f"Computing usage analytics for {start_date} to {end_date}")
    
    # Fetch all relevant events
    request_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_received", "request_completed", "request_failed"]
    )
    
    feedback_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["feedback_submitted"]
    )
    
    pii_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["pii_detected", "pii_redacted"]
    )
    
    action_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["action_executed", "action_skipped", "action_decided"]
    )
    
    vision_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["vision_analysis"]
    )
    
    # ==========================================
    # SUMMARY METRICS
    # ==========================================
    total_requests = len([e for e in request_events if e.get("event_type") == "request_received"])
    completed_requests = len([e for e in request_events if e.get("event_type") == "request_completed"])
    failed_requests = len([e for e in request_events if e.get("event_type") == "request_failed"])
    
    # Unique actors
    unique_actors = set()
    for event in request_events:
        actor = event.get("actor")
        if actor and actor != "system":
            unique_actors.add(actor)
    
    # Unique issues
    unique_issues = set()
    for event in request_events:
        resource = event.get("resource")
        if resource:
            unique_issues.add(resource)
    
    # ==========================================
    # TEAM BREAKDOWN
    # ==========================================
    team_stats = defaultdict(lambda: {
        "requests": 0,
        "unique_users": set(),
        "unique_issues": set(),
        "actions_executed": 0,
        "feedback_count": 0,
        "positive_feedback": 0,
        "vision_used": 0,
        "pii_findings": 0
    })
    
    # Process request events by team
    for event in request_events:
        if event.get("event_type") != "request_completed":
            continue
        
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        actor = event.get("actor", "unknown")
        details = event.get("details", {})
        
        team_stats[team]["requests"] += 1
        team_stats[team]["unique_users"].add(actor)
        team_stats[team]["unique_issues"].add(issue_key)
        
        if details.get("action_executed"):
            team_stats[team]["actions_executed"] += 1
        if details.get("total_pii_findings", 0) > 0:
            team_stats[team]["pii_findings"] += details.get("total_pii_findings", 0)
    
    # Process feedback events
    for event in feedback_events:
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        details = event.get("details", {})
        
        team_stats[team]["feedback_count"] += 1
        if details.get("rating") == "up":
            team_stats[team]["positive_feedback"] += 1
    
    # Process vision events
    for event in vision_events:
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        details = event.get("details", {})
        
        if details.get("images_analyzed", 0) > 0:
            team_stats[team]["vision_used"] += 1
    
    # Convert sets to counts for JSON serialization
    team_breakdown = {}
    for team, stats in team_stats.items():
        feedback_count = stats["feedback_count"]
        positive = stats["positive_feedback"]
        satisfaction_rate = (positive / feedback_count) if feedback_count > 0 else None
        
        team_breakdown[team] = {
            "requests": stats["requests"],
            "unique_users": len(stats["unique_users"]),
            "unique_issues": len(stats["unique_issues"]),
            "actions_executed": stats["actions_executed"],
            "feedback_count": feedback_count,
            "positive_feedback": positive,
            "satisfaction_rate": round(satisfaction_rate, 3) if satisfaction_rate is not None else None,
            "vision_used": stats["vision_used"],
            "pii_findings": stats["pii_findings"]
        }
    
    # ==========================================
    # FEATURE ADOPTION
    # ==========================================
    feature_adoption = {
        "vision_analysis": {
            "usage_count": len(vision_events),
            "adoption_rate": round(len(vision_events) / max(total_requests, 1), 3)
        },
        "automated_actions": {
            "decided": len([e for e in action_events if e.get("event_type") == "action_decided"]),
            "executed": len([e for e in action_events if e.get("event_type") == "action_executed"]),
            "skipped": len([e for e in action_events if e.get("event_type") == "action_skipped"]),
            "execution_rate": round(
                len([e for e in action_events if e.get("event_type") == "action_executed"]) /
                max(len([e for e in action_events if e.get("event_type") == "action_decided"]), 1),
                3
            )
        },
        "feedback_loop": {
            "feedback_count": len(feedback_events),
            "feedback_rate": round(len(feedback_events) / max(total_requests, 1), 3),
            "positive_rate": round(
                len([e for e in feedback_events if e.get("details", {}).get("rating") == "up"]) /
                max(len(feedback_events), 1),
                3
            )
        },
        "pii_detection": {
            "events_count": len(pii_events),
            "detection_rate": round(len(pii_events) / max(total_requests, 1), 3)
        }
    }
    
    # ==========================================
    # DAILY TREND
    # ==========================================
    daily_trend = []
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        
        day_requests = len([
            e for e in request_events
            if e.get("timestamp", "").startswith(date_str)
            and e.get("event_type") == "request_completed"
        ])
        
        day_feedback = len([
            e for e in feedback_events
            if e.get("timestamp", "").startswith(date_str)
        ])
        
        day_positive = len([
            e for e in feedback_events
            if e.get("timestamp", "").startswith(date_str)
            and e.get("details", {}).get("rating") == "up"
        ])
        
        daily_trend.append({
            "date": date_str,
            "requests": day_requests,
            "feedback": day_feedback,
            "positive_feedback": day_positive
        })
        
        current += datetime.timedelta(days=1)
    
    # ==========================================
    # TOP ISSUES (Most requested context)
    # ==========================================
    issue_counts = defaultdict(int)
    for event in request_events:
        if event.get("event_type") == "request_completed":
            issue_counts[event.get("resource", "")] += 1
    
    top_issues = sorted(
        [{"issue_key": k, "request_count": v} for k, v in issue_counts.items()],
        key=lambda x: x["request_count"],
        reverse=True
    )[:10]
    
    # ==========================================
    # FINAL RESULT
    # ==========================================
    return {
        "period": {"start": start_date, "end": end_date},
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "summary": {
            "total_requests": total_requests,
            "completed_requests": completed_requests,
            "failed_requests": failed_requests,
            "success_rate": round(completed_requests / max(total_requests, 1), 3),
            "unique_users": len(unique_actors),
            "unique_issues": len(unique_issues),
            "teams_engaged": len(team_breakdown)
        },
        "by_team": team_breakdown,
        "by_feature": feature_adoption,
        "daily_trend": daily_trend,
        "top_issues": top_issues
    }


# ==========================================
# CACHE LAYER
# ==========================================
def get_usage_analytics_cached(start_date: str, end_date: str) -> Dict[str, Any]:
    """Returns usage analytics with caching."""
    cache_key = f"analytics_usage_{start_date}_{end_date}"
    cached = storage.get(cache_key)
    
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            pass
    
    result = compute_usage_analytics(start_date, end_date)
    storage.set(cache_key, json.dumps(result), ttl=USAGE_ANALYTICS_CACHE_TTL)
    
    return result