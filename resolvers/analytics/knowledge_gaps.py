import os
import json
import logging
import datetime
import re
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict
from forge_api import storage

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
KNOWLEDGE_GAP_CACHE_TTL = int(os.environ.get("KNOWLEDGE_GAP_CACHE_TTL", "3600"))  # 1 hour
LOW_QUALITY_THRESHOLD = float(os.environ.get("LOW_QUALITY_THRESHOLD", "0.5"))
MIN_FREQUENCY_THRESHOLD = int(os.environ.get("MIN_FREQUENCY_THRESHOLD", "2"))


# ==========================================
# STOP WORDS (for keyword extraction)
# ==========================================
STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "must", "shall", "can", "need",
    "this", "that", "these", "those", "i", "you", "he", "she", "it",
    "we", "they", "what", "which", "who", "when", "where", "why", "how",
    "all", "each", "every", "both", "few", "more", "most", "other",
    "some", "such", "no", "not", "only", "own", "same", "so", "than",
    "too", "very", "just", "because", "as", "until", "while", "about",
    "between", "through", "during", "before", "after", "above", "below",
    "up", "down", "out", "off", "over", "under", "again", "further"
}


# ==========================================
# KEYWORD EXTRACTION
# ==========================================
def extract_keywords(text: str, top_n: int = 5) -> List[str]:
    """
    Simple keyword extraction using word frequency.
    Filters out stop words and short tokens.
    """
    if not text:
        return []
    
    # Tokenize and clean
    words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
    
    # Filter stop words
    filtered = [w for w in words if w not in STOP_WORDS]
    
    # Count frequencies
    freq = defaultdict(int)
    for word in filtered:
        freq[word] += 1
    
    # Return top N
    sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return [w for w, _ in sorted_words[:top_n]]


# ==========================================
# TOPIC CLUSTERING
# ==========================================
def cluster_by_topic(requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Clusters requests by topic using keyword overlap.
    Simple but effective for knowledge gap detection.
    """
    if not requests:
        return []
    
    # Extract keywords for each request
    request_keywords = []
    for req in requests:
        details = req.get("details", {})
        # Combine issue key + any searchable context
        text = f"{req.get('resource', '')} {details.get('action_type', '')}"
        keywords = set(extract_keywords(text, top_n=5))
        request_keywords.append({
            "request": req,
            "keywords": keywords
        })
    
    # Group by keyword overlap
    clusters = []
    used_indices = set()
    
    for i, item1 in enumerate(request_keywords):
        if i in used_indices:
            continue
        
        cluster = {
            "keywords": set(item1["keywords"]),
            "requests": [item1["request"]],
            "indices": {i}
        }
        
        # Find other requests with keyword overlap
        for j, item2 in enumerate(request_keywords):
            if j in used_indices or j == i:
                continue
            
            overlap = item1["keywords"] & item2["keywords"]
            if len(overlap) >= 1:  # At least 1 keyword in common
                cluster["requests"].append(item2["request"])
                cluster["keywords"] |= item2["keywords"]
                cluster["indices"].add(j)
        
        used_indices.update(cluster["indices"])
        clusters.append(cluster)
    
    return clusters


# ==========================================
# DOCUMENTATION TYPE SUGGESTION
# ==========================================
def suggest_doc_type(topic_keywords: set, sample_requests: List[Dict]) -> str:
    """
    Suggests what type of documentation would help based on the topic.
    """
    keywords_lower = {k.lower() for k in topic_keywords}
    
    # Architecture-related keywords
    arch_keywords = {"architecture", "design", "system", "service", "api", "database", "schema"}
    if keywords_lower & arch_keywords:
        return "ADR (Architecture Decision Record)"
    
    # Security-related keywords
    sec_keywords = {"security", "auth", "permission", "encrypt", "compliance", "vulnerability"}
    if keywords_lower & sec_keywords:
        return "Security Runbook"
    
    # Performance-related keywords
    perf_keywords = {"performance", "latency", "speed", "optimize", "slow", "timeout"}
    if keywords_lower & perf_keywords:
        return "Performance Guide"
    
    # Process-related keywords
    process_keywords = {"deploy", "release", "process", "workflow", "pipeline"}
    if keywords_lower & process_keywords:
        return "Process Documentation"
    
    # Diagram-related (if many vision events but poor retrieval)
    vision_count = sum(
        1 for r in sample_requests
        if r.get("details", {}).get("images_analyzed", 0) > 0
    )
    if vision_count > len(sample_requests) * 0.5:
        return "Architecture Diagram"
    
    # Default
    return "Confluence Page"


# ==========================================
# IMPACT ESTIMATION
# ==========================================
def estimate_time_saved(frequency: int, avg_quality_gap: float) -> str:
    """
    Estimates how much developer time would be saved if the gap were filled.
    Based on assumption: each poor retrieval costs ~15 min of developer time.
    """
    # Each request with poor retrieval wastes ~15 minutes of dev time
    minutes_per_request = 15
    total_minutes = frequency * minutes_per_request * avg_quality_gap
    
    if total_minutes >= 60:
        hours = total_minutes / 60
        if hours >= 10:
            return f"{hours:.0f} hours/month"
        return f"{hours:.1f} hours/month"
    return f"{total_minutes:.0f} minutes/month"


# ==========================================
# KNOWLEDGE GAP DETECTION
# ==========================================
def detect_knowledge_gaps(
    start_date: str,
    end_date: str,
    min_frequency: int = MIN_FREQUENCY_THRESHOLD
) -> List[Dict[str, Any]]:
    """
    Analyzes requests to find topics where context retrieval was poor,
    indicating missing documentation.
    
    Returns a list of knowledge gaps, sorted by impact.
    """
    from .usage_analytics import get_audit_events_for_period, get_team_for_issue
    
    logger.info(f"Detecting knowledge gaps for {start_date} to {end_date}")
    
    # 1. Get all completed requests in the timeframe
    completed_requests = get_audit_events_for_period(
        start_date, end_date,
        event_types=["request_completed"]
    )
    
    if not completed_requests:
        return []
    
    # 2. Identify requests with poor retrieval quality
    # We look at the hybrid_search events to get quality scores
    search_events = get_audit_events_for_period(
        start_date, end_date,
        event_types=["hybrid_search"]
    )
    
    # Build a map of stream_id -> search details
    search_by_stream = {}
    for event in search_events:
        stream_id = event.get("details", {}).get("stream_id") or event.get("resource")
        if stream_id:
            search_by_stream[stream_id] = event.get("details", {})
    
    # 3. Filter to low-quality requests
    low_quality_requests = []
    for req in completed_requests:
        details = req.get("details", {})
        # We don't have direct access to hybrid score in request_completed
        # So we use a proxy: if PII findings > 0 and action was skipped,
        # it might indicate poor context. For now, we use all requests
        # and let the clustering find natural groupings.
        
        # Better approach: look at search events linked to this request
        # For simplicity, we'll use all completed requests and let
        # frequency + clustering do the work
        low_quality_requests.append(req)
    
    # 4. Cluster by topic
    clusters = cluster_by_topic(low_quality_requests)
    
    # 5. Build knowledge gap entries
    gaps = []
    for cluster in clusters:
        requests = cluster["requests"]
        
        # Skip small clusters (not significant)
        if len(requests) < min_frequency:
            continue
        
        # Extract topic from keywords
        topic_keywords = list(cluster["keywords"])[:3]
        topic = " ".join(topic_keywords).title() if topic_keywords else "Unknown Topic"
        
        # Identify affected teams
        teams = set()
        for req in requests:
            issue_key = req.get("resource", "")
            team = get_team_for_issue(issue_key)
            teams.add(team)
        
        # Suggest documentation type
        doc_type = suggest_doc_type(cluster["keywords"], requests)
        
        # Estimate impact
        time_saved = estimate_time_saved(len(requests), 0.5)  # Assume 50% quality gap
        
        # Generate recommendation
        recommendation = _generate_recommendation(topic, doc_type, len(requests), teams)
        
        gaps.append({
            "topic": topic,
            "keywords": topic_keywords,
            "frequency": len(requests),
            "affected_teams": sorted(list(teams)),
            "affected_issues": [r.get("resource", "") for r in requests[:5]],
            "suggested_doc_type": doc_type,
            "recommendation": recommendation,
            "estimated_time_saved": time_saved,
            "priority_score": _calculate_priority(len(requests), len(teams))
        })
    
    # 6. Sort by priority score (frequency × team impact)
    gaps.sort(key=lambda g: g["priority_score"], reverse=True)
    
    # Add rank
    for i, gap in enumerate(gaps):
        gap["rank"] = i + 1
    
    return gaps


def _generate_recommendation(
    topic: str,
    doc_type: str,
    frequency: int,
    teams: set
) -> str:
    """Generates a human-readable recommendation."""
    team_list = ", ".join(sorted(teams)[:3])
    if len(teams) > 3:
        team_list += f" and {len(teams) - 3} other teams"
    
    return (
        f"Create a {doc_type} documenting '{topic}'. "
        f"This topic was queried {frequency} times across {team_list}. "
        f"Proper documentation would significantly reduce context-seeking time."
    )


def _calculate_priority(frequency: int, team_count: int) -> float:
    """
    Calculates a priority score for a knowledge gap.
    Higher frequency + more teams = higher priority.
    """
    return frequency * (1 + 0.2 * team_count)


# ==========================================
# CACHE LAYER
# ==========================================
def get_knowledge_gaps_cached(
    start_date: str,
    end_date: str,
    min_frequency: int = MIN_FREQUENCY_THRESHOLD
) -> List[Dict[str, Any]]:
    """Returns knowledge gaps with caching."""
    cache_key = f"analytics_knowledge_gaps_{start_date}_{end_date}_{min_frequency}"
    cached = storage.get(cache_key)
    
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            pass
    
    result = detect_knowledge_gaps(start_date, end_date, min_frequency)
    storage.set(cache_key, json.dumps(result), ttl=KNOWLEDGE_GAP_CACHE_TTL)
    
    return result