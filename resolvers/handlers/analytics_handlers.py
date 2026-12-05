import json
import logging
import datetime
from forge_api import storage

from analytics import (
    get_usage_analytics_cached,
    get_knowledge_gaps_cached,
    get_quality_trends,
    get_retrieval_trends,
    get_latency_trends,
    compute_cost_analytics,
    calculate_roi,
    generate_predictive_report  # 🆕
)

logger = logging.getLogger()


# ==========================================
# FORGE FUNCTION: Get Analytics Dashboard Data
# ==========================================
def get_analytics(event, context):
    """Main Forge function for the analytics dashboard."""
    try:
        payload = event.get('payload', {})
        
        end_date = payload.get('endDate') or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        start_date = payload.get('startDate')
        
        if not start_date:
            start_dt = datetime.datetime.utcnow() - datetime.timedelta(days=30)
            start_date = start_dt.strftime("%Y-%m-%d")
        
        section = payload.get('section', 'all')
        
        result = {"period": {"start": start_date, "end": end_date}}
        
        if section in ['all', 'usage']:
            result["usage"] = get_usage_analytics_cached(start_date, end_date)
        
        if section in ['all', 'knowledge_gaps']:
            result["knowledge_gaps"] = get_knowledge_gaps_cached(start_date, end_date)
        
        if section in ['all', 'trends']:
            result["quality_trends"] = get_quality_trends(start_date, end_date)
            result["retrieval_trends"] = get_retrieval_trends(start_date, end_date)
            result["latency_trends"] = get_latency_trends(start_date, end_date)
        
        if section in ['all', 'costs']:
            result["costs"] = compute_cost_analytics(start_date, end_date)
        
        if section in ['all', 'roi']:
            result["roi"] = calculate_roi(start_date, end_date)
        
        # 🆕 Phase 3: Predictive Insights
        if section in ['all', 'predictive']:
            result["predictive"] = generate_predictive_report(start_date, end_date)
        
        return {
            "statusCode": 200,
            "body": json.dumps({"success": True, **result})
        }
        
    except Exception as e:
        logger.error(f"Analytics error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Get Predictive Report (Standalone)
# ==========================================
def get_predictive_report(event, context):
    """Standalone predictive insights endpoint."""
    try:
        payload = event.get('payload', {})
        
        end_date = payload.get('endDate') or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        start_date = payload.get('startDate')
        
        if not start_date:
            start_dt = datetime.datetime.utcnow() - datetime.timedelta(days=30)
            start_date = start_dt.strftime("%Y-%m-%d")
        
        report = generate_predictive_report(start_date, end_date)
        
        return {
            "statusCode": 200,
            "body": json.dumps({"success": True, "predictive": report})
        }
        
    except Exception as e:
        logger.error(f"Predictive report error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Get ROI Report
# ==========================================
def get_roi_report(event, context):
    """Standalone ROI report endpoint."""
    try:
        payload = event.get('payload', {})
        
        end_date = payload.get('endDate') or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        start_date = payload.get('startDate')
        
        if not start_date:
            start_dt = datetime.datetime.utcnow() - datetime.timedelta(days=30)
            start_date = start_dt.strftime("%Y-%m-%d")
        
        roi_data = calculate_roi(start_date, end_date)
        
        return {
            "statusCode": 200,
            "body": json.dumps({"success": True, "roi": roi_data})
        }
        
    except Exception as e:
        logger.error(f"ROI report error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Refresh Analytics Cache
# ==========================================
def refresh_analytics(event, context):
    """Force-refreshes the analytics cache."""
    try:
        payload = event.get('payload', {})
        end_date = payload.get('endDate') or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        start_date = payload.get('startDate')
        
        if not start_date:
            start_dt = datetime.datetime.utcnow() - datetime.timedelta(days=30)
            start_date = start_dt.strftime("%Y-%m-%d")
        
        storage.delete(f"analytics_usage_{start_date}_{end_date}")
        storage.delete(f"analytics_knowledge_gaps_{start_date}_{end_date}_2")
        
        usage = get_usage_analytics_cached(start_date, end_date)
        gaps = get_knowledge_gaps_cached(start_date, end_date)
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "message": "Analytics cache refreshed",
                "usage_summary": usage.get("summary", {}),
                "knowledge_gap_count": len(gaps)
            })
        }
        
    except Exception as e:
        logger.error(f"Analytics refresh error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Render Analytics Dashboard
# ==========================================
def render_analytics_dashboard(event, context):
    """Renders the analytics dashboard as a Confluence macro."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <title>ContextShip Analytics Dashboard</title>
    </head>
    <body>
        <div id="root"></div>
        <script src="static/analytics-dashboard/build/static/js/main.js"></script>
    </body>
    </html>
    """