import os
import json
import logging
import datetime
import math
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict
from forge_api import storage

from .usage_analytics import get_audit_events_for_period, get_team_for_issue
from .trend_analysis import detect_trend_direction, calculate_moving_average
from .cost_analytics import compute_cost_analytics
from .knowledge_gaps import get_knowledge_gaps_cached

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
PREDICTIVE_CACHE_TTL = int(os.environ.get("PREDICTIVE_CACHE_TTL", "3600"))  # 1 hour
FORECAST_DAYS = int(os.environ.get("FORECAST_DAYS", "90"))
MIN_DATA_POINTS = int(os.environ.get("MIN_DATA_POINTS", "7"))


# ==========================================
# FORECASTING ALGORITHMS
# ==========================================
def linear_forecast(
    values: List[float],
    forecast_periods: int,
    confidence: float = 0.95
) -> Dict[str, Any]:
    """
    Simple linear regression forecast with confidence intervals.
    
    Returns:
        {
            "forecast": [float, ...],  # predicted values
            "upper_bound": [float, ...],
            "lower_bound": [float, ...],
            "trend": {...},
            "confidence": float
        }
    """
    if len(values) < MIN_DATA_POINTS:
        return {
            "forecast": [],
            "upper_bound": [],
            "lower_bound": [],
            "trend": {"direction": "insufficient_data"},
            "confidence": 0.0,
            "error": "Insufficient data for forecasting"
        }
    
    # Linear regression
    n = len(values)
    x_values = list(range(n))
    x_mean = sum(x_values) / n
    y_mean = sum(values) / n
    
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, values))
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    
    slope = numerator / denominator if denominator != 0 else 0.0
    intercept = y_mean - slope * x_mean
    
    # Calculate residuals for confidence intervals
    predictions = [slope * x + intercept for x in x_values]
    residuals = [(y - p) ** 2 for y, p in zip(values, predictions)]
    residual_std = math.sqrt(sum(residuals) / max(n - 2, 1))
    
    # Z-score for confidence level
    z_score = 1.96 if confidence == 0.95 else 2.576 if confidence == 0.99 else 1.645
    
    # Generate forecast
    forecast = []
    upper_bound = []
    lower_bound = []
    
    for i in range(forecast_periods):
        x = n + i
        predicted = slope * x + intercept
        
        # Prediction interval widens with forecast horizon
        prediction_error = residual_std * math.sqrt(1 + 1/n + (x - x_mean)**2 / max(denominator, 1))
        margin = z_score * prediction_error
        
        forecast.append(max(0, predicted))  # Don't forecast negative values
        upper_bound.append(max(0, predicted + margin))
        lower_bound.append(max(0, predicted - margin))
    
    trend = detect_trend_direction(values)
    
    return {
        "forecast": [round(v, 3) for v in forecast],
        "upper_bound": [round(v, 3) for v in upper_bound],
        "lower_bound": [round(v, 3) for v in lower_bound],
        "trend": trend,
        "slope": round(slope, 6),
        "intercept": round(intercept, 3),
        "confidence": confidence,
        "residual_std": round(residual_std, 3)
    }


def seasonal_adjustment(
    values: List[float],
    period: int = 7  # weekly seasonality
) -> List[float]:
    """
    Removes seasonal patterns from time series.
    Returns deseasonalized values.
    """
    if len(values) < period * 2:
        return values
    
    # Calculate seasonal indices
    seasonal_sums = defaultdict(list)
    for i, v in enumerate(values):
        seasonal_sums[i % period].append(v)
    
    seasonal_avg = {k: sum(v)/len(v) for k, v in seasonal_sums.items()}
    overall_avg = sum(values) / len(values)
    
    seasonal_indices = {
        k: v / overall_avg if overall_avg != 0 else 1.0
        for k, v in seasonal_avg.items()
    }
    
    # Deseasonalize
    deseasonalized = [
        v / seasonal_indices[i % period] if seasonal_indices[i % period] != 0 else v
        for i, v in enumerate(values)
    ]
    
    return deseasonalized


# ==========================================
# DEMAND FORECASTING
# ==========================================
def forecast_demand(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Forecasts future request volume by team and overall.
    """
    logger.info(f"Forecasting demand from {start_date} to {end_date}")
    
    # Get historical request data
    completed_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_completed"]
    )
    
    # Build daily time series
    daily_counts = defaultdict(int)
    team_daily = defaultdict(lambda: defaultdict(int))
    
    for event in completed_events:
        date_str = event.get("timestamp", "")[:10]
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        
        daily_counts[date_str] += 1
        team_daily[team][date_str] += 1
    
    # Build continuous time series
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    overall_series = []
    team_series = defaultdict(list)
    dates = []
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        dates.append(date_str)
        overall_series.append(daily_counts.get(date_str, 0))
        
        for team in team_daily.keys():
            team_series[team].append(team_daily[team].get(date_str, 0))
        
        current += datetime.timedelta(days=1)
    
    # Forecast overall demand
    overall_forecast = linear_forecast(overall_series, FORECAST_DAYS)
    
    # Forecast per team
    team_forecasts = {}
    for team, series in team_series.items():
        team_forecasts[team] = linear_forecast(series, FORECAST_DAYS)
    
    # Calculate totals
    total_forecast_30 = sum(overall_forecast["forecast"][:30])
    total_forecast_90 = sum(overall_forecast["forecast"][:90])
    
    # Identify peak demand periods
    if overall_forecast["forecast"]:
        peak_day_idx = overall_forecast["forecast"].index(max(overall_forecast["forecast"]))
        peak_date = (end + datetime.timedelta(days=peak_day_idx + 1)).strftime("%Y-%m-%d")
    else:
        peak_day_idx = 0
        peak_date = None
    
    return {
        "period_analyzed": {"start": start_date, "end": end_date},
        "forecast_horizon_days": FORECAST_DAYS,
        "overall": {
            "forecast": overall_forecast,
            "totals": {
                "next_7_days": round(sum(overall_forecast["forecast"][:7]), 0),
                "next_30_days": round(total_forecast_30, 0),
                "next_90_days": round(total_forecast_90, 0)
            },
            "peak_prediction": {
                "date": peak_date,
                "volume": round(max(overall_forecast["forecast"]), 0) if overall_forecast["forecast"] else 0
            }
        },
        "by_team": {
            team: {
                "forecast": fc,
                "next_30_days": round(sum(fc["forecast"][:30]), 0)
            }
            for team, fc in team_forecasts.items()
        },
        "capacity_recommendations": _generate_capacity_recommendations(
            overall_forecast, team_forecasts
        )
    }


def _generate_capacity_recommendations(
    overall_forecast: Dict,
    team_forecasts: Dict
) -> List[Dict[str, str]]:
    """Generates actionable capacity planning recommendations."""
    recommendations = []
    
    # Overall trend
    if overall_forecast.get("trend", {}).get("direction") == "improving":
        change = overall_forecast["trend"].get("change_pct", 0)
        if change > 20:
            recommendations.append({
                "priority": "high",
                "category": "scaling",
                "message": f"Request volume is growing rapidly ({change:.0f}%). "
                           f"Consider scaling infrastructure within 30 days."
            })
    
    # Team-specific
    for team, fc in team_forecasts.items():
        team_trend = fc.get("trend", {}).get("direction")
        team_change = fc.get("trend", {}).get("change_pct", 0)
        
        if team_trend == "improving" and team_change > 50:
            recommendations.append({
                "priority": "high",
                "category": "team",
                "message": f"Team '{team}' demand is projected to grow {team_change:.0f}%. "
                           f"Consider dedicated documentation support."
            })
        elif team_trend == "declining" and team_change < -30:
            recommendations.append({
                "priority": "low",
                "category": "team",
                "message": f"Team '{team}' usage is declining ({team_change:.0f}%). "
                           f"Investigate adoption barriers."
            })
    
    if not recommendations:
        recommendations.append({
            "priority": "info",
            "category": "general",
            "message": "Current capacity appears sufficient for projected demand."
        })
    
    return recommendations


# ==========================================
# COST PROJECTIONS
# ==========================================
def project_costs(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Projects future AI costs based on demand forecast and current pricing.
    """
    logger.info(f"Projecting costs for next {FORECAST_DAYS} days")
    
    # Get demand forecast
    demand = forecast_demand(start_date, end_date)
    
    # Get current cost baseline
    cost_data = compute_cost_analytics(start_date, end_date)
    avg_cost_per_request = cost_data["summary"]["avg_cost_per_request"]
    
    # Project costs based on demand forecast
    overall_forecast = demand["overall"]["forecast"]["forecast"]
    
    daily_cost_forecast = [
        requests * avg_cost_per_request
        for requests in overall_forecast
    ]
    
    # Calculate totals
    total_7 = sum(daily_cost_forecast[:7])
    total_30 = sum(daily_cost_forecast[:30])
    total_90 = sum(daily_cost_forecast[:90])
    
    # Budget recommendations
    monthly_budget = total_30 * 1.2  # 20% buffer
    
    return {
        "period_analyzed": {"start": start_date, "end": end_date},
        "current_avg_cost_per_request": round(avg_cost_per_request, 6),
        "forecast": {
            "daily_costs": [round(c, 4) for c in daily_cost_forecast],
            "next_7_days_usd": round(total_7, 2),
            "next_30_days_usd": round(total_30, 2),
            "next_90_days_usd": round(total_90, 2)
        },
        "budget_recommendations": {
            "suggested_monthly_budget_usd": round(monthly_budget, 2),
            "buffer_percentage": 20,
            "alert_threshold_usd": round(total_30 * 1.5, 2)
        },
        "cost_optimization_opportunities": _identify_cost_optimization(cost_data)
    }


def _identify_cost_optimization(cost_data: Dict) -> List[Dict[str, str]]:
    """Identifies opportunities to reduce AI costs."""
    opportunities = []
    
    by_stage = cost_data.get("by_stage", {})
    
    # Check if vision is expensive
    vision_cost = by_stage.get("vision", {}).get("cost_usd", 0)
    total_cost = cost_data["summary"]["total_cost_usd"]
    
    if total_cost > 0 and vision_cost / total_cost > 0.4:
        opportunities.append({
            "priority": "high",
            "area": "vision",
            "message": f"Vision analysis accounts for {vision_cost/total_cost*100:.0f}% of costs. "
                       f"Consider caching diagram analyses or using cheaper vision models."
        })
    
    # Check action engine costs
    action_cost = by_stage.get("action_engine", {}).get("cost_usd", 0)
    if total_cost > 0 and action_cost / total_cost > 0.3:
        opportunities.append({
            "priority": "medium",
            "area": "action_engine",
            "message": f"Action engine uses {action_cost/total_cost*100:.0f}% of costs. "
                       f"Consider using cheaper models for simple routing decisions."
        })
    
    if not opportunities:
        opportunities.append({
            "priority": "info",
            "area": "general",
            "message": "Cost distribution appears balanced. No immediate optimization needed."
        })
    
    return opportunities


# ==========================================
# KNOWLEDGE GAP GROWTH PREDICTION
# ==========================================
def predict_knowledge_gap_growth(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Predicts which knowledge gaps will grow most urgently.
    Combines current gap data with trend analysis.
    """
    logger.info("Predicting knowledge gap growth")
    
    # Get current gaps
    current_gaps = get_knowledge_gaps_cached(start_date, end_date)
    
    if not current_gaps:
        return {
            "gaps_analyzed": 0,
            "predictions": [],
            "recommendations": []
        }
    
    # Get historical gap data (if available) to detect growth patterns
    # For now, use frequency + team impact as growth indicators
    
    predictions = []
    for gap in current_gaps:
        frequency = gap.get("frequency", 0)
        team_count = len(gap.get("affected_teams", []))
        
        # Growth score: combination of frequency and team spread
        # Higher = more likely to grow
        growth_score = frequency * (1 + 0.3 * team_count)
        
        # Predict next 30 days frequency
        # Assume linear growth based on current trajectory
        days_in_period = (
            datetime.datetime.strptime(end_date, "%Y-%m-%d") -
            datetime.datetime.strptime(start_date, "%Y-%m-%d")
        ).days + 1
        
        daily_rate = frequency / max(days_in_period, 1)
        predicted_30_day = daily_rate * 30
        
        # Urgency classification
        if growth_score > 20:
            urgency = "critical"
        elif growth_score > 10:
            urgency = "high"
        elif growth_score > 5:
            urgency = "medium"
        else:
            urgency = "low"
        
        predictions.append({
            "topic": gap.get("topic"),
            "current_frequency": frequency,
            "predicted_30_day_frequency": round(predicted_30_day, 1),
            "growth_score": round(growth_score, 2),
            "urgency": urgency,
            "affected_teams": gap.get("affected_teams", []),
            "suggested_doc_type": gap.get("suggested_doc_type"),
            "estimated_monthly_time_cost_hours": round(
                predicted_30_day * 15 / 60, 1  # 15 min per poor retrieval
            )
        })
    
    # Sort by urgency
    urgency_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    predictions.sort(key=lambda p: (urgency_order[p["urgency"]], -p["growth_score"]))
    
    # Generate strategic recommendations
    recommendations = _generate_documentation_recommendations(predictions)
    
    return {
        "gaps_analyzed": len(current_gaps),
        "period_analyzed": {"start": start_date, "end": end_date},
        "predictions": predictions,
        "summary": {
            "critical_count": len([p for p in predictions if p["urgency"] == "critical"]),
            "high_count": len([p for p in predictions if p["urgency"] == "high"]),
            "total_predicted_monthly_time_cost_hours": round(
                sum(p["estimated_monthly_time_cost_hours"] for p in predictions), 1
            )
        },
        "recommendations": recommendations
    }


def _generate_documentation_recommendations(predictions: List[Dict]) -> List[Dict[str, str]]:
    """Generates prioritized documentation recommendations."""
    recommendations = []
    
    critical = [p for p in predictions if p["urgency"] == "critical"]
    high = [p for p in predictions if p["urgency"] == "high"]
    
    if critical:
        recommendations.append({
            "priority": "immediate",
            "time_horizon": "this week",
            "message": f"Address {len(critical)} critical knowledge gap(s) immediately: "
                       f"{', '.join(p['topic'] for p in critical[:3])}. "
                       f"Each day of delay costs ~{sum(p['estimated_monthly_time_cost_hours'] for p in critical)/30:.1f} hours."
        })
    
    if high:
        recommendations.append({
            "priority": "short_term",
            "time_horizon": "this month",
            "message": f"Plan documentation for {len(high)} high-priority gap(s) this month: "
                       f"{', '.join(p['topic'] for p in high[:3])}."
        })
    
    # ROI-focused recommendation
    if predictions:
        top_3_time_cost = sum(p["estimated_monthly_time_cost_hours"] for p in predictions[:3])
        recommendations.append({
            "priority": "strategic",
            "time_horizon": "this quarter",
            "message": f"Writing docs for the top 3 gaps would save ~{top_3_time_cost:.0f} hours/month. "
                       f"At $75/hr, that's ${top_3_time_cost * 75:.0f}/month in recovered productivity."
        })
    
    return recommendations


# ==========================================
# QUALITY RISK PREDICTION
# ==========================================
def predict_quality_risks(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Predicts potential quality degradation before it happens.
    """
    from .trend_analysis import get_quality_trends, get_retrieval_trends
    
    logger.info("Predicting quality risks")
    
    quality_trends = get_quality_trends(start_date, end_date)
    retrieval_trends = get_retrieval_trends(start_date, end_date)
    
    risks = []
    
    # Check satisfaction trend
    sat_trend = quality_trends.get("trends", {}).get("satisfaction", {})
    if sat_trend.get("direction") == "declining":
        change = sat_trend.get("change_pct", 0)
        severity = "high" if change < -15 else "medium"
        risks.append({
            "risk_type": "satisfaction_decline",
            "severity": severity,
            "current_trend": sat_trend,
            "message": f"User satisfaction is declining ({change:.1f}%). "
                       f"Investigate recent changes to prompts or retrieval.",
            "recommended_action": "Review recent deployments and run evaluation suite"
        })
    
    # Check retrieval quality
    ret_trend = retrieval_trends.get("trends", {}).get("retrieval_quality", {})
    if ret_trend.get("direction") == "declining":
        change = ret_trend.get("change_pct", 0)
        severity = "high" if change < -10 else "medium"
        risks.append({
            "risk_type": "retrieval_degradation",
            "severity": severity,
            "current_trend": ret_trend,
            "message": f"Retrieval quality is declining ({change:.1f}%). "
                       f"Vector index may be stale or embeddings degraded.",
            "recommended_action": "Rebuild vector index and review embedding model"
        })
    
    # Check action success rate
    action_trend = quality_trends.get("trends", {}).get("action_success", {})
    if action_trend.get("direction") == "declining":
        risks.append({
            "risk_type": "action_accuracy_decline",
            "severity": "medium",
            "current_trend": action_trend,
            "message": "Automated action accuracy is declining. "
                       "May indicate context quality issues.",
            "recommended_action": "Review action confidence threshold and recent test cases"
        })
    
    if not risks:
        risks.append({
            "risk_type": "none",
            "severity": "info",
            "message": "No quality risks detected. System appears healthy.",
            "recommended_action": "Continue monitoring"
        })
    
    return {
        "period_analyzed": {"start": start_date, "end": end_date},
        "risks": risks,
        "overall_health": _calculate_overall_health(risks),
        "next_check_recommended": (
            datetime.datetime.utcnow() + datetime.timedelta(days=7)
        ).strftime("%Y-%m-%d")
    }


def _calculate_overall_health(risks: List[Dict]) -> str:
    """Calculates overall system health based on risks."""
    if not risks or all(r.get("severity") == "info" for r in risks):
        return "healthy"
    
    severities = [r.get("severity") for r in risks]
    if "high" in severities:
        return "at_risk"
    if severities.count("medium") >= 2:
        return "degraded"
    return "healthy"


# ==========================================
# COMPREHENSIVE PREDICTIVE REPORT
# ==========================================
def generate_predictive_report(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Generates a comprehensive predictive insights report.
    """
    logger.info(f"Generating predictive report for {start_date} to {end_date}")
    
    demand = forecast_demand(start_date, end_date)
    costs = project_costs(start_date, end_date)
    gap_growth = predict_knowledge_gap_growth(start_date, end_date)
    quality_risks = predict_quality_risks(start_date, end_date)
    
    # Generate executive summary
    executive_summary = _generate_predictive_executive_summary(
        demand, costs, gap_growth, quality_risks
    )
    
    return {
        "period_analyzed": {"start": start_date, "end": end_date},
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "executive_summary": executive_summary,
        "demand_forecast": demand,
        "cost_projections": costs,
        "knowledge_gap_predictions": gap_growth,
        "quality_risks": quality_risks,
        "strategic_recommendations": _generate_strategic_recommendations(
            demand, costs, gap_growth, quality_risks
        )
    }


def _generate_predictive_executive_summary(
    demand: Dict, costs: Dict, gap_growth: Dict, quality_risks: Dict
) -> str:
    """Generates human-readable executive summary."""
    next_30_requests = demand["overall"]["totals"]["next_30_days"]
    next_30_cost = costs["forecast"]["next_30_days_usd"]
    critical_gaps = gap_growth["summary"]["critical_count"]
    health = quality_risks["overall_health"]
    
    health_text = {
        "healthy": "system health is strong",
        "degraded": "some quality metrics are declining",
        "at_risk": "quality risks require immediate attention"
    }.get(health, "system health is unknown")
    
    summary = (
        f"Over the next 30 days, ContextShip is projected to handle "
        f"{next_30_requests:.0f} requests at an estimated cost of ${next_30_cost:.2f}. "
    )
    
    if critical_gaps > 0:
        summary += (
            f"There are {critical_gaps} critical knowledge gaps predicted to grow, "
            f"which could cost significant developer time if not addressed. "
        )
    
    summary += f"Currently, {health_text}."
    
    return summary


def _generate_strategic_recommendations(
    demand: Dict, costs: Dict, gap_growth: Dict, quality_risks: Dict
) -> List[Dict[str, str]]:
    """Generates high-level strategic recommendations."""
    recommendations = []
    
    # From capacity recommendations
    recommendations.extend(demand.get("capacity_recommendations", []))
    
    # From cost optimization
    recommendations.extend(costs.get("cost_optimization_opportunities", []))
    
    # From knowledge gap predictions
    recommendations.extend(gap_growth.get("recommendations", []))
    
    # From quality risks
    for risk in quality_risks.get("risks", []):
        if risk.get("severity") in ["high", "medium"]:
            recommendations.append({
                "priority": "high" if risk["severity"] == "high" else "medium",
                "category": "quality",
                "message": risk.get("message"),
                "action": risk.get("recommended_action")
            })
    
    # Sort by priority
    priority_order = {"immediate": 0, "high": 1, "medium": 2, "low": 3, "info": 4, "strategic": 5}
    recommendations.sort(key=lambda r: priority_order.get(r.get("priority", "info"), 4))
    
    return recommendations