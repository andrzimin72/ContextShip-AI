import json
import logging
import datetime
from forge_api import storage

from security import (
    get_pii_detector,
    get_audit_logger,
    AuditEventType,
    AuditSeverity
)

logger = logging.getLogger()


# ==========================================
# FORGE FUNCTION: Scan for PII
# ==========================================
def scan_for_pii(event, context):
    """
    Forge function to scan content for PII.
    Useful for pre-flight checks before sending to external APIs.
    """
    try:
        payload = event.get('payload', {})
        content = payload.get('content', '')
        content_type = payload.get('contentType', 'text')  # "text" or "dict"
        
        detector = get_pii_detector()
        
        if content_type == "dict":
            redacted_data, report = detector.scan_dict(content if isinstance(content, dict) else json.loads(content))
            response_data = {
                "redacted_data": redacted_data,
                **report.to_dict()
            }
        else:
            report = detector.scan(content)
            response_data = report.to_dict()
        
        # Log the scan
        from security import log_audit_event
        log_audit_event(
            event_type=AuditEventType.PII_DETECTED if report.pii_detected else AuditEventType.INFO,
            actor="system",
            resource="pii_scanner",
            action="scan",
            details={
                "findings_count": report.total_findings,
                "pii_detected": report.pii_detected,
                "content_hash": report.content_hash
            }
        )
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                **response_data
            })
        }
        
    except Exception as e:
        logger.error(f"PII scan failed: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Get Audit Logs
# ==========================================
def get_audit_logs(event, context):
    """
    Forge function to retrieve audit logs with filters.
    """
    try:
        payload = event.get('payload', {})
        date = payload.get('date')
        event_type = payload.get('eventType')
        actor = payload.get('actor')
        severity = payload.get('severity')
        limit = payload.get('limit', 100)
        action = payload.get('action', 'query')  # "query", "summary", "verify"
        
        audit_logger = get_audit_logger()
        
        if action == "summary":
            result = audit_logger.get_summary(date)
        elif action == "verify":
            result = audit_logger.verify_chain(date or datetime.datetime.utcnow().strftime("%Y-%m-%d"))
        else:
            events = audit_logger.get_events(
                date=date,
                event_type=event_type,
                actor=actor,
                severity=severity,
                limit=limit
            )
            result = {"events": events, "count": len(events)}
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "data": result
            })
        }
        
    except Exception as e:
        logger.error(f"Audit log query failed: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Render Security Dashboard
# ==========================================
def render_security_dashboard(event, context):
    """Renders the security dashboard as a Confluence macro."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <title>ContextShip Security Dashboard</title>
    </head>
    <body>
        <div id="root"></div>
        <script src="static/security-dashboard/build/static/js/main.js"></script>
    </body>
    </html>
    """