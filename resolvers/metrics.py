import os
import json
import time
import logging
import datetime
from typing import Any, Dict, List, Optional
from contextlib import contextmanager
from forge_api import storage

logger = logging.getLogger()

# ==========================================
# CONFIG
# ==========================================
METRICS_ENABLED = os.environ.get("METRICS_ENABLED", "true").lower() == "true"
METRICS_RETENTION_DAYS = int(os.environ.get("METRICS_RETENTION_DAYS", "30"))


# ==========================================
# METRIC EVENT TYPES
# ==========================================
class MetricEvent:
    """Represents a single observable event in the AI pipeline."""
    
    def __init__(
        self,
        event_type: str,
        issue_key: str,
        stream_id: str,
        data: Dict[str, Any],
        duration_ms: Optional[float] = None,
        success: bool = True,
        error: Optional[str] = None
    ):
        self.event_type = event_type
        self.issue_key = issue_key
        self.stream_id = stream_id
        self.data = data
        self.duration_ms = duration_ms
        self.success = success
        self.error = error
        self.timestamp = datetime.datetime.utcnow().isoformat() + "Z"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_type": self.event_type,
            "issue_key": self.issue_key,
            "stream_id": self.stream_id,
            "data": self.data,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error": self.error,
            "timestamp": self.timestamp
        }


# ==========================================
# TIMER CONTEXT MANAGER
# ==========================================
class StageTimer:
    """Context manager to measure stage execution time."""
    
    def __init__(self, stage_name: str):
        self.stage_name = stage_name
        self.start_time = None
        self.duration_ms = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration_ms = (time.time() - self.start_time) * 1000
        return False


# ==========================================
# METRICS COLLECTOR
# ==========================================
class MetricsCollector:
    """
    Central collector for all AI observability metrics.
    Stores metrics in Forge Storage organized by date.
    """
    
    def __init__(self, issue_key: str, stream_id: str):
        self.issue_key = issue_key
        self.stream_id = stream_id
        self.events: List[MetricEvent] = []
        self.stage_timers: Dict[str, StageTimer] = {}
    
    def start_stage(self, stage_name: str) -> StageTimer:
        """Start timing a pipeline stage."""
        timer = StageTimer(stage_name)
        self.stage_timers[stage_name] = timer
        timer.__enter__()
        return timer
    
    def end_stage(self, stage_name: str, success: bool = True, error: Optional[str] = None, data: Optional[Dict] = None):
        """End timing a stage and record the metric."""
        timer = self.stage_timers.get(stage_name)
        if not timer:
            logger.warning(f"No timer found for stage: {stage_name}")
            return
        
        timer.__exit__(None, None, None)
        
        event = MetricEvent(
            event_type=f"stage_{stage_name}",
            issue_key=self.issue_key,
            stream_id=self.stream_id,
            data=data or {},
            duration_ms=timer.duration_ms,
            success=success,
            error=error
        )
        self.events.append(event)
    
    def record_event(self, event_type: str, data: Dict[str, Any], success: bool = True, error: Optional[str] = None):
        """Record a generic event (e.g., user feedback, action execution)."""
        event = MetricEvent(
            event_type=event_type,
            issue_key=self.issue_key,
            stream_id=self.stream_id,
            data=data,
            success=success,
            error=error
        )
        self.events.append(event)
    
    def flush(self):
        """Persist all collected events to Forge Storage."""
        if not METRICS_ENABLED or not self.events:
            return
        
        try:
            today = datetime.datetime.utcnow().strftime("%Y-%m-%d")
            
            # Group events by type for easier querying
            events_by_type: Dict[str, List] = {}
            for event in self.events:
                events_by_type.setdefault(event.event_type, []).append(event.to_dict())
            
            # Store each event type separately
            for event_type, events in events_by_type.items():
                storage_key = f"metrics_{today}_{event_type}_{self.stream_id}"
                storage.set(storage_key, json.dumps({
                    "issue_key": self.issue_key,
                    "stream_id": self.stream_id,
                    "events": events,
                    "recorded_at": datetime.datetime.utcnow().isoformat() + "Z"
                }))
            
            # Store a summary index for fast dashboard queries
            summary_key = f"metrics_summary_{today}_{self.stream_id}"
            summary = self._build_summary()
            storage.set(summary_key, json.dumps(summary))
            
            logger.info(f"Flushed {len(self.events)} metric events for stream {self.stream_id}")
            
        except Exception as e:
            logger.error(f"Failed to flush metrics: {e}")
    
    def _build_summary(self) -> Dict[str, Any]:
        """Build a summary of this request's metrics for dashboard aggregation."""
        stage_durations = {}
        error_count = 0
        total_duration = 0
        
        for event in self.events:
            if event.event_type.startswith("stage_"):
                stage_name = event.event_type.replace("stage_", "")
                if event.duration_ms is not None:
                    stage_durations[stage_name] = event.duration_ms
                    total_duration += event.duration_ms
                if not event.success:
                    error_count += 1
        
        return {
            "issue_key": self.issue_key,
            "stream_id": self.stream_id,
            "total_events": len(self.events),
            "error_count": error_count,
            "total_duration_ms": total_duration,
            "stage_durations_ms": stage_durations,
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
        }


# ==========================================
# AGGREGATION & ANALYTICS
# ==========================================
def get_daily_metrics(date_str: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieves and aggregates all metrics for a given day.
    If no date provided, uses today.
    """
    if date_str is None:
        date_str = datetime.datetime.utcnow().strftime("%Y-%m-%d")
    
    # In production, you'd iterate over all summaries for the day
    # For now, we return a template showing the structure
    return {
        "date": date_str,
        "total_requests": 0,
        "avg_duration_ms": 0,
        "error_rate": 0.0,
        "feedback_positive_rate": 0.0,
        "action_execution_rate": 0.0,
        "stage_averages": {},
        "cost_estimate_usd": 0.0
    }


def detect_anomalies(date_str: str) -> List[Dict[str, Any]]:
    """
    Detects anomalies in today's metrics vs historical baseline.
    Returns a list of alerts.
    """
    alerts = []
    metrics = get_daily_metrics(date_str)
    
    # Example anomaly: Error rate spike
    if metrics.get("error_rate", 0) > 0.10:  # > 10% errors
        alerts.append({
            "severity": "high",
            "type": "error_rate_spike",
            "message": f"Error rate is {metrics['error_rate']:.1%}, above 10% threshold",
            "metric": "error_rate",
            "value": metrics["error_rate"]
        })
    
    # Example anomaly: Latency degradation
    if metrics.get("avg_duration_ms", 0) > 10000:  # > 10 seconds
        alerts.append({
            "severity": "medium",
            "type": "latency_degradation",
            "message": f"Average duration is {metrics['avg_duration_ms']:.0f}ms, above 10s threshold",
            "metric": "avg_duration_ms",
            "value": metrics["avg_duration_ms"]
        })
    
    # Example anomaly: Low feedback quality
    if metrics.get("feedback_positive_rate", 1.0) < 0.60:  # < 60% positive
        alerts.append({
            "severity": "medium",
            "type": "quality_degradation",
            "message": f"Only {metrics['feedback_positive_rate']:.1%} of feedback is positive",
            "metric": "feedback_positive_rate",
            "value": metrics["feedback_positive_rate"]
        })
    
    return alerts


def cleanup_old_metrics():
    """
    Removes metrics older than METRICS_RETENTION_DAYS.
    Should be called periodically (e.g., daily via a cron job).
    """
    cutoff_date = datetime.datetime.utcnow() - datetime.timedelta(days=METRICS_RETENTION_DAYS)
    cutoff_str = cutoff_date.strftime("%Y-%m-%d")
    
    logger.info(f"Cleaning up metrics older than {cutoff_str}")
    # In production, iterate over storage keys and delete old ones
    # Forge Storage doesn't have a native "list all keys" API, 
    # so you'd maintain a separate index of dates