import os
import json
import logging
import datetime
from typing import Any, Dict, List, Optional
from collections import defaultdict
from forge_api import storage

from .usage_analytics import get_audit_events_for_period, get_team_for_issue

logger = logging.getLogger()


# ==========================================
# MODEL PRICING (USD per 1M tokens)
# Updated as of 2026 - adjust as needed
# ==========================================
MODEL_PRICING = {
    # Groq models (very affordable)
    "groq:llama-3.1-8b-instant": {
        "input_per_1m": 0.05,
        "output_per_1m": 0.10,
        "provider": "groq"
    },
    "groq:llama-3.3-70b-versatile": {
        "input_per_1m": 0.59,
        "output_per_1m": 0.79,
        "provider": "groq"
    },
    
    # OpenAI models
    "openai:gpt-4o-mini": {
        "input_per_1m": 0.15,
        "output_per_1m": 0.60,
        "provider": "openai"
    },
    "openai:gpt-4o": {
        "input_per_1m": 2.50,
        "output_per_1m": 10.00,
        "provider": "openai"
    },
    "openai:text-embedding-3-small": {
        "input_per_1m": 0.02,
        "output_per_1m": 0.02,
        "provider": "openai"
    },
    "openai:text-embedding-3-large": {
        "input_per_1m": 0.13,
        "output_per_1m": 0.13,
        "provider": "openai"
    },
    
    # Vision models (per image + tokens)
    "openai:gpt-4o-mini-vision": {
        "base_image_cost": 0.005,  # per image
        "input_per_1m": 0.15,
        "output_per_1m": 0.60,
        "provider": "openai"
    },
    
    # Judge model (for evaluation)
    "openai:gpt-4o-judge": {
        "input_per_1m": 2.50,
        "output_per_1m": 10.00,
        "provider": "openai"
    }
}

# Default fallback pricing
DEFAULT_PRICING = {
    "input_per_1m": 1.00,
    "output_per_1m": 3.00,
    "provider": "unknown"
}


# ==========================================
# COST ESTIMATION
# ==========================================
def estimate_llm_call_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    image_count: int = 0
) -> float:
    """
    Estimates the cost of a single LLM call in USD.
    """
    pricing = MODEL_PRICING.get(model, DEFAULT_PRICING)
    
    input_cost = (input_tokens / 1_000_000) * pricing["input_per_1m"]
    output_cost = (output_tokens / 1_000_000) * pricing["output_per_1m"]
    
    # Add image costs for vision models
    image_cost = 0.0
    if image_count > 0 and "base_image_cost" in pricing:
        image_cost = image_count * pricing["base_image_cost"]
    
    return input_cost + output_cost + image_cost


def estimate_request_cost(request_details: Dict[str, Any]) -> Dict[str, Any]:
    """
    Estimates the total cost of a single ContextShip request.
    Breaks down by stage and model.
    """
    cost_breakdown = []
    total_cost = 0.0
    total_tokens = {"input": 0, "output": 0}
    
    # Stage 1: Embeddings (for hybrid search)
    # Estimate: ~500 tokens per node, ~5 nodes retrieved
    embedding_tokens = 2500
    embedding_cost = estimate_llm_call_cost(
        "openai:text-embedding-3-small",
        embedding_tokens,
        0
    )
    cost_breakdown.append({
        "stage": "embeddings",
        "model": "openai:text-embedding-3-small",
        "input_tokens": embedding_tokens,
        "output_tokens": 0,
        "cost_usd": embedding_cost
    })
    total_cost += embedding_cost
    total_tokens["input"] += embedding_tokens
    
    # Stage 2: Vision analysis (if applicable)
    images_analyzed = request_details.get("images_analyzed", 0)
    if images_analyzed > 0:
        # Estimate: ~1000 tokens per image + output
        vision_input = images_analyzed * 1000
        vision_output = images_analyzed * 500
        vision_cost = estimate_llm_call_cost(
            "openai:gpt-4o-mini-vision",
            vision_input,
            vision_output,
            image_count=images_analyzed
        )
        cost_breakdown.append({
            "stage": "vision",
            "model": "openai:gpt-4o-mini-vision",
            "input_tokens": vision_input,
            "output_tokens": vision_output,
            "images": images_analyzed,
            "cost_usd": vision_cost
        })
        total_cost += vision_cost
        total_tokens["input"] += vision_input
        total_tokens["output"] += vision_output
    
    # Stage 3: Fast LLM pre-processor (Groq)
    fast_llm_input = request_details.get("token_estimate", 500) * 2
    fast_llm_output = request_details.get("token_estimate", 500)
    fast_llm_cost = estimate_llm_call_cost(
        "groq:llama-3.1-8b-instant",
        fast_llm_input,
        fast_llm_output
    )
    cost_breakdown.append({
        "stage": "fast_llm",
        "model": "groq:llama-3.1-8b-instant",
        "input_tokens": fast_llm_input,
        "output_tokens": fast_llm_output,
        "cost_usd": fast_llm_cost
    })
    total_cost += fast_llm_cost
    total_tokens["input"] += fast_llm_input
    total_tokens["output"] += fast_llm_output
    
    # Stage 4: Action engine (OpenAI for structured output)
    action_input = 1000
    action_output = 300
    action_cost = estimate_llm_call_cost(
        "openai:gpt-4o-mini",
        action_input,
        action_output
    )
    cost_breakdown.append({
        "stage": "action_engine",
        "model": "openai:gpt-4o-mini",
        "input_tokens": action_input,
        "output_tokens": action_output,
        "cost_usd": action_cost
    })
    total_cost += action_cost
    total_tokens["input"] += action_input
    total_tokens["output"] += action_output
    
    return {
        "total_cost_usd": round(total_cost, 6),
        "total_tokens": total_tokens,
        "breakdown": cost_breakdown,
        "avg_cost_per_stage": round(total_cost / len(cost_breakdown), 6) if cost_breakdown else 0
    }


# ==========================================
# AGGREGATE COST ANALYTICS
# ==========================================
def compute_cost_analytics(start_date: str, end_date: str) -> Dict[str, Any]:
    """
    Computes comprehensive cost analytics for a date range.
    """
    logger.info(f"Computing cost analytics for {start_date} to {end_date}")
    
    # Get all completed requests
    completed_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_completed"]
    )
    
    # Get LLM call events for more accurate token tracking
    llm_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["llm_call", "vision_analysis"]
    )
    
    # ==========================================
    # TOTAL COST ESTIMATION
    # ==========================================
    total_cost = 0.0
    total_requests = len(completed_events)
    total_tokens = {"input": 0, "output": 0}
    
    # Estimate cost per request
    request_costs = []
    for event in completed_events:
        details = event.get("details", {})
        cost_info = estimate_request_cost(details)
        request_costs.append({
            "issue_key": event.get("resource"),
            "timestamp": event.get("timestamp"),
            "cost_usd": cost_info["total_cost_usd"],
            "tokens": cost_info["total_tokens"]
        })
        total_cost += cost_info["total_cost_usd"]
        total_tokens["input"] += cost_info["total_tokens"]["input"]
        total_tokens["output"] += cost_info["total_tokens"]["output"]
    
    avg_cost_per_request = total_cost / total_requests if total_requests > 0 else 0.0
    
    # ==========================================
    # COST BY TEAM
    # ==========================================
    team_costs = defaultdict(lambda: {
        "total_cost_usd": 0.0,
        "request_count": 0,
        "total_tokens": {"input": 0, "output": 0}
    })
    
    for event in completed_events:
        issue_key = event.get("resource", "")
        team = get_team_for_issue(issue_key)
        details = event.get("details", {})
        cost_info = estimate_request_cost(details)
        
        team_costs[team]["total_cost_usd"] += cost_info["total_cost_usd"]
        team_costs[team]["request_count"] += 1
        team_costs[team]["total_tokens"]["input"] += cost_info["total_tokens"]["input"]
        team_costs[team]["total_tokens"]["output"] += cost_info["total_tokens"]["output"]
    
    # Round values
    team_breakdown = {}
    for team, data in team_costs.items():
        team_breakdown[team] = {
            "total_cost_usd": round(data["total_cost_usd"], 4),
            "request_count": data["request_count"],
            "avg_cost_per_request": round(
                data["total_cost_usd"] / data["request_count"], 6
            ) if data["request_count"] > 0 else 0,
            "total_tokens": data["total_tokens"]
        }
    
    # ==========================================
    # COST BY STAGE
    # ==========================================
    stage_costs = defaultdict(float)
    stage_token_usage = defaultdict(lambda: {"input": 0, "output": 0})
    
    for rc in request_costs:
        # Re-estimate to get breakdown
        event = next(
            (e for e in completed_events if e.get("resource") == rc["issue_key"]),
            None
        )
        if event:
            details = event.get("details", {})
            cost_info = estimate_request_cost(details)
            for stage in cost_info["breakdown"]:
                stage_costs[stage["stage"]] += stage["cost_usd"]
                stage_token_usage[stage["stage"]]["input"] += stage["input_tokens"]
                stage_token_usage[stage["stage"]]["output"] += stage.get("output_tokens", 0)
    
    stage_breakdown = {
        stage: {
            "cost_usd": round(cost, 4),
            "percentage": round((cost / total_cost * 100), 2) if total_cost > 0 else 0,
            "tokens": {
                "input": stage_token_usage[stage]["input"],
                "output": stage_token_usage[stage]["output"]
            }
        }
        for stage, cost in stage_costs.items()
    }
    
    # ==========================================
    # COST BY MODEL
    # ==========================================
    model_costs = defaultdict(float)
    for stage_info in stage_breakdown.values():
        # Aggregate by provider (simplified)
        pass
    
    # Better: iterate through request costs breakdown
    model_usage = defaultdict(lambda: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0})
    for event in completed_events:
        details = event.get("details", {})
        cost_info = estimate_request_cost(details)
        for stage in cost_info["breakdown"]:
            model = stage["model"]
            model_usage[model]["cost_usd"] += stage["cost_usd"]
            model_usage[model]["input_tokens"] += stage["input_tokens"]
            model_usage[model]["output_tokens"] += stage.get("output_tokens", 0)
    
    model_breakdown = {
        model: {
            "cost_usd": round(data["cost_usd"], 4),
            "percentage": round((data["cost_usd"] / total_cost * 100), 2) if total_cost > 0 else 0,
            "input_tokens": data["input_tokens"],
            "output_tokens": data["output_tokens"],
            "provider": MODEL_PRICING.get(model, DEFAULT_PRICING).get("provider", "unknown")
        }
        for model, data in model_usage.items()
    }
    
    # ==========================================
    # DAILY COST TREND
    # ==========================================
    daily_costs = defaultdict(float)
    for rc in request_costs:
        date_str = rc["timestamp"][:10]
        daily_costs[date_str] += rc["cost_usd"]
    
    # Fill in missing dates
    daily_trend = []
    start = datetime.datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    current = start
    
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        daily_trend.append({
            "date": date_str,
            "cost_usd": round(daily_costs.get(date_str, 0.0), 4)
        })
        current += datetime.timedelta(days=1)
    
    # ==========================================
    # PROJECTIONS
    # ==========================================
    days_in_period = (end - start).days + 1
    avg_daily_cost = total_cost / days_in_period if days_in_period > 0 else 0.0
    
    projections = {
        "next_7_days_usd": round(avg_daily_cost * 7, 2),
        "next_30_days_usd": round(avg_daily_cost * 30, 2),
        "next_90_days_usd": round(avg_daily_cost * 90, 2)
    }
    
    return {
        "period": {"start": start_date, "end": end_date},
        "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
        "summary": {
            "total_cost_usd": round(total_cost, 4),
            "total_requests": total_requests,
            "avg_cost_per_request": round(avg_cost_per_request, 6),
            "total_tokens": total_tokens,
            "avg_daily_cost_usd": round(avg_daily_cost, 4)
        },
        "by_team": team_breakdown,
        "by_stage": stage_breakdown,
        "by_model": model_breakdown,
        "daily_trend": daily_trend,
        "projections": projections
    }