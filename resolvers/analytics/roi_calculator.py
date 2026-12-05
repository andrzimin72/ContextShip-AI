import os
import json
import logging
import datetime
from typing import Any, Dict, List
from forge_api import storage

from .usage_analytics import get_audit_events_for_period, get_team_for_issue
from .cost_analytics import compute_cost_analytics, estimate_request_cost

logger = logging.getLogger()


# ==========================================
# CONFIG (Business assumptions - customizable)
# ==========================================
AVG_DEVELOPER_HOURLY_RATE_USD = float(
    os.environ.get("AVG_DEVELOPER_HOURLY_RATE_USD", "75.0")
)

# Time estimates (in minutes)
TIME_WASTED_POOR_RETRIEVAL_MIN = float(
    os.environ.get("TIME_WASTED_POOR_RETRIEVAL_MIN", "15.0")
)
TIME_SAVED_GOOD_RETRIEVAL_MIN = float(
    os.environ.get("TIME_SAVED_GOOD_RETRIEVAL_MIN", "5.0")
)
TIME_SAVED_WITH_CONTEXTSHIP_MIN = float(
    os.environ.get("TIME_SAVED_WITH_CONTEXTSHIP_MIN", "10.0")
)

# Quality thresholds
HIGH_QUALITY_THRESHOLD = float(os.environ.get("HIGH_QUALITY_THRESHOLD", "0.7"))
MEDIUM_QUALITY_THRESHOLD = float(os.environ.get("MEDIUM_QUALITY_THRESHOLD", "0.4"))


# ==========================================
# TIME SAVED ESTIMATION
# ==========================================
def estimate_time_saved_per_request(
    retrieval_quality: float,
    has_visual_context: bool = False,
    action_executed: bool = False
) -> float:
    """
    Estimates minutes saved per request based on quality.
    
    Logic:
    - Without ContextShip: developer spends 15-30 min finding context manually
    - With ContextShip (poor quality): saves ~5 min
    - With ContextShip (medium quality): saves ~10 min
    - With ContextShip (high quality): saves ~15 min
    - With visual context: +3 min bonus
    - With automated action: +5 min bonus
    """
    baseline_manual_time = 20.0  # minutes spent finding context manually
    
    if retrieval_quality >= HIGH_QUALITY_THRESHOLD:
        contextship_time = 5.0  # Quick glance, everything is there
    elif retrieval_quality >= MEDIUM_QUALITY_THRESHOLD:
        contextship_time = 10.0  # Some manual verification needed
    else:
        contextship_time = 15.0  # Poor retrieval, still some manual work
    
    time_saved = baseline_manual_time - contextship_time
    
    # Bonuses
    if has_visual_context:
        time_saved += 3.0  # Diagrams save interpretation time
    if action_executed:
        time_saved += 5.0  # Automated action saves follow-up work
    
    return max(time_saved, 0.0)  # Never negative


def convert_minutes_to_usd(minutes: float) -> float:
    """Converts minutes of developer time to USD."""
    hours = minutes / 60.0
    return hours * AVG_DEVELOPER_HOURLY_RATE_USD


# ==========================================
# ROI CALCULATION
# ==========================================
def calculate_roi(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Calculates the ROI of using ContextShip.
    
    ROI = (Value Generated - Cost) / Cost * 100
    
    Value Generated = Time saved × Developer hourly rate
    Cost = AI API costs + Infrastructure
    """
    logger.info(f"Calculating ROI for {start_date} to {end_date}")
    
    # Get cost analytics
    cost_data = compute_cost_analytics(start_date, end_date)
    total_ai_cost = cost_data["summary"]["total_cost_usd"]
    
    # Get completed requests with quality info
    completed_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_completed"]
    )
    
    # Get search events for quality scores
    search_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["hybrid_search"]
    )
    
    # Build a map of stream_id -> quality score
    quality_by_stream = {}
    for event in search_events:
        stream_id = event.get("details", {}).get("stream_id") or event.get("resource")
        if stream_id:
            quality_by_stream[stream_id] = event.get("details", {}).get("avg_hybrid_score", 0.5)
    
    # Calculate time saved per request
    total_minutes_saved = 0.0
    team_minutes_saved = {}
    quality_distribution = {"high": 0, "medium": 0, "low": 0}
    
    for event in completed_events:
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        details = event.get("details", {})
        
        # Estimate retrieval quality (use average if not available)
        stream_id = details.get("stream_id")
        quality = quality_by_stream.get(stream_id, 0.5)
        
        # Categorize quality
        if quality >= HIGH_QUALITY_THRESHOLD:
            quality_distribution["high"] += 1
        elif quality >= MEDIUM_QUALITY_THRESHOLD:
            quality_distribution["medium"] += 1
        else:
            quality_distribution["low"] += 1
        
        # Check for visual context and actions
        has_visual = details.get("visual_evidence_count", 0) > 0
        action_executed = details.get("action_executed", False)
        
        # Calculate time saved
        minutes_saved = estimate_time_saved_per_request(
            retrieval_quality=quality,
            has_visual_context=has_visual,
            action_executed=action_executed
        )
        
        total_minutes_saved += minutes_saved
        team_minutes_saved[team] = team_minutes_saved.get(team, 0.0) + minutes_saved
    
    # Convert to USD
    total_value_usd = convert_minutes_to_usd(total_minutes_saved)
    team_value_usd = {
        team: convert_minutes_to_usd(minutes)
        for team, minutes in team_minutes_saved.items()
    }
    
    # Calculate ROI
    net_benefit = total_value_usd - total_ai_cost
    roi_percentage = (net_benefit / total_ai_cost * 100) if total_ai_cost > 0 else 0.0
    
    # Calculate payback period (how many days to recoup investment)
    days_in_period = (
        datetime.datetime.strptime(end_date, "%Y-%m-%d") -
        datetime.datetime.strptime(start_date, "%Y-%m-%d")
    ).days + 1
    
    avg_daily_benefit = net_benefit / days_in_period if days_in_period > 0 else 0.0
    avg_daily_cost = total_ai_cost / days_in_period if days_in_period > 0 else 0.0
    
    # Payback period in days (how long until cumulative benefit exceeds cost)
    if avg_daily_benefit > 0:
        payback_days = total_ai_cost / avg_daily_benefit
    else:
        payback_days = float('inf')
    
    # Per-request economics
    total_requests = len(completed_events)
    avg_value_per_request = total_value_usd / total_requests if total_requests > 0 else 0.0
    avg_cost_per_request = total_ai_cost / total_requests if total_requests > 0 else 0.0
    avg_net_per_request = avg_value_per_request - avg_cost_per_request
    
    # ==========================================
    # EXECUTIVE SUMMARY
    # ==========================================
    executive_summary = _generate_executive_summary(
        total_value_usd=total_value_usd,
        total_ai_cost=total_ai_cost,
        net_benefit=net_benefit,
        roi_percentage=roi_percentage,
        payback_days=payback_days,
        total_requests=total_requests,
        total_minutes_saved=total_minutes_saved
    )
    
    return {
        "period": {"start": start_date, "end": end_date},
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "executive_summary": executive_summary,
        "financials": {
            "total_value_generated_usd": round(total_value_usd, 2),
            "total_ai_cost_usd": round(total_ai_cost, 2),
            "net_benefit_usd": round(net_benefit, 2),
            "roi_percentage": round(roi_percentage, 1),
            "payback_period_days": round(payback_days, 1) if payback_days != float('inf') else None,
            "avg_daily_benefit_usd": round(avg_daily_benefit, 2),
            "avg_daily_cost_usd": round(avg_daily_cost, 2)
        },
        "per_request": {
            "avg_value_usd": round(avg_value_per_request, 4),
            "avg_cost_usd": round(avg_cost_per_request, 4),
            "avg_net_usd": round(avg_net_per_request, 4),
            "avg_minutes_saved": round(total_minutes_saved / total_requests, 1) if total_requests > 0 else 0
        },
        "by_team": {
            team: {
                "minutes_saved": round(team_minutes_saved.get(team, 0), 1),
                "value_usd": round(team_value_usd.get(team, 0), 2),
                "cost_usd": round(
                    cost_data["by_team"].get(team, {}).get("total_cost_usd", 0), 2
                )
            }
            for team in set(list(team_minutes_saved.keys()) + list(cost_data["by_team"].keys()))
        },
        "quality_distribution": quality_distribution,
        "assumptions": {
            "developer_hourly_rate_usd": AVG_DEVELOPER_HOURLY_RATE_USD,
            "baseline_manual_time_min": 20.0,
            "high_quality_threshold": HIGH_QUALITY_THRESHOLD,
            "medium_quality_threshold": MEDIUM_QUALITY_THRESHOLD
        }
    }


def _generate_executive_summary(
    total_value_usd: float,
    total_ai_cost: float,
    net_benefit: float,
    roi_percentage: float,
    payback_days: float,
    total_requests: int,
    total_minutes_saved: float
) -> str:
    """Generates a human-readable executive summary."""
    hours_saved = total_minutes_saved / 60
    
    if roi_percentage > 500:
        roi_descriptor = "exceptional"
    elif roi_percentage > 200:
        roi_descriptor = "excellent"
    elif roi_percentage > 100:
        roi_descriptor = "strong"
    elif roi_percentage > 0:
        roi_descriptor = "positive"
    else:
        roi_descriptor = "negative"
    
    payback_text = (
        f"with a payback period of {payback_days:.1f} days"
        if payback_days != float('inf')
        else "but currently not recouping costs"
    )
    
    return (
        f"Over the analyzed period, ContextShip processed {total_requests} requests, "
        f"saving developers approximately {hours_saved:.1f} hours of manual context-seeking time. "
        f"This translates to ${total_value_usd:,.2f} in recovered productivity. "
        f"With AI costs of ${total_ai_cost:,.2f}, the platform delivered a {roi_descriptor} "
        f"ROI of {roi_percentage:.0f}%, {payback_text}. "
        f"Net benefit: ${net_benefit:,.2f}."
    )