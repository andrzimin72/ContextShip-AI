import os
import json
import base64
import hashlib
import logging
from typing import Any, Dict, List

import requests

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# ==========================================
# CONFIG
# ==========================================

VISION_PROVIDER = os.environ.get("VISION_PROVIDER", "mock")
VISION_API_URL = os.environ.get(
    "VISION_API_URL",
    "https://api.openai.com/v1/chat/completions"
)
VISION_API_KEY = os.environ.get("VISION_API_KEY", "")
VISION_MODEL = os.environ.get("VISION_MODEL", "gpt-4o-mini")

MAX_IMAGES = int(os.environ.get("VISION_MAX_IMAGES", "3"))
MAX_IMAGE_BYTES = int(os.environ.get("VISION_MAX_IMAGE_BYTES", str(4 * 1024 * 1024)))

ALLOWED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp"
}

VISION_SYSTEM_PROMPT = """
You are ContextShip Vision, an expert software architecture diagram analyst.

You analyze architecture diagrams, flowcharts, screenshots, and UI mockups found
inside Jira, Confluence, Bitbucket, or related enterprise work systems.

Your job:
1. Extract only facts that are visible or strongly supported by the image.
2. Identify components, services, databases, queues, APIs, data flows, and boundaries.
3. Extract technical constraints, security risks, deployment notes, or missing details.
4. Do NOT hallucinate unreadable labels.
5. If text is blurry or unclear, say so explicitly.
6. Return strict JSON only. No Markdown. No explanations outside JSON.

Return this JSON schema:

{
  "summary": "One sentence summary of what the image shows",
  "components": [
    {
      "name": "string",
      "type": "service|database|queue|frontend|api|external_system|unknown",
      "description": "string"
    }
  ],
  "data_flows": [
    {
      "from": "string",
      "to": "string",
      "description": "string"
    }
  ],
  "constraints": ["string"],
  "risks": ["string"],
  "open_questions": ["string"],
  "confidence": "high|medium|low"
}
""".strip()


# ==========================================
# PUBLIC ENTRY POINT
# ==========================================

def extract_visual_context(graph_nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Finds image assets attached to GraphRAG-selected nodes and analyzes them.
    """
    image_assets = _collect_image_assets(graph_nodes)
    logger.info("Vision layer found %s candidate image assets", len(image_assets))

    results = []

    for asset in image_assets[:MAX_IMAGES]:
        try:
            analysis = analyze_image_asset(asset)
            results.append({
                "sourceNodeId": asset.get("sourceNodeId"),
                "sourceTitle": asset.get("sourceTitle"),
                "sourceUrl": asset.get("sourceUrl"),
                "assetId": asset.get("id"),
                "assetName": asset.get("name"),
                "mimeType": asset.get("mimeType"),
                "analysis": analysis
            })
        except Exception as exc:
            logger.exception("Vision analysis failed for asset %s", asset.get("id"))
            results.append({
                "sourceNodeId": asset.get("sourceNodeId"),
                "sourceTitle": asset.get("sourceTitle"),
                "sourceUrl": asset.get("sourceUrl"),
                "assetId": asset.get("id"),
                "assetName": asset.get("name"),
                "error": str(exc),
                "analysis": {
                    "summary": "Image analysis failed.",
                    "components": [],
                    "data_flows": [],
                    "constraints": [],
                    "risks": ["The image could not be analyzed."],
                    "open_questions": ["Can a clearer version of this image be provided?"],
                    "confidence": "low"
                }
            })

    return results


def visual_context_to_markdown(visual_evidence: List[Dict[str, Any]]) -> str:
    """
    Converts structured vision output into compact Markdown for the next LLM stage.
    """
    if not visual_evidence:
        return ""

    sections = ["## Visual Evidence Extracted from Diagrams/Screenshots"]

    for item in visual_evidence:
        analysis = item.get("analysis", {})
        asset_name = item.get("assetName", "unknown image")
        source_title = item.get("sourceTitle", "unknown source")
        source_url = item.get("sourceUrl")

        sections.append(f"### {asset_name}")
        sections.append(f"Source: {source_title}")

        if source_url:
            sections.append(f"Source URL: {source_url}")

        summary = analysis.get("summary")
        if summary:
            sections.append(f"Summary: {summary}")

        components = analysis.get("components", [])
        if components:
            sections.append("Components:")
            for component in components:
                sections.append(
                    f"- {component.get('name', 'Unknown')} "
                    f"({component.get('type', 'unknown')}): "
                    f"{component.get('description', '')}"
                )

        flows = analysis.get("data_flows", [])
        if flows:
            sections.append("Data flows:")
            for flow in flows:
                sections.append(
                    f"- {flow.get('from', '?')} → {flow.get('to', '?')}: "
                    f"{flow.get('description', '')}"
                )

        constraints = analysis.get("constraints", [])
        if constraints:
            sections.append("Constraints:")
            for constraint in constraints:
                sections.append(f"- {constraint}")

        risks = analysis.get("risks", [])
        if risks:
            sections.append("Risks:")
            for risk in risks:
                sections.append(f"- {risk}")

        open_questions = analysis.get("open_questions", [])
        if open_questions:
            sections.append("Open questions:")
            for question in open_questions:
                sections.append(f"- {question}")

        sections.append(f"Confidence: {analysis.get('confidence', 'unknown')}")
        sections.append("")

    return "\n".join(sections).strip()


# ==========================================
# IMAGE ASSET COLLECTION
# ==========================================

def _collect_image_assets(graph_nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    assets = []
    for node in graph_nodes:
        attachments = node.get("attachments", [])
        for attachment in attachments:
            mime_type = attachment.get("mimeType", "")
            if mime_type not in ALLOWED_MIME_TYPES:
                continue
            assets.append({
                **attachment,
                "sourceNodeId": node.get("id"),
                "sourceTitle": node.get("title"),
                "sourceUrl": node.get("url")
            })
    return assets


# ==========================================
# VISION MODEL CALL
# ==========================================

def analyze_image_asset(asset: Dict[str, Any]) -> Dict[str, Any]:
    if VISION_PROVIDER == "mock":
        return _mock_vision_analysis(asset)

    image_bytes = fetch_asset_bytes(asset)

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(
            f"Image too large: {len(image_bytes)} bytes. "
            f"Limit is {MAX_IMAGE_BYTES} bytes."
        )

    mime_type = asset.get("mimeType", "image/png")
    data_url = _image_bytes_to_data_url(image_bytes, mime_type)

    return _call_openai_compatible_vision_api(
        image_data_url=data_url,
        asset=asset,
        image_bytes=image_bytes
    )


def fetch_asset_bytes(asset: Dict[str, Any]) -> bytes:
    url = asset.get("url", "")
    if not url.startswith("http"):
        raise ValueError(
            "Real vision mode requires an HTTP(S) image URL or authenticated fetch logic."
        )
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.content


def _call_openai_compatible_vision_api(
    image_data_url: str,
    asset: Dict[str, Any],
    image_bytes: bytes
) -> Dict[str, Any]:
    if not VISION_API_KEY:
        raise ValueError("VISION_API_KEY is not configured.")

    image_hash = hashlib.sha256(image_bytes).hexdigest()

    user_prompt = {
        "task": "Analyze this software engineering image for ContextShip.",
        "asset_name": asset.get("name"),
        "source_title": asset.get("sourceTitle"),
        "source_node_id": asset.get("sourceNodeId"),
        "image_sha256": image_hash,
        "instruction": "Return strict JSON matching the required schema."
    }

    payload = {
        "model": VISION_MODEL,
        "messages": [
            {
                "role": "system",
                "content": VISION_SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(user_prompt)
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_data_url
                        }
                    }
                ]
            }
        ],
        "temperature": 0.1,
        "max_tokens": 1200,
        "response_format": {
            "type": "json_object"
        }
    }

    headers = {
        "Authorization": f"Bearer {VISION_API_KEY}",
        "Content-Type": "application/json"
    }

    response = requests.post(
        VISION_API_URL,
        headers=headers,
        json=payload,
        timeout=60
    )
    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"]
    return _safe_json_loads(content)


# ==========================================
# MOCK MODE
# ==========================================

def _mock_vision_analysis(asset: Dict[str, Any]) -> Dict[str, Any]:
    name = asset.get("name", "").lower()

    if "architecture" in name or "diagram" in name:
        return {
            "summary": "The diagram shows a web application using an API service, PostgreSQL database, and background worker.",
            "components": [
                {
                    "name": "Web Frontend",
                    "type": "frontend",
                    "description": "User-facing interface that calls the backend API."
                },
                {
                    "name": "Context API",
                    "type": "service",
                    "description": "Backend service responsible for processing context requests."
                },
                {
                    "name": "PostgreSQL",
                    "type": "database",
                    "description": "Primary relational database used for persistent storage."
                },
                {
                    "name": "Background Worker",
                    "type": "service",
                    "description": "Processes asynchronous context indexing jobs."
                }
            ],
            "data_flows": [
                {
                    "from": "Web Frontend",
                    "to": "Context API",
                    "description": "Requests context summaries."
                },
                {
                    "from": "Context API",
                    "to": "PostgreSQL",
                    "description": "Reads and writes persistent work context."
                },
                {
                    "from": "Background Worker",
                    "to": "PostgreSQL",
                    "description": "Updates indexed context records."
                }
            ],
            "constraints": [
                "Database is PostgreSQL.",
                "Architecture separates API and background processing.",
                "Deployment region should remain us-east-1 according to related ADR context."
            ],
            "risks": [
                "The diagram does not clearly show encryption configuration.",
                "The diagram does not clearly show authentication boundaries."
            ],
            "open_questions": [
                "Is encryption at rest enabled for PostgreSQL?",
                "Where are secrets stored?"
            ],
            "confidence": "medium"
        }

    return {
        "summary": "The image appears to be a product or UI screenshot, but no specific architecture constraints are visible.",
        "components": [],
        "data_flows": [],
        "constraints": [],
        "risks": [
            "The screenshot may contain user or customer data; review before sending to external AI providers."
        ],
        "open_questions": [
            "Is this screenshot relevant to the current engineering decision?"
        ],
        "confidence": "low"
    }


# ==========================================
# HELPERS
# ==========================================

def _image_bytes_to_data_url(image_bytes: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{encoded}"


def _safe_json_loads(content: str) -> Dict[str, Any]:
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        cleaned = content.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned.replace("```json", "", 1).strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.replace("```", "", 1).strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
        return json.loads(cleaned)