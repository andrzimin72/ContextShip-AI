import os
import json
import logging
import datetime
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict
from forge_api import storage

from .usage_analytics import get_audit_events_for_period

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
TREND_ANALYTICS_CACHE_TTL = int(os.environ.get("TREND_ANALYTICS_CACHE_TTL", "1800"))  # 30 min


# ==========================================
# TREND DETECTION ALGORITHMS
# ==========================================
def detect_trend_direction(values: List[float], window: int = 7) -> Dict[str, Any]:
    """
    Detects whether a metric is improving, declining, or stable.
    Uses simple linear regression on recent values.
    
    Returns:
        {
            "direction": "improving" | "declining" | "stable",
            "slope": float,  # positive = improving
            "strength": "strong" | "moderate" | "weak",
            "change_pct": float  # % change over the period
        }
    """
    if len(values) < 3:
        return {
            "direction": "insufficient_data",
            "slope": 0.0,
            "strength": "none",
            "change_pct": 0.0
        }
    
    # Simple linear regression (y = mx + b)
    n = len(values)
    x_values = list(range(n))
    
    x_mean = sum(x_values) / n
    y_mean = sum(values) / n
    
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, values))
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    
    slope = numerator / denominator if denominator != 0 else 0.0
    
    # Normalize slope by mean value to get relative change
    normalized_slope = slope / y_mean if y_mean != 0 else 0.0
    
    # Determine direction
    if normalized_slope > 0.02:
        direction = "improving"
    elif normalized_slope < -0.02:
        direction = "declining"
    else:
        direction = "stable"
    
    # Determine strength based on R² (coefficient of determination)
    ss_total = sum((y - y_mean) ** 2 for y in values)
    ss_residual = sum(
        (y - (y_mean + slope * (x - x_mean))) ** 2
        for x, y in zip(x_values, values)
    )
    r_squared = 1 - (ss_residual / ss_total) if ss_total != 0 else 0.0
    
    if r_squared > 0.7:
        strength = "strong"
    elif r_squared > 0.4:
        strength = "moderate"
    else:
        strength = "weak"
    
    # Calculate % change
    first_avg = sum(values[:window]) / min(window, len(values))
    last_avg = sum(values[-window:]) / min(window, len(values))
    change_pct = ((last_avg - first_avg) / first_avg * 100) if first_avg != 0 else 0.0
    
    return {
        "direction": direction,
        "slope": round(slope, 6),
        "normalized_slope": round(normalized_slope, 6),
        "strength": strength,
        "r_squared": round(r_squared, 3),
        "change_pct": round(change_pct, 2)
    }


def calculate_moving_average(
    values: List[float],
    window: int = 7
) -> List[Optional[float]]:
    """Calculates moving average with given window size."""
    result = []
    for i in range(len(values)):
        if i < window - 1:
            result.append(None)
        else:
            window_values = values[i - window + 1:i + 1]
            result.append(sum(window_values) / len(window_values))
    return result


def calculate_percentiles(values: List[float]) -> Dict[str, float]:
    """Calculates P50, P95, P99 for a list of values."""
    if not values:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "min": 0.0, "max": 0.0}
    
    sorted_values = sorted(values)
    n = len(sorted_values)
    
    def percentile(p):
        k = (n - 1) * (p / 100)
        f = int(k)
        c = f + 1 if f + 1 < n else f
        d = k - f
        return sorted_values[f] + d * (sorted_values[c] - sorted_values[f])
    
    return {
        "p50": round(percentile(50), 3),
        "p95": round(percentile(95), 3),
        "p99": round(percentile(99), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "mean": round(sum(values) / n, 3)
    }


# ==========================================
# QUALITY TRENDS
# ==========================================
def get_quality_trends(
    start_date: str,
    end_date: str,
    granularity: str = "daily"
) -> Dict[str, Any]:
    """
    Analyzes quality metrics over time:
    - Summary quality scores (from evaluation runs)
    - User feedback positive rate
    - Action execution success rate
    - Retrieval quality (hybrid scores)
    """
    logger.info(f"Computing quality trends for {start_date} to {end_date}")
    
    # Get feedback events
    feedback_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["feedback_submitted"]
    )
    
    # Get completed requests
    completed_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_completed"]
    )
    
    # Get action decisions
    action_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["action_decided", "action_executed", "action_skipped"]
    )
    
    # Build daily time series
    daily_data = defaultdict(lambda: {
        "feedback_total": 0,
        "feedback_positive": 0,
        "requests": 0,
        "actions_decided": 0,
        "actions_executed": 0
    })
    
    for event in feedback_events:
        ts = event.get("timestamp", "")[:10]
        daily_data[ts]["feedback_total"] += 1
        if event.get("details", {}).get("rating") == "up":
            daily_data[ts]["feedback_positive"] += 1
    
    for event in completed_events:
        ts = event.get("timestamp", "")[:10]
        daily_data[ts]["requests"] += 1
    
    for event in action_events:
        ts = event.get("timestamp", "")[:10]
        if event.get("event_type") == "action_decided":
            daily_data[ts]["actions_decided"] += 1
        elif event.get("event_type") == "action_executed":
            daily_data[ts]["actions_executed"] += 1
    
    # Build time series
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    satisfaction_series = []
    action_success_series = []
    request_volume_series = []
    dates = []
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        dates.append(date_str)
        
        day_data = daily_data[date_str]
        
        # Satisfaction rate
        if day_data["feedback_total"] > 0:
            satisfaction = day_data["feedback_positive"] / day_data["feedback_total"]
        else:
            satisfaction = None
        satisfaction_series.append(satisfaction)
        
        # Action success rate
        if day_data["actions_decided"] > 0:
            action_success = day_data["actions_executed"] / day_data["actions_decided"]
        else:
            action_success = None
        action_success_series.append(action_success)
        
        # Request volume
        request_volume_series.append(day_data["requests"])
        
        current += datetime.timedelta(days=1)
    
    # Detect trends (filter out None values)
    satisfaction_clean = [v for v in satisfaction_series if v is not None]
    action_clean = [v for v in action_success_series if v is not None]
    
    satisfaction_trend = detect_trend_direction(satisfaction_clean)
    action_trend = detect_trend_direction(action_clean)
    volume_trend = detect_trend_direction([float(v) for v in request_volume_series])
    
    # Calculate moving averages
    satisfaction_ma = calculate_moving_average(
        [v if v is not None else 0.0 for v in satisfaction_series],
        window=7
    )
    
    return {
        "period": {"start": start_date, "end": end_date},
        "granularity": granularity,
        "series": {
            "dates": dates,
            "satisfaction": satisfaction_series,
            "satisfaction_moving_avg": satisfaction_ma,
            "action_success": action_success_series,
            "request_volume": request_volume_series
        },
        "trends": {
            "satisfaction": satisfaction_trend,
            "action_success": action_trend,
            "request_volume": volume_trend
        },
        "percentiles": {
            "satisfaction": calculate_percentiles(satisfaction_clean),
            "action_success": calculate_percentiles(action_clean),
            "request_volume": calculate_percentiles([float(v) for v in request_volume_series])
        }
    }


# ==========================================
# RETRIEVAL TRENDS
# ==========================================
def get_retrieval_trends(start_date: str, end_date: str) -> Dict[str, Any]:
    """Analyzes retrieval quality over time."""
    search_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["hybrid_search"]
    )
    
    daily_data = defaultdict(lambda: {
        "graph_hits": [],
        "vector_hits": [],
        "hybrid_scores": [],
        "result_counts": []
    })
    
    for event in search_events:
        ts = event.get("timestamp", "")[:10]
        details = event.get("details", {})
        
        daily_data[ts]["graph_hits"].append(details.get("graph_hits", 0))
        daily_data[ts]["vector_hits"].append(details.get("vector_hits", 0))
        daily_data[ts]["hybrid_scores"].append(details.get("avg_hybrid_score", 0))
        daily_data[ts]["result_counts"].append(details.get("result_count", 0))
    
    # Build time series
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    dates = []
    avg_hybrid_scores = []
    graph_hit_rates = []
    vector_hit_rates = []
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        dates.append(date_str)
        
        day_data = daily_data[date_str]
        
        if day_data["hybrid_scores"]:
            avg_score = sum(day_data["hybrid_scores"]) / len(day_data["hybrid_scores"])
            avg_hybrid_scores.append(avg_score)
            
            total_graph = sum(day_data["graph_hits"])
            total_vector = sum(day_data["vector_hits"])
            total = total_graph + total_vector
            
            if total > 0:
                graph_hit_rates.append(total_graph / total)
                vector_hit_rates.append(total_vector / total)
            else:
                graph_hit_rates.append(None)
                vector_hit_rates.append(None)
        else:
            avg_hybrid_scores.append(None)
            graph_hit_rates.append(None)
            vector_hit_rates.append(None)
        
        current += datetime.timedelta(days=1)
    
    # Detect trends
    scores_clean = [v for v in avg_hybrid_scores if v is not None]
    score_trend = detect_trend_direction(scores_clean)
    
    return {
        "period": {"start": start_date, "end": end_date},
        "series": {
            "dates": dates,
            "avg_hybrid_scores": avg_hybrid_scores,
            "graph_hit_rates": graph_hit_rates,
            "vector_hit_rates": vector_hit_rates
        },
        "trends": {
            "retrieval_quality": score_trend
        },
        "percentiles": {
            "hybrid_score": calculate_percentiles(scores_clean)
        }
    }


# ==========================================
# LATENCY TRENDS
# ==========================================
def get_latency_trends(start_date: str, end_date: str) -> Dict[str, Any]:
    """Analyzes latency trends across pipeline stages."""
    # Get metrics summaries
    from .usage_analytics import get_metrics_summaries_for_period
    summaries = get_metrics_summaries_for_period(start_date, end_date)
    
    # Group by date
    daily_latencies = defaultdict(lambda: defaultdict(list))
    
    for summary in summaries:
        date_str = summary.get("timestamp", "")[:10]
        stage_durations = summary.get("stage_durations_ms", {})
        
        for stage, duration in stage_durations.items():
            daily_latencies[date_str][stage].append(duration)
    
    # Build time series per stage
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    dates = []
    stage_series = defaultdict(list)
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        dates.append(date_str)
        
        day_data = daily_latencies[date_str]
        
        for stage in ["total_request", "hybrid_search", "fast_llm", "vision_analysis"]:
            if day_data[stage]:
                avg = sum(day_data[stage]) / len(day_data[stage])
                stage_series[stage].append(avg)
            else:
                stage_series[stage].append(None)
        
        current += datetime.timedelta(days=1)
    
    # Detect trends per stage
    trends = {}
    for stage, values in stage_series.items():
        clean = [v for v in values if v is not None]
        trends[stage] = detect_trend_direction(clean)
    
    return {
        "period": {"start": start_date, "end": end_date},
        "series": {
            "dates": dates,
            "stages": dict(stage_series)
        },
        "trends": trends
    }