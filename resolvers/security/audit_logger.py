import os
import json
import logging
import datetime
import time
import hashlib
from typing import Any, Dict, List, Optional
from forge_api import storage
from enum import Enum

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
AUDIT_LOGGING_ENABLED = os.environ.get("AUDIT_LOGGING_ENABLED", "true").lower() == "true"
AUDIT_RETENTION_DAYS = int(os.environ.get("AUDIT_RETENTION_DAYS", "90"))
AUDIT_HASH_CHAIN_ENABLED = os.environ.get("AUDIT_HASH_CHAIN_ENABLED", "true").lower() == "true"


# ==========================================
# AUDIT EVENT TYPES
# ==========================================
class AuditEventType(Enum):
    # Pipeline events
    REQUEST_RECEIVED = "request_received"
    REQUEST_COMPLETED = "request_completed"
    REQUEST_FAILED = "request_failed"
    
    # Retrieval events
    GRAPHRAG_QUERY = "graphrag_query"
    VECTOR_SEARCH = "vector_search"
    HYBRID_SEARCH = "hybrid_search"
    
    # AI events
    LLM_CALL = "llm_call"
    VISION_ANALYSIS = "vision_analysis"
    ACTION_DECISION = "action_decision"
    ACTION_EXECUTED = "action_executed"
    ACTION_SKIPPED = "action_skipped"
    
    # Security events
    PII_DETECTED = "pii_detected"
    PII_REDACTED = "pii_redacted"
    ACCESS_DENIED = "access_denied"
    
    # User events
    FEEDBACK_SUBMITTED = "feedback_submitted"
    
    # System events
    CONFIG_CHANGED = "config_changed"
    DEPLOYMENT = "deployment"


class AuditSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


# ==========================================
# AUDIT EVENT
# ==========================================
class AuditEvent:
    """A single audit log entry."""
    
    def __init__(
        self,
        event_type: AuditEventType,
        actor: str,
        resource: str,
        action: str,
        details: Optional[Dict[str, Any]] = None,
        severity: AuditSeverity = AuditSeverity.INFO,
        previous_hash: Optional[str] = None
    ):
        self.event_id = f"audit_{int(time.time() * 1000)}_{hashlib.sha256(str(time.time()).encode()).hexdigest()[:8]}"
        self.event_type = event_type.value
        self.actor = actor
        self.resource = resource
        self.action = action
        self.details = details or {}
        self.severity = severity.value
        self.timestamp = datetime.datetime.utcnow().isoformat() + "Z"
        
        # Hash chain for tamper detection
        self.previous_hash = previous_hash or "0" * 64
        self.hash = self._compute_hash()
    
    def _compute_hash(self) -> str:
        """Compute a hash of this event for tamper detection."""
        content = (
            f"{self.event_id}|"
            f"{self.event_type}|"
            f"{self.actor}|"
            f"{self.resource}|"
            f"{self.action}|"
            f"{json.dumps(self.details, sort_keys=True)}|"
            f"{self.severity}|"
            f"{self.timestamp}|"
            f"{self.previous_hash}"
        )
        return hashlib.sha256(content.encode()).hexdigest()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "actor": self.actor,
            "resource": self.resource,
            "action": self.action,
            "details": self.details,
            "severity": self.severity,
            "timestamp": self.timestamp,
            "previous_hash": self.previous_hash,
            "hash": self.hash
        }


# ==========================================
# AUDIT LOGGER
# ==========================================
class AuditLogger:
    """
    Immutable audit logger with hash chaining for tamper detection.
    Stores audit events in Forge Storage.
    """
    
    def __init__(self):
        self._last_hash = None
    
    def log(
        self,
        event_type: AuditEventType,
        actor: str,
        resource: str,
        action: str,
        details: Optional[Dict[str, Any]] = None,
        severity: AuditSeverity = AuditSeverity.INFO
    ) -> Optional[AuditEvent]:
        """
        Log an audit event.
        
        Args:
            event_type: Type of event
            actor: Who performed the action (user ID, system, etc.)
            resource: What resource was affected
            action: What action was taken
            details: Additional context
            severity: Event severity level
        
        Returns:
            The created AuditEvent, or None if logging is disabled
        """
        if not AUDIT_LOGGING_ENABLED:
            return None
        
        try:
            # Get the previous hash for chaining
            previous_hash = self._get_last_hash() if AUDIT_HASH_CHAIN_ENABLED else None
            
            event = AuditEvent(
                event_type=event_type,
                actor=actor,
                resource=resource,
                action=action,
                details=details,
                severity=severity,
                previous_hash=previous_hash
            )
            
            # Store the event
            storage_key = f"audit_{event.timestamp[:10]}_{event.event_id}"
            storage.set(storage_key, json.dumps(event.to_dict()))
            
            # Update the last hash
            if AUDIT_HASH_CHAIN_ENABLED:
                storage.set("audit_last_hash", event.hash)
                self._last_hash = event.hash
            
            # Update the daily index
            self._update_daily_index(event)
            
            logger.debug(f"Audit event logged: {event.event_type} by {event.actor}")
            
            return event
            
        except Exception as e:
            logger.error(f"Failed to log audit event: {e}")
            return None
    
    def _get_last_hash(self) -> str:
        """Get the hash of the last audit event for chaining."""
        if self._last_hash:
            return self._last_hash
        
        last_hash = storage.get("audit_last_hash")
        if last_hash:
            self._last_hash = last_hash
            return last_hash
        
        return "0" * 64
    
    def _update_daily_index(self, event: AuditEvent):
        """Update the daily index for fast querying."""
        date_str = event.timestamp[:10]  # YYYY-MM-DD
        index_key = f"audit_index_{date_str}"
        
        index_raw = storage.get(index_key)
        index = json.loads(index_raw) if index_raw else {"events": [], "count": 0}
        
        index["events"].append({
            "event_id": event.event_id,
            "event_type": event.event_type,
            "actor": event.actor,
            "severity": event.severity,
            "timestamp": event.timestamp
        })
        index["count"] += 1
        
        storage.set(index_key, json.dumps(index))
    
    def get_events(
        self,
        date: Optional[str] = None,
        event_type: Optional[str] = None,
        actor: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Query audit events with filters.
        
        Args:
            date: Filter by date (YYYY-MM-DD)
            event_type: Filter by event type
            actor: Filter by actor
            severity: Filter by severity
            limit: Max number of events to return
        
        Returns:
            List of audit event dictionaries
        """
        try:
            date_str = date or datetime.datetime.utcnow().strftime("%Y-%m-%d")
            index_key = f"audit_index_{date_str}"
            
            index_raw = storage.get(index_key)
            if not index_raw:
                return []
            
            index = json.loads(index_raw)
            events = []
            
            for event_info in index.get("events", []):
                # Apply filters
                if event_type and event_info.get("event_type") != event_type:
                    continue
                if actor and event_info.get("actor") != actor:
                    continue
                if severity and event_info.get("severity") != severity:
                    continue
                
                # Fetch full event
                event_key = f"audit_{date_str}_{event_info['event_id']}"
                event_raw = storage.get(event_key)
                if event_raw:
                    events.append(json.loads(event_raw))
                
                if len(events) >= limit:
                    break
            
            return events
            
        except Exception as e:
            logger.error(f"Failed to get audit events: {e}")
            return []
    
    def verify_chain(self, date: str) -> Dict[str, Any]:
        """
        Verify the integrity of the audit log hash chain for a given date.
        Returns verification results.
        """
        try:
            events = self.get_events(date=date, limit=10000)
            
            if not events:
                return {"valid": True, "message": "No events to verify", "count": 0}
            
            # Sort by timestamp
            events.sort(key=lambda e: e.get("timestamp", ""))
            
            broken_links = []
            previous_hash = "0" * 64
            
            for event in events:
                expected_previous = event.get("previous_hash")
                if expected_previous != previous_hash:
                    broken_links.append({
                        "event_id": event.get("event_id"),
                        "expected_previous": previous_hash[:16] + "...",
                        "actual_previous": expected_previous[:16] + "..."
                    })
                
                # Verify the event's own hash
                recomputed = AuditEvent(
                    event_type=AuditEventType(event["event_type"]),
                    actor=event["actor"],
                    resource=event["resource"],
                    action=event["action"],
                    details=event.get("details", {}),
                    severity=AuditSeverity(event.get("severity", "info")),
                    previous_hash=previous_hash
                )
                
                if recomputed.hash != event.get("hash"):
                    broken_links.append({
                        "event_id": event.get("event_id"),
                        "issue": "Hash mismatch - event may have been tampered with"
                    })
                
                previous_hash = event.get("hash")
            
            return {
                "valid": len(broken_links) == 0,
                "message": "Chain is intact" if not broken_links else f"{len(broken_links)} broken links detected",
                "count": len(events),
                "broken_links": broken_links
            }
            
        except Exception as e:
            logger.error(f"Chain verification failed: {e}")
            return {"valid": False, "message": f"Verification error: {str(e)}", "count": 0}
    
    def get_summary(self, date: Optional[str] = None) -> Dict[str, Any]:
        """Get a summary of audit events for a given date."""
        events = self.get_events(date=date, limit=10000)
        
        if not events:
            return {"total": 0, "by_type": {}, "by_severity": {}, "by_actor": {}}
        
        by_type = {}
        by_severity = {}
        by_actor = {}
        
        for event in events:
            event_type = event.get("event_type", "unknown")
            severity = event.get("severity", "info")
            actor = event.get("actor", "unknown")
            
            by_type[event_type] = by_type.get(event_type, 0) + 1
            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_actor[actor] = by_actor.get(actor, 0) + 1
        
        return {
            "total": len(events),
            "by_type": by_type,
            "by_severity": by_severity,
            "by_actor": by_actor,
            "date": date or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        }


# ==========================================
# SHARED INSTANCE
# ==========================================
_audit_logger = None


def get_audit_logger() -> AuditLogger:
    """Get the shared audit logger instance."""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


def log_audit_event(
    event_type: AuditEventType,
    actor: str,
    resource: str,
    action: str,
    details: Optional[Dict[str, Any]] = None,
    severity: AuditSeverity = AuditSeverity.INFO
) -> Optional[AuditEvent]:
    """Convenience function to log an audit event."""
    return get_audit_logger().log(event_type, actor, resource, action, details, severity)