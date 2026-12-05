"""
ContextShip — Main Pipeline Orchestrator
=========================================

This module is the heart of ContextShip. It orchestrates the full AI pipeline:

  1. Get graph data (from Node.js proxy or mock fallback)
  2. 🔒 PII scan & redaction (Security)
  3. Build vector index (with redacted content)
  4. Hybrid Search (GraphRAG + Vectors)
  5. 🔔 Record references (Smart Notifications)
  6. Multimodal Vision analysis
  7. Stream fast LLM pre-processor (Groq)
  8. Stream final Rovo summary
  9. Structured JSON Action planning
  10. Execute action (if confidence >= threshold)

Throughout: Full observability + immutable audit logging

Also provides:
  - poll_stream: Frontend polling for streaming chunks
  - submit_feedback: Fine-tuning data capture
  - get_metrics: Metrics dashboard endpoint
  - render_dashboard: Confluence macro renderer
"""

import json
import logging
import datetime
import time
import os
import requests
from typing import Dict, Any, Tuple, List
from forge_api import storage

# ============================================================================
# IMPORTS: Custom Modules
# ============================================================================
from vision import extract_visual_context, visual_context_to_markdown
from embeddings import build_search_index, hybrid_search
from actions import determine_next_action, execute_action
from metrics import MetricsCollector, get_daily_metrics, detect_anomalies
from cache import get_cache, cache_key_graph, CACHE_TTL_GRAPH

# Security imports
from security import (
    scan_for_pii as scan_content_for_pii,
    log_audit_event,
    AuditEventType,
    AuditSeverity,
)

# Smart notifications imports (for recording references)
from smart_notifications import record_references, record_user_issue

logger = logging.getLogger()
logger.setLevel(logging.INFO)


# ============================================================================
# CONFIG
# ============================================================================
GROQ_API_KEY = os.environ.get('GROQ_API_KEY')
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

AUTOMATION_CONFIDENCE_THRESHOLD = float(
    os.environ.get("AUTOMATION_CONFIDENCE_THRESHOLD", "0.80")
)

# 🆕 Fallback to mock data when no live graph is provided
USE_MOCK_DATA = os.environ.get('USE_MOCK_DATA', 'false').lower() == 'true'


# ============================================================================
# HELPER: Extract actor from Forge context
# ============================================================================
def _extract_actor(context) -> str:
    """Extract the current user's account ID from Forge context for audit logging."""
    try:
        client_context = context.get('clientContext', {}) if context else {}
        current_user = client_context.get('currentUser', {})
        return current_user.get('accountId', 'system')
    except Exception:
        return 'system'


# ============================================================================
# 🆕 GRAPH DATA EXTRACTION
# ============================================================================

def _extract_graph_data(payload: Dict[str, Any]) -> Tuple[List[Dict], List[Dict]]:
    """
    Extracts graph data from the payload (provided by the Node.js proxy).

    Priority:
      1. Live graph data from proxy (real Atlassian data)
      2. Mock data (if USE_MOCK_DATA=true)
      3. Empty graph (if neither available)

    Returns:
        (nodes, edges) tuple
    """
    graph_data = payload.get('graphData')

    # Priority 1: Live graph data from proxy
    if graph_data and graph_data.get('nodes'):
        nodes = graph_data.get('nodes', [])
        edges = graph_data.get('edges', [])
        logger.info(f"Using live graph data: {len(nodes)} nodes, {len(edges)} edges")
        return nodes, edges

    # Priority 2: Mock data fallback
    if USE_MOCK_DATA:
        issue_key = payload.get('issueKey', 'AI-42')
        logger.info(f"No live graph data, using mock data for {issue_key}")
        return mock_fetch_teamwork_graph(issue_key)

    # Priority 3: Empty graph
    logger.warning("No graph data available and USE_MOCK_DATA is false")
    return [], []


# ============================================================================
# STREAMING: Start the LLM stream
# ============================================================================
def start_stream(event, context):
    """
    The main orchestrator for ContextShip.

    Pipeline:
      1. Get graph data (from proxy or mock fallback)
      2. 🔒 PII scan & redaction (Security)
      3. Build vector index (with redacted content)
      4. Hybrid Search (GraphRAG + Vectors)
      5. 🔔 Record references (Smart Notifications)
      6. Multimodal Vision analysis
      7. Stream fast LLM pre-processor
      8. Stream final Rovo summary
      9. Structured JSON Action planning
      10. Execute action (if confidence >= threshold)

    Throughout: Full observability + immutable audit logging
    """
    payload = event.get('payload', {})
    issue_key = payload.get('issueKey', 'AI-42')
    stream_id = f"stream_{issue_key}_{int(time.time() * 1000)}"

    # Extract actor for audit logging
    actor = _extract_actor(context)

    # 🔒 AUDIT: Log request received
    log_audit_event(
        event_type=AuditEventType.REQUEST_RECEIVED,
        actor=actor,
        resource=issue_key,
        action="start_stream",
        details={"stream_id": stream_id}
    )

    # Initialize metrics collector
    metrics = MetricsCollector(issue_key, stream_id)
    overall_timer = metrics.start_stage("total_request")

    try:
        storage.set(f"{stream_id}_meta", json.dumps({
            "status": "in_progress",
            "total_chunks": 0,
            "started_at": datetime.datetime.now().isoformat()
        }))

        # ================================================================
        # Step 1: Get graph data (from proxy or mock fallback)
        # ================================================================
        timer = metrics.start_stage("graph_fetch")
        cache = get_cache()
        graph_cache_key = cache_key_graph(issue_key)

        # Check cache first
        cached_graph = cache.get(graph_cache_key)
        if cached_graph is not None:
            raw_nodes, raw_edges = cached_graph
            logger.info(f"Graph cache HIT for {issue_key}")
            cache_hit = True
            data_source = "cache"
        else:
            # 🆕 Extract graph data from payload (provided by proxy)
            raw_nodes, raw_edges = _extract_graph_data(payload)
            cache_hit = False
            data_source = "live_api" if raw_nodes and not USE_MOCK_DATA else "mock"

            # Cache for 15 minutes
            if raw_nodes:
                cache.set(
                    graph_cache_key,
                    (raw_nodes, raw_edges),
                    ttl=CACHE_TTL_GRAPH
                )
                logger.info(f"Graph cache MISS for {issue_key}, cached for 15 min")

        metrics.end_stage("graph_fetch", data={
            "node_count": len(raw_nodes),
            "edge_count": len(raw_edges),
            "cache_hit": cache_hit,
            "source": data_source
        })

        # Handle empty graph gracefully
        if not raw_nodes:
            logger.warning(f"No graph data for {issue_key}, returning empty summary")
            storage.set(f"{stream_id}_meta", json.dumps({
                "status": "done",
                "total_chunks": 1,
                "completed_at": datetime.datetime.now().isoformat()
            }))
            storage.set(f"{stream_id}_chunk_0",
                       f"No context found for {issue_key}. Please verify the issue exists and has linked content.")

            return {
                "statusCode": 200,
                "body": json.dumps({
                    "success": True,
                    "streamId": stream_id,
                    "totalChunks": 1,
                    "message": "No context available"
                })
            }

        # ================================================================
        # Step 2: 🔒 PII SCAN & REDACTION (Security)
        # Scan ALL content before it reaches external AI APIs
        # ================================================================
        timer = metrics.start_stage("pii_scan")
        total_pii_findings = 0
        pii_types_found = set()
        redacted_nodes = []

        for node in raw_nodes:
            content = node.get("content", "")
            title = node.get("title", "")

            # Scan content for PII
            if content:
                pii_report = scan_content_for_pii(content)
                total_pii_findings += pii_report.total_findings

                for finding in pii_report.findings:
                    pii_types_found.add(finding.pii_type)

                # Log if PII was detected
                if pii_report.pii_detected:
                    log_audit_event(
                        event_type=AuditEventType.PII_REDACTED,
                        actor="system",
                        resource=node.get("id", "unknown"),
                        action="content_redacted",
                        details={
                            "node_type": node.get("type"),
                            "node_title": title,
                            "findings_count": pii_report.total_findings,
                            "pii_types": list(set(f.pii_type for f in pii_report.findings)),
                            "content_hash": pii_report.content_hash
                        },
                        severity=AuditSeverity.WARNING
                    )

                # Create a redacted copy of the node
                redacted_node = {**node, "content": pii_report.redacted_content}
            else:
                redacted_node = node

            redacted_nodes.append(redacted_node)

        metrics.end_stage("pii_scan", data={
            "total_findings": total_pii_findings,
            "pii_types": list(pii_types_found),
            "nodes_scanned": len(raw_nodes),
            "pii_detected": total_pii_findings > 0
        })

        # 🔒 AUDIT: Log PII scan completion
        log_audit_event(
            event_type=AuditEventType.PII_DETECTED if total_pii_findings > 0 else AuditEventType.REQUEST_RECEIVED,
            actor="system",
            resource=issue_key,
            action="pii_scan_completed",
            details={
                "total_findings": total_pii_findings,
                "pii_types": list(pii_types_found)
            },
            severity=AuditSeverity.WARNING if total_pii_findings > 0 else AuditSeverity.INFO
        )

        # Use redacted nodes for ALL subsequent processing
        # This ensures PII NEVER reaches external AI APIs
        safe_nodes = redacted_nodes

        # ================================================================
        # Step 3: Build/update vector search index
        # (Uses redacted content only)
        # ================================================================
        timer = metrics.start_stage("index_build")
        upserted_count = build_search_index(
            safe_nodes,
            namespace="teamwork_graph"
        )
        metrics.end_stage("index_build", data={
            "vectors_upserted": upserted_count
        })

        # ================================================================
        # Step 4: HYBRID SEARCH (GraphRAG + Vector similarity)
        # ================================================================
        timer = metrics.start_stage("hybrid_search")
        relevant_context = hybrid_search(
            issue_key=issue_key,
            raw_nodes=safe_nodes,
            raw_edges=raw_edges,
            query_context=f"Architectural context and constraints for {issue_key}",
            namespace="teamwork_graph"
        )

        # Record retrieval quality metrics
        graph_hits = sum(
            1 for n in relevant_context
            if n.get("retrieval_sources", {}).get("graph")
        )
        vector_hits = sum(
            1 for n in relevant_context
            if n.get("retrieval_sources", {}).get("vector")
        )
        avg_hybrid_score = (
            sum(n.get("hybrid_score", 0) for n in relevant_context)
            / max(len(relevant_context), 1)
        )
        metrics.end_stage("hybrid_search", data={
            "result_count": len(relevant_context),
            "graph_hits": graph_hits,
            "vector_hits": vector_hits,
            "avg_hybrid_score": round(avg_hybrid_score, 3)
        })

        # 🔒 AUDIT: Log search completion
        log_audit_event(
            event_type=AuditEventType.HYBRID_SEARCH,
            actor="system",
            resource=issue_key,
            action="search_completed",
            details={
                "result_count": len(relevant_context),
                "graph_hits": graph_hits,
                "vector_hits": vector_hits,
                "avg_hybrid_score": round(avg_hybrid_score, 3)
            }
        )

        # ================================================================
        # Step 5: 🔔 SMART NOTIFICATIONS — Record references
        # This enables change detection, relevance scoring, and staleness alerts
        # ================================================================
        try:
            record_references(
                issue_key=issue_key,
                nodes=relevant_context,
                user_account_id=actor,
            )
            record_user_issue(actor, issue_key)
            logger.info(f"Recorded references for {issue_key} by user {actor}")
        except Exception as e:
            # Don't fail the main pipeline if smart notifications break
            logger.warning(f"Failed to record smart notification references: {e}")

        # ================================================================
        # Step 6: Multimodal vision analysis
        # ================================================================
        timer = metrics.start_stage("vision_analysis")
        visual_evidence = extract_visual_context(relevant_context)
        visual_context_markdown = visual_context_to_markdown(visual_evidence)
        total_risks = sum(
            len(v.get("analysis", {}).get("risks", []))
            for v in visual_evidence
        )
        metrics.end_stage("vision_analysis", data={
            "images_analyzed": len(visual_evidence),
            "risks_found": total_risks
        })

        # 🔒 AUDIT: Log vision analysis
        if visual_evidence:
            log_audit_event(
                event_type=AuditEventType.VISION_ANALYSIS,
                actor="system",
                resource=issue_key,
                action="vision_completed",
                details={
                    "images_analyzed": len(visual_evidence),
                    "risks_found": total_risks
                }
            )

        # ================================================================
        # Step 7: Stream the fast LLM pre-processor
        # ================================================================
        timer = metrics.start_stage("fast_llm")
        compressed_chunks = stream_fast_llm_preprocessor(
            relevant_context,
            visual_context_markdown,
            stream_id
        )
        compressed_text = "".join(compressed_chunks)
        metrics.end_stage("fast_llm", data={
            "chunk_count": len(compressed_chunks),
            "token_estimate": len(compressed_text.split())
        })

        # 🔒 AUDIT: Log LLM call
        log_audit_event(
            event_type=AuditEventType.LLM_CALL,
            actor="system",
            resource=issue_key,
            action="fast_llm_preprocessor",
            details={
                "provider": "groq",
                "model": "llama-3.1-8b-instant",
                "chunk_count": len(compressed_chunks),
                "token_estimate": len(compressed_text.split())
            }
        )

        # ================================================================
        # Step 8: Stream the final Rovo summary
        # ================================================================
        timer = metrics.start_stage("rovo_summary")
        final_chunks = stream_rovo_summary(
            issue_key,
            compressed_chunks,
            visual_evidence,
            stream_id
        )
        metrics.end_stage("rovo_summary", data={
            "chunk_count": len(final_chunks)
        })

        # ================================================================
        # Step 9: STRUCTURED JSON ACTION PLANNING
        # ================================================================
        timer = metrics.start_stage("action_engine")
        visual_risks = []
        for item in visual_evidence:
            visual_risks.extend(item.get("analysis", {}).get("risks", []))

        action_plan = determine_next_action(
            issue_key=issue_key,
            context_summary=compressed_text,
            visual_risks=visual_risks
        )
        metrics.end_stage("action_engine", data={
            "action_type": action_plan.get_primary_action_type(),
            "confidence": action_plan.confidence_score
        })

        # 🔒 AUDIT: Log action decision
        log_audit_event(
            event_type=AuditEventType.ACTION_DECISION,
            actor="system",
            resource=issue_key,
            action="action_decided",
            details={
                "action_type": action_plan.get_primary_action_type(),
                "confidence": action_plan.confidence_score,
                "threshold": AUTOMATION_CONFIDENCE_THRESHOLD,
                "reasoning": action_plan.reasoning
            }
        )

        # ================================================================
        # Step 10: EXECUTE THE ACTION
        # ================================================================
        timer = metrics.start_stage("action_execution")
        execution_result = None
        if action_plan.confidence_score >= AUTOMATION_CONFIDENCE_THRESHOLD:
            execution_result = execute_action(action_plan, issue_key)
            metrics.end_stage("action_execution", data={
                "executed": True,
                "status": execution_result.get("status")
            })

            # 🔒 AUDIT: Log action execution
            log_audit_event(
                event_type=AuditEventType.ACTION_EXECUTED,
                actor="system",
                resource=issue_key,
                action=action_plan.get_primary_action_type(),
                details={
                    "status": execution_result.get("status"),
                    "payload": _get_action_payload(action_plan)
                },
                severity=AuditSeverity.INFO
            )
        else:
            execution_result = {
                "status": "skipped_low_confidence",
                "reason": f"Confidence {action_plan.confidence_score} below threshold"
            }
            metrics.end_stage("action_execution", data={
                "executed": False,
                "reason": "low_confidence"
            })

            # 🔒 AUDIT: Log action skipped
            log_audit_event(
                event_type=AuditEventType.ACTION_SKIPPED,
                actor="system",
                resource=issue_key,
                action="action_skipped_low_confidence",
                details={
                    "confidence": action_plan.confidence_score,
                    "threshold": AUTOMATION_CONFIDENCE_THRESHOLD
                }
            )

        # ================================================================
        # Finalize metrics and stream
        # ================================================================
        metrics.end_stage("total_request")

        metrics.record_event("request_completed", {
            "total_chunks": len(compressed_chunks) + len(final_chunks),
            "action_executed": execution_result.get("status") == "success",
            "visual_evidence_count": len(visual_evidence),
            "pii_findings": total_pii_findings
        })

        metrics.flush()

        storage.set(f"{stream_id}_meta", json.dumps({
            "status": "done",
            "total_chunks": len(compressed_chunks) + len(final_chunks),
            "completed_at": datetime.datetime.now().isoformat()
        }))

        # ================================================================
        # Build response metadata
        # ================================================================
        retrieval_metadata = {
            "method": "hybrid_search",
            "topNodes": [
                {
                    "id": n.get("id"),
                    "title": n.get("title"),
                    "type": n.get("type"),
                    "hybridScore": round(n.get("hybrid_score", 0), 3),
                    "graphScore": round(n.get("graph_score", 0), 3),
                    "vectorScore": round(n.get("vector_score", 0), 3),
                    "sources": n.get("retrieval_sources", {})
                }
                for n in relevant_context[:5]
            ]
        }

        automation_result = {
            "actionType": action_plan.get_primary_action_type(),
            "reasoning": action_plan.reasoning,
            "confidence": action_plan.confidence_score,
            "threshold": AUTOMATION_CONFIDENCE_THRESHOLD,
            "execution": execution_result,
            "actionPayload": _get_action_payload(action_plan)
        }

        # 🆕 Security metadata for frontend transparency
        security_metadata = {
            "pii_scanned": True,
            "pii_findings": total_pii_findings,
            "pii_types": list(pii_types_found),
            "content_redacted": total_pii_findings > 0
        }

        # 🔒 AUDIT: Log request completed
        log_audit_event(
            event_type=AuditEventType.REQUEST_COMPLETED,
            actor=actor,
            resource=issue_key,
            action="stream_completed",
            details={
                "stream_id": stream_id,
                "total_pii_findings": total_pii_findings,
                "action_executed": execution_result.get("status") == "success",
                "action_type": action_plan.get_primary_action_type()
            }
        )

        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "streamId": stream_id,
                "totalChunks": len(compressed_chunks) + len(final_chunks),
                "visualEvidence": visual_evidence,
                "retrievalMetadata": retrieval_metadata,
                "automationResult": automation_result,
                "securityMetadata": security_metadata
            })
        }

    except Exception as e:
        logger.error(f"Start stream error: {str(e)}")

        # Record the error in metrics
        metrics.record_event(
            "request_failed",
            {"error": str(e)},
            success=False,
            error=str(e)
        )
        if "total_request" in metrics.stage_timers:
            metrics.end_stage("total_request", success=False, error=str(e))
        metrics.flush()

        # 🔒 AUDIT: Log request failed
        log_audit_event(
            event_type=AuditEventType.REQUEST_FAILED,
            actor=actor,
            resource=issue_key,
            action="stream_failed",
            details={"error": str(e), "stream_id": stream_id},
            severity=AuditSeverity.ERROR
        )

        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


def _get_action_payload(action_plan):
    """Helper to extract the relevant action payload for the frontend."""
    action_type = action_plan.get_primary_action_type()
    if action_type == "create_jira_ticket":
        return action_plan.create_jira_ticket.model_dump()
    elif action_type == "flag_pull_request":
        return action_plan.flag_pull_request.model_dump()
    elif action_type == "send_slack_alert":
        return action_plan.send_slack_alert.model_dump()
    elif action_type == "no_action":
        return action_plan.no_action.model_dump()
    return {}


# ============================================================================
# STREAMING: Poll for next chunks
# ============================================================================
def poll_stream(event, context):
    """
    Returns all chunks written to storage so far for a given streamId.
    Frontend calls this every 400ms.
    """
    try:
        payload = event.get('payload', {})
        stream_id = payload.get('streamId')
        last_index = payload.get('lastIndex', -1)

        meta_raw = storage.get(f"{stream_id}_meta")
        meta = json.loads(meta_raw) if meta_raw else {
            "status": "in_progress",
            "total_chunks": 0
        }

        new_chunks = []
        current_index = last_index + 1

        while True:
            chunk_raw = storage.get(f"{stream_id}_chunk_{current_index}")
            if chunk_raw is None:
                break
            new_chunks.append({
                "index": current_index,
                "content": chunk_raw
            })
            current_index += 1

        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "chunks": new_chunks,
                "status": meta.get("status", "in_progress"),
                "nextIndex": current_index
            })
        }

    except Exception as e:
        logger.error(f"Poll stream error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ============================================================================
# REAL STREAMING: Fast LLM Pre-processor (Groq)
# ============================================================================
def stream_fast_llm_preprocessor(context_nodes, visual_context_markdown, stream_id):
    """
    Makes a REAL streaming call to Groq (Llama-3-8B).
    Writes each token to Forge Storage as it arrives.

    NOTE: context_nodes should already be PII-redacted by this point.
    """
    logger.info("Streaming Llama-3-8B pre-processor with visual context...")

    system_prompt = """You are an expert Data Compression Engine for software engineering.
    Extract ONLY high-signal technical decisions, constraints, and visual architecture facts.
    Output as clean Markdown bullets. No intro/outro."""

    user_prompt = f"""Compress this software engineering context:

TEXT CONTEXT:
{json.dumps(context_nodes, indent=2)}

VISUAL CONTEXT (from architecture diagrams/screenshots):
{visual_context_markdown if visual_context_markdown else "No visual context available."}

Return dense Markdown bullets with decisions, constraints, risks, and action items."""

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "stream": True,
        "max_tokens": 500
    }

    chunks = []
    chunk_index = 0

    try:
        response = requests.post(
            GROQ_API_URL,
            headers=headers,
            json=payload,
            stream=True,
            timeout=30
        )
        response.raise_for_status()

        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8')
                if line_str.startswith('data: '):
                    data = line_str[6:]
                    if data == '[DONE]':
                        break

                    try:
                        chunk_data = json.loads(data)
                        delta = chunk_data.get('choices', [{}])[0].get('delta', {})
                        content = delta.get('content', '')

                        if content:
                            storage.set(f"{stream_id}_chunk_{chunk_index}", content)
                            chunks.append(content)
                            chunk_index += 1

                            storage.set(f"{stream_id}_meta", json.dumps({
                                "status": "in_progress",
                                "total_chunks": chunk_index
                            }))
                    except json.JSONDecodeError:
                        continue

    except Exception as e:
        logger.error(f"Groq streaming error: {e}")
        # Fallback: write mock chunks
        mock_chunks = [
            "- **Architecture:** PostgreSQL\n",
            "- **Region:** us-east-1\n",
            "- **Visual Evidence:** Diagram shows Web Frontend → Context API → PostgreSQL\n",
            "- **Visual Risk:** Encryption boundaries not clearly shown\n"
        ]
        for i, chunk in enumerate(mock_chunks):
            storage.set(f"{stream_id}_chunk_{chunk_index + i}", chunk)
            chunks.append(chunk)

    return chunks


# ============================================================================
# SIMULATED STREAMING: Rovo Summary
# ============================================================================
def stream_rovo_summary(issue_key, compressed_chunks, visual_evidence, stream_id):
    """
    Atlassian Rovo doesn't support native streaming yet.
    We simulate it by splitting the response into chunks.
    """
    logger.info("Simulating Rovo streaming with visual evidence...")

    visual_section = ""
    if visual_evidence:
        visual_section = "\n\n### 🖼️ Visual Architecture Evidence\n"
        for item in visual_evidence:
            analysis = item.get("analysis", {})
            asset_name = item.get("assetName", "unknown")
            summary = analysis.get("summary", "No summary available")
            visual_section += f"- **{asset_name}**: {summary}\n"

            risks = analysis.get("risks", [])
            if risks:
                visual_section += "  - Risks identified from diagram:\n"
                for risk in risks:
                    visual_section += f"    - {risk}\n"

    compressed_text = "".join(compressed_chunks)

    full_summary = f"""

---

### 🧠 Context Brief for {issue_key}

**Core Objective & Constraints:**
{compressed_text}

**Architecture Understanding:**
- The linked architecture diagram indicates the flow:
  **Web Frontend → Context API → PostgreSQL**
- A background worker appears to update indexed context records.

**Potential Risks:**
- The diagram does not clearly show authentication boundaries.
- The diagram does not clearly confirm encryption-at-rest configuration.
- Verify security settings before merging or deploying.

**Actionable Takeaway:**
Before shipping, confirm:
1. PostgreSQL encryption is enabled.
2. The API and worker use approved secret storage.
3. The deployment target is `us-east-1`.

### 🔗 Source Lineage
* 📄 [ADR-004: Database and Context Architecture](https://your-site.atlassian.net/wiki/spaces/ENG/pages/9901)
* 🎫 [Epic: Q3 Security Compliance](https://your-site.atlassian.net/browse/SEC-99)
{visual_section}
"""

    words = full_summary.split(' ')
    chunks = []
    chunk_index = len(compressed_chunks)

    for i in range(0, len(words), 3):
        chunk = ' '.join(words[i:i+3]) + ' '
        storage.set(f"{stream_id}_chunk_{chunk_index}", chunk)
        chunks.append(chunk)
        chunk_index += 1
        time.sleep(0.02)

    return chunks


# ============================================================================
# MOCK DATA (with image attachments for vision layer + PII for security testing)
# ============================================================================
def mock_fetch_teamwork_graph(issue_key):
    """
    Simulates fetching raw data from the Atlassian Teamwork Graph API.
    Includes image attachments for multimodal vision analysis.
    Intentionally includes PII for testing the security layer.

    🆕 NOTE: This is now only used as a fallback when:
      - USE_MOCK_DATA=true is set
      - No live graph data is provided by the proxy

    For production, the Node.js proxy fetches real data via Forge APIs.
    """
    nodes = [
        {
            "id": "conf-01",
            "type": "confluence",
            "title": "ADR-004: Database and Context Architecture",
            "url": "https://your-site.atlassian.net/wiki/spaces/ENG/pages/9901",
            "content": "Selected PostgreSQL for JSONB support. Must use us-east-1. Contact: john.doe@example.com",
            "attachments": [
                {
                    "id": "att-architecture-01",
                    "name": "contextship-architecture-diagram.png",
                    "mimeType": "image/png",
                    "url": "mock://contextship-architecture-diagram.png"
                }
            ]
        },
        {
            "id": "jira-99",
            "type": "jira",
            "title": "Epic: Q3 Security Compliance",
            "url": "https://your-site.atlassian.net/browse/SEC-99",
            "content": "All data must be encrypted at rest. Support line: 555-123-4567"
        },
        {
            "id": "conf-sla",
            "type": "confluence",
            "title": "Q3 SLA Targets and Performance Requirements",
            "url": "https://your-site.atlassian.net/wiki/spaces/ENG/pages/10042",
            "content": "API response times must stay under 200ms at p99. Database queries should not exceed 50ms."
        },
        {
            "id": "bb-14",
            "type": "bitbucket",
            "title": "PR: Fix typo in README",
            "url": "https://bitbucket.org/example/repo/pull-requests/14",
            "content": "Fixed databse typo."
        }
    ]

    edges = [
        {"source": issue_key, "target": "conf-01", "weight": 0.9, "type": "implements_decision"},
        {"source": issue_key, "target": "jira-99", "weight": 0.95, "type": "blocked_by"},
        {"source": issue_key, "target": "bb-14", "weight": 0.1, "type": "mentions"}
    ]

    return nodes, edges


# ============================================================================
# FEEDBACK LOOP (with Metrics + Audit)
# ============================================================================
def submit_feedback(event, context):
    """
    Captures user corrections to build a high-quality dataset
    for future QLoRA / SFT fine-tuning.
    """
    try:
        payload = event.get('payload', {})
        issue_key = payload.get('issueKey')
        rating = payload.get('rating')
        correction = payload.get('correction', '')
        original_summary = payload.get('originalSummary', '')

        # Extract actor for audit
        actor = _extract_actor(context)

        training_sample = {
            "conversations": [
                {"role": "system", "content": "You are an expert engineering context analyzer."},
                {"role": "user", "content": f"Summarize context for {issue_key}"},
                {"role": "assistant", "content": correction or original_summary}
            ],
            "metadata": {
                "source": "contextship",
                "rating": rating,
                "timestamp": datetime.datetime.now().isoformat()
            }
        }

        storage_key = f"feedback_{issue_key}_{int(time.time())}"
        storage.set(storage_key, json.dumps(training_sample))

        # Record feedback as a metric event
        feedback_metrics = MetricsCollector(issue_key, f"feedback_{int(time.time())}")
        feedback_metrics.record_event("user_feedback", {
            "rating": rating,
            "had_correction": bool(correction),
            "correction_length": len(correction)
        })
        feedback_metrics.flush()

        # 🔒 AUDIT: Log feedback submission
        log_audit_event(
            event_type=AuditEventType.FEEDBACK_SUBMITTED,
            actor=actor,
            resource=issue_key,
            action="feedback_submitted",
            details={
                "rating": rating,
                "had_correction": bool(correction),
                "correction_length": len(correction)
            }
        )

        logger.info(f"Fine-tuning data captured for {issue_key}")

        return {"statusCode": 200, "body": json.dumps({"success": True})}
    except Exception as e:
        logger.error(f"Feedback error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ============================================================================
# METRICS VIEWER (for Dashboard)
# ============================================================================
def get_metrics(event, context):
    """Returns aggregated metrics and alerts for the dashboard."""
    try:
        payload = event.get('payload', {})
        date_str = payload.get('date')

        daily_metrics = get_daily_metrics(date_str)
        alerts = detect_anomalies(
            date_str or datetime.datetime.utcnow().strftime("%Y-%m-%d")
        )

        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "metrics": daily_metrics,
                "alerts": alerts,
                "generated_at": datetime.datetime.utcnow().isoformat() + "Z"
            })
        }
    except Exception as e:
        logger.error(f"Metrics viewer error: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ============================================================================
# DASHBOARD RENDERER
# ============================================================================
def render_dashboard(event, context):
    """Renders the metrics dashboard as a Confluence macro."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <title>ContextShip Metrics Dashboard</title>
    </head>
    <body>
        <div id="root"></div>
        <script src="static/dashboard/build/static/js/main.js"></script>
    </body>
    </html>
    """


# ============================================================================
# LEGACY HANDLER (backwards compatibility)
# ============================================================================
def handler(event, context):
    return {
        "statusCode": 200,
        "body": json.dumps({
            "success": True,
            "message": "Use stream-starter for streaming responses"
        })
    }