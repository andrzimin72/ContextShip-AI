"""
Relevance Scorer

Computes a relevance score (0-1) for a content change, from the perspective
of a specific user. Factors:

  - Recency: how recently did the user retrieve this context?
  - Breadth: how many users retrieved this node? (wider impact = more important)
  - Magnitude: how much of the content changed?

The score is compared against the user's threshold to decide whether to notify.
"""

import logging
import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger()


# ==========================================
# WEIGHTS (tune these based on user feedback)
# ==========================================
WEIGHT_RECENCY = 0.40
WEIGHT_BREADTH = 0.25
WEIGHT_MAGNITUDE = 0.35


# ==========================================
# INDIVIDUAL FACTOR SCORERS
# ==========================================

def score_recency(last_seen_at: Optional[str]) -> float:
    """
    Scores how recently the user retrieved this context.
    
    - Last 24 hours: 1.0
    - Last 7 days: 0.8
    - Last 30 days: 0.5
    - Last 90 days: 0.2
    - Older / unknown: 0.0
    """
    if not last_seen_at:
        return 0.0
    
    try:
        last_seen = datetime.datetime.fromisoformat(last_seen_at.replace("Z", "+00:00"))
        now = datetime.datetime.now(datetime.timezone.utc)
        age_hours = (now - last_seen).total_seconds() / 3600
    except (ValueError, TypeError):
        return 0.0
    
    if age_hours < 24:
        return 1.0
    elif age_hours < 24 * 7:
        return 0.8
    elif age_hours < 24 * 30:
        return 0.5
    elif age_hours < 24 * 90:
        return 0.2
    else:
        return 0.0


def score_breadth(users_who_retrieved: List[str]) -> float:
    """
    Scores how many users retrieved this node.
    
    More users = broader impact = higher score.
    Caps at 10 users (score = 1.0).
    """
    n = len(users_who_retrieved) if users_who_retrieved else 0
    if n == 0:
        return 0.0
    return min(1.0, n / 10.0)


def score_magnitude(change_magnitude: float) -> float:
    """
    Scores how much of the content changed.
    
    - 0% changed: 0.0 (shouldn't happen, but defensive)
    - 1-10% changed: 0.3 (minor tweak, probably not worth notifying)
    - 10-30% changed: 0.6 (meaningful change)
    - 30-70% changed: 0.85 (significant rewrite)
    - 70%+ changed: 1.0 (complete overhaul)
    """
    if change_magnitude <= 0:
        return 0.0
    elif change_magnitude < 0.10:
        return 0.3
    elif change_magnitude < 0.30:
        return 0.6
    elif change_magnitude < 0.70:
        return 0.85
    else:
        return 1.0


# ==========================================
# COMPOSITE SCORER
# ==========================================

def compute_relevance_score(
    last_seen_at: Optional[str],
    users_who_retrieved: List[str],
    change_magnitude: float,
    weights: Optional[Dict[str, float]] = None
) -> Dict[str, Any]:
    """
    Computes the composite relevance score for a change.
    
    Returns a dict with:
      - score: float 0-1
      - factors: breakdown of individual scores
      - explanation: human-readable summary
    """
    w = weights or {
        "recency": WEIGHT_RECENCY,
        "breadth": WEIGHT_BREADTH,
        "magnitude": WEIGHT_MAGNITUDE,
    }
    
    recency = score_recency(last_seen_at)
    breadth = score_breadth(users_who_retrieved)
    magnitude = score_magnitude(change_magnitude)
    
    score = (
        w["recency"] * recency +
        w["breadth"] * breadth +
        w["magnitude"] * magnitude
    )
    
    # Build explanation
    factors_summary = []
    if recency >= 0.8:
        factors_summary.append("recently retrieved")
    if breadth >= 0.5:
        factors_summary.append(f"retrieved by {len(users_who_retrieved)} users")
    if magnitude >= 0.6:
        factors_summary.append(f"significant change ({change_magnitude*100:.0f}%)")
    
    if not factors_summary:
        explanation = "Low-impact change"
    else:
        explanation = "Relevant because: " + ", ".join(factors_summary)
    
    return {
        "score": round(score, 3),
        "factors": {
            "recency": round(recency, 3),
            "breadth": round(breadth, 3),
            "magnitude": round(magnitude, 3),
        },
        "weights": w,
        "explanation": explanation,
    }


# ==========================================
# PER-USER SCORING
# ==========================================

def compute_user_relevance(
    user_account_id: str,
    node_data: Dict[str, Any],
    change_magnitude: float,
    user_issue_keys: List[str]
) -> Dict[str, Any]:
    """
    Computes relevance score for a specific user, considering only
    the issues that user has actually retrieved.
    
    This prevents notifying users about changes to nodes they've never seen.
    """
    # Find which of this user's issues reference this node
    node_issue_keys = set(node_data.get("issue_keys", []))
    user_affected_issues = [
        ik for ik in user_issue_keys if ik in node_issue_keys
    ]
    
    if not user_affected_issues:
        # User has no issues referencing this node — shouldn't notify
        return {
            "score": 0.0,
            "should_notify": False,
            "affected_issues": [],
            "factors": {},
            "explanation": "No affected issues for this user",
        }
    
    # Use the most recent "last seen" timestamp for this user's issues
    # For simplicity, use the node's last_seen_at (which reflects the most
    # recent retrieval by anyone). In a more sophisticated version, we'd
    # track per-user last-seen timestamps.
    last_seen_at = node_data.get("last_seen_at")
    
    result = compute_relevance_score(
        last_seen_at=last_seen_at,
        users_who_retrieved=node_data.get("users_who_retrieved", []),
        change_magnitude=change_magnitude,
    )
    
    result["should_notify"] = True  # Caller checks against threshold
    result["affected_issues"] = user_affected_issues
    
    return result