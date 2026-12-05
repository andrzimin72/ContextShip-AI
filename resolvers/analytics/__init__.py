from .usage_analytics import (
    compute_usage_analytics,
    get_usage_analytics_cached,
    get_team_for_issue
)

from .knowledge_gaps import (
    detect_knowledge_gaps,
    get_knowledge_gaps_cached,
    extract_keywords
)

from .trend_analysis import (
    get_quality_trends,
    get_retrieval_trends,
    get_latency_trends,
    detect_trend_direction,
    calculate_moving_average,
    calculate_percentiles
)

from .cost_analytics import (
    compute_cost_analytics,
    estimate_request_cost,
    estimate_llm_call_cost,
    MODEL_PRICING
)

from .roi_calculator import (
    calculate_roi,
    estimate_time_saved_per_request,
    convert_minutes_to_usd
)

# 🆕 Phase 3: Predictive Insights
from .predictive import (
    generate_predictive_report,
    forecast_demand,
    project_costs,
    predict_knowledge_gap_growth,
    predict_quality_risks,
    linear_forecast
)

__all__ = [
    # Usage
    "compute_usage_analytics",
    "get_usage_analytics_cached",
    "get_team_for_issue",
    # Knowledge gaps
    "detect_knowledge_gaps",
    "get_knowledge_gaps_cached",
    "extract_keywords",
    # Trends
    "get_quality_trends",
    "get_retrieval_trends",
    "get_latency_trends",
    "detect_trend_direction",
    "calculate_moving_average",
    "calculate_percentiles",
    # Cost
    "compute_cost_analytics",
    "estimate_request_cost",
    "estimate_llm_call_cost",
    "MODEL_PRICING",
    # ROI
    "calculate_roi",
    "estimate_time_saved_per_request",
    "convert_minutes_to_usd",
    # Predictive
    "generate_predictive_report",
    "forecast_demand",
    "project_costs",
    "predict_knowledge_gap_growth",
    "predict_quality_risks",
    "linear_forecast"
]