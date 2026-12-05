"""
ContextShip — Python FastAPI Service
====================================

This is the external Python service that hosts all the AI/ML logic for
the ContextShip Atlassian Forge app. The Forge Node.js proxy (proxy.js)
forwards every invoke() call here over HTTPS.

Architecture
------------
  Frontend (Custom UI, React)
      ↓ invoke()
  Forge Node.js Resolver (proxy.js)
      ↓ HTTP POST with X-API-Key + X-Forge-Context headers
  This FastAPI service (main.py)
      ↓
  Handler layer (resolvers/handlers/*_handlers.py)
      ↓
  Logic packages (resolvers/collaboration/, analytics/, etc.)
      ↓
  Storage (SQLite dev / Postgres prod)

Features (18 total)
-------------------
  1.  Hybrid Search (GraphRAG + Vectors)
  2.  Multimodal AI (Vision)
  3.  Streaming Responses
  4.  Structured JSON Actions
  5.  AI Observability
  6.  Fine-Tuning Feedback Loop
  7.  Performance & Scalability (Vector DB + Caching)
  8.  Automated Evaluation Framework
  9.  Security Hardening (PII + Audit)
  10. Advanced Analytics (Phase 1 + 2 + 3)
  11. Collaboration Phase 1 (Annotations, Discussions, Notifications)
  12. Collaboration Phase 2 (Templates Library)
  13. Forge Architecture (Node proxy + Python service)
  14. Smart Notifications — Change Detection
  15. Smart Notifications — Slack Webhooks
  16. Smart Notifications — Digest Mode
  17. Smart Notifications — Staleness Alerts
  18. Smart Notifications — External Webhooks
"""

import json
import logging
import os
import sys
import time
import datetime
from typing import Any, Dict, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn


# ============================================================================
# LOGGING
# ============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
)
logger = logging.getLogger('contextship')


# ============================================================================
# CONFIGURATION
# ============================================================================
API_KEY = os.environ.get('CONTEXTSHIP_API_KEY')
if not API_KEY:
    logger.warning(
        '⚠️  CONTEXTSHIP_API_KEY is not set. All requests will be rejected '
        'with 401. Set it via: export CONTEXTSHIP_API_KEY=your-secret'
    )

STORAGE_BACKEND = os.environ.get('STORAGE_BACKEND', 'sqlite')  # sqlite | postgres
DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///./contextship.db')

# For SQLite, extract the file path from the URL
SQLITE_PATH = './contextship.db'
if DATABASE_URL.startswith('sqlite:///'):
    SQLITE_PATH = DATABASE_URL.replace('sqlite:///', '')


# ============================================================================
# STORAGE ADAPTER — replaces forge_api.storage
# ============================================================================
class StorageAdapter:
    """
    Drop-in replacement for forge_api.storage.
    Uses SQLite for development, Postgres for production.
    """

    def __init__(self):
        self.conn = None
        if STORAGE_BACKEND == 'postgres':
            self._init_postgres()
        else:
            self._init_sqlite()

    def _init_sqlite(self):
        import sqlite3
        self.conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS storage (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                expires_at INTEGER
            )
        ''')
        self.conn.commit()
        logger.info(f'Storage initialized: SQLite at {SQLITE_PATH}')

    def _init_postgres(self):
        try:
            import psycopg2
        except ImportError:
            raise ImportError(
                'psycopg2 is required for Postgres storage. '
                'Install it with: pip install psycopg2-binary'
            )
        self.conn = psycopg2.connect(DATABASE_URL)
        with self.conn.cursor() as cur:
            cur.execute('''
                CREATE TABLE IF NOT EXISTS storage (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    expires_at BIGINT
                )
            ''')
        self.conn.commit()
        logger.info('Storage initialized: Postgres')

    def get(self, key: str) -> Optional[str]:
        """Retrieve a value by key. Returns None if not found or expired."""
        try:
            if STORAGE_BACKEND == 'postgres':
                with self.conn.cursor() as cur:
                    cur.execute(
                        'SELECT value, expires_at FROM storage WHERE key = %s',
                        (key,)
                    )
                    row = cur.fetchone()
                    if not row:
                        return None
                    value, expires_at = row
                    if expires_at and time.time() > expires_at:
                        self.delete(key)
                        return None
                    return value
            else:
                cur = self.conn.execute(
                    'SELECT value, expires_at FROM storage WHERE key = ?',
                    (key,)
                )
                row = cur.fetchone()
                if not row:
                    return None
                value, expires_at = row
                if expires_at and time.time() > expires_at:
                    self.delete(key)
                    return None
                return value
        except Exception as e:
            logger.error(f'Storage get error for key {key}: {e}')
            return None

    def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Store a value. If ttl is set, it expires after ttl seconds."""
        expires_at = None
        if ttl:
            expires_at = int(time.time()) + ttl

        try:
            if STORAGE_BACKEND == 'postgres':
                with self.conn.cursor() as cur:
                    cur.execute(
                        '''INSERT INTO storage (key, value, expires_at)
                           VALUES (%s, %s, %s)
                           ON CONFLICT (key) DO UPDATE
                           SET value = EXCLUDED.value, expires_at = EXCLUDED.expires_at''',
                        (key, value, expires_at)
                    )
                self.conn.commit()
            else:
                self.conn.execute(
                    '''INSERT OR REPLACE INTO storage (key, value, expires_at)
                       VALUES (?, ?, ?)''',
                    (key, value, expires_at)
                )
                self.conn.commit()
        except Exception as e:
            logger.error(f'Storage set error for key {key}: {e}')
            raise

    def delete(self, key: str) -> bool:
        """Delete a key. Returns True if it existed."""
        try:
            if STORAGE_BACKEND == 'postgres':
                with self.conn.cursor() as cur:
                    cur.execute('DELETE FROM storage WHERE key = %s', (key,))
                    deleted = cur.rowcount > 0
                self.conn.commit()
                return deleted
            else:
                cur = self.conn.execute('DELETE FROM storage WHERE key = ?', (key,))
                self.conn.commit()
                return cur.rowcount > 0
        except Exception as e:
            logger.error(f'Storage delete error for key {key}: {e}')
            return False


# Initialize storage BEFORE importing any modules that use it
storage_adapter = StorageAdapter()


# ============================================================================
# MONKEY-PATCH forge_api.storage
# ============================================================================
# Existing Python modules do: `from forge_api import storage`
# We create a fake `forge_api` module so those imports resolve to our adapter.

class _FakeForgeAPI:
    storage = storage_adapter


sys.modules['forge_api'] = _FakeForgeAPI()
logger.info('forge_api.storage monkey-patched to StorageAdapter')


# ============================================================================
# IMPORT HANDLER LAYER
# ============================================================================
#
# Handlers live in resolvers/handlers/*. They're the HTTP adapter layer that
# translates between FastAPI requests and the pure logic packages.
#
# Two patterns are used:
#   1. For collaboration/evaluation/security/analytics: main.py calls the
#      handle_* functions and wraps their {statusCode, body} responses via
#      _normalize_response().
#   2. For smart_notifications: main.py calls the re-exported package
#      functions directly (they take direct arguments, not event/context).
#      This is a pragmatic choice — smart_notifications was built with
#      direct function calls in mind.

# Core pipeline (no collision — index.py is standalone)
from index import (
    start_stream as _start_stream,
    poll_stream as _poll_stream,
    submit_feedback as _submit_feedback,
    get_metrics as _get_metrics,
)

# Collaboration handlers
from handlers.collaboration_handlers import (
    handle_annotation as _handle_annotation,
    handle_discussion as _handle_discussion,
    handle_notifications as _handle_notifications,
    handle_templates as _handle_templates,
)

# Evaluation handlers
from handlers.evaluation_handlers import (
    run_evaluation as _run_evaluation,
    get_evaluation_history as _get_evaluation_history,
    manage_test_cases as _manage_test_cases,
)

# Security handlers
from handlers.security_handlers import (
    scan_for_pii as _scan_for_pii,
    get_audit_logs as _get_audit_logs,
)

# Analytics handlers
from handlers.analytics_handlers import (
    get_analytics as _get_analytics,
    get_roi_report as _get_roi_report,
    get_predictive_report as _get_predictive_report,
    refresh_analytics as _refresh_analytics,
)

# Smart Notifications handlers (re-exported package functions)
from handlers.smart_notifications_handlers import (
    # Sub-feature 1: Base
    detect_changes as _detect_changes,
    detect_change_for_node as _detect_change_for_node,
    get_user_preferences as _get_user_preferences,
    set_user_preferences as _set_user_preferences,
    apply_preset as _apply_preset,
    get_nodes_for_issue as _get_nodes_for_issue,
    get_node_data as _get_node_data,
    PRESETS as _SMART_NOTIF_PRESETS,
    record_references as _record_references,
    record_user_issue as _record_user_issue,
    # Sub-feature 2: Slack
    get_webhook_url as _get_slack_webhook,
    set_webhook_url as _set_slack_webhook,
    is_slack_configured as _is_slack_configured,
    send_test_message as _send_slack_test,
    # Sub-feature 3: Digest
    get_queue as _get_digest_queue,
    clear_queue as _clear_digest_queue,
    compile_digest as _compile_digest,
    process_all_digests as _process_all_digests,
    process_user_digest as _process_user_digest,
    VALID_DELIVERY_MODES as _VALID_DELIVERY_MODES,
    VALID_DAYS as _VALID_DAYS,
    # Sub-feature 4: Staleness
    generate_staleness_report as _generate_staleness_report,
    check_node_staleness as _check_node_staleness,
    # Sub-feature 5: External webhooks
    create_webhook as _create_webhook,
    get_webhook as _get_webhook,
    list_webhooks as _list_webhooks,
    update_webhook as _update_webhook,
    delete_webhook as _delete_webhook,
    regenerate_secret as _regenerate_webhook_secret,
    send_test_event as _send_webhook_test,
    VALID_EVENT_TYPES as _VALID_EVENT_TYPES,
    MAX_WEBHOOKS_PER_INSTALL as _MAX_WEBHOOKS,
)


# ============================================================================
# FASTAPI APP
# ============================================================================
app = FastAPI(
    title='ContextShip AI Service',
    description='External Python service for the ContextShip Atlassian Forge app.',
    version='1.0.0',
)

# CORS — needed during local development with forge tunnel
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


# ============================================================================
# REQUEST / RESPONSE MODELS
# ============================================================================
class ForgeContext(BaseModel):
    """Subset of Forge context passed from the Node proxy."""
    clientContext: Optional[Dict[str, Any]] = None
    extension: Optional[Dict[str, Any]] = None
    installContext: Optional[Dict[str, Any]] = None
    accountId: Optional[str] = None


class RequestBody(BaseModel):
    """Standard request body from the Forge proxy."""
    payload: Dict[str, Any] = {}
    forgeContext: Optional[ForgeContext] = None


# ============================================================================
# AUTHENTICATION
# ============================================================================
def verify_api_key(x_api_key: str = Header(default='', alias='X-API-Key')):
    """Verifies the X-API-Key header matches our configured secret."""
    if not API_KEY:
        raise HTTPException(
            status_code=500,
            detail='Server misconfigured: CONTEXTSHIP_API_KEY not set'
        )
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail='Invalid API key')


# ============================================================================
# CONTEXT CONVERSION
# ============================================================================
def convert_context(forge_ctx: Optional[ForgeContext]) -> Dict[str, Any]:
    """
    Converts the Forge context from the proxy into the format expected
    by the existing Python handler modules.
    """
    if not forge_ctx:
        return {}

    return {
        'clientContext': forge_ctx.clientContext or {},
        'extension': forge_ctx.extension or {},
        'installContext': forge_ctx.installContext or {},
    }


def _extract_user_id(forge_ctx: Optional[ForgeContext]) -> str:
    """Extracts the current user's account ID from Forge context."""
    if not forge_ctx:
        return 'unknown'
    if forge_ctx.accountId:
        return forge_ctx.accountId
    try:
        return forge_ctx.clientContext.get('currentUser', {}).get('accountId', 'unknown')
    except (AttributeError, TypeError):
        return 'unknown'


# ============================================================================
# RESPONSE HELPERS
# ============================================================================
def _normalize_response(result: Any) -> Dict[str, Any]:
    """
    Normalizes the response from a Python handler.
    Handlers return { statusCode, body } where body is a JSON string.
    We parse the body and return it directly.
    """
    if isinstance(result, dict) and 'body' in result:
        body = result['body']
        if isinstance(body, str):
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return {'success': False, 'error': 'Invalid JSON in handler response'}
        return body
    return result


# ============================================================================
# HEALTH CHECK (unauthenticated)
# ============================================================================
@app.get('/health')
async def health():
    """Health check endpoint for monitoring. Does not require API key."""
    return {
        'status': 'healthy',
        'storage_backend': STORAGE_BACKEND,
        'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
        'version': '1.0.0',
    }


# ============================================================================
# STREAMING ENDPOINTS
# ============================================================================
@app.post('/stream/start')
async def stream_start(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _start_stream(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/stream/poll')
async def stream_poll(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _poll_stream(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# FEEDBACK (Fine-Tuning Loop)
# ============================================================================
@app.post('/feedback/submit')
async def feedback_submit(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _submit_feedback(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# COLLABORATION
# ============================================================================
@app.post('/collab/annotations')
async def collab_annotations(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _handle_annotation(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/collab/discussions')
async def collab_discussions(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _handle_discussion(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/collab/notifications')
async def collab_notifications(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _handle_notifications(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/collab/templates')
async def collab_templates(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _handle_templates(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# METRICS & OBSERVABILITY
# ============================================================================
@app.post('/metrics/view')
async def metrics_view(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_metrics(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# EVALUATION FRAMEWORK
# ============================================================================
@app.post('/eval/run')
async def eval_run(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _run_evaluation(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/eval/history')
async def eval_history(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_evaluation_history(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/eval/test-cases')
async def eval_test_cases(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _manage_test_cases(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# SECURITY
# ============================================================================
@app.post('/security/pii-scan')
async def security_pii_scan(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _scan_for_pii(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/security/audit-logs')
async def security_audit_logs(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_audit_logs(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# ANALYTICS
# ============================================================================
@app.post('/analytics/view')
async def analytics_view(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_analytics(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/analytics/refresh')
async def analytics_refresh(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _refresh_analytics(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/analytics/roi')
async def analytics_roi(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_roi_report(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


@app.post('/analytics/predictive')
async def analytics_predictive(body: RequestBody, _: None = Depends(verify_api_key)):
    context = convert_context(body.forgeContext)
    result = _get_predictive_report(body.payload, context)
    return JSONResponse(content=_normalize_response(result))


# ============================================================================
# SMART NOTIFICATIONS — Record References (called by main pipeline)
# ============================================================================
@app.post('/smart-notifications/record-references')
async def smart_notif_record_references(body: RequestBody, _: None = Depends(verify_api_key)):
    """
    Records that an issue depends on specific nodes, and that a user
    retrieved this context. Called by the main pipeline after retrieval.

    Payload:
      issueKey: string
      nodes: [
        {id, title, type, content, url},
        ...
      ]
    """
    try:
        issue_key = body.payload.get('issueKey')
        nodes = body.payload.get('nodes', [])

        if not issue_key:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'issueKey is required'}
            )

        user_id = _extract_user_id(body.forgeContext)

        # Record the node references
        count = _record_references(issue_key, nodes, user_id)

        # Also record that this user retrieved this issue
        _record_user_issue(user_id, issue_key)

        return JSONResponse(content={'success': True, 'recorded': count})
    except Exception as e:
        logger.error(f'smart-notifications/record-references error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


# ============================================================================
# SMART NOTIFICATIONS — Base (Sub-feature 1)
# ============================================================================
@app.post('/smart-notifications/detect')
async def smart_notif_detect(body: RequestBody, _: None = Depends(verify_api_key)):
    """Detect changes across a batch of nodes."""
    try:
        nodes = body.payload.get('nodes', [])
        if not nodes:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'nodes array is required'}
            )
        result = _detect_changes(nodes)
        return JSONResponse(content={'success': True, **result})
    except Exception as e:
        logger.error(f'smart-notifications/detect error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/simulate')
async def smart_notif_simulate(body: RequestBody, _: None = Depends(verify_api_key)):
    """Simulate a content change for a specific node (for testing)."""
    try:
        payload = body.payload
        node_id = payload.get('nodeId')
        if not node_id:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'nodeId is required'}
            )
        result = _detect_change_for_node(
            node_id=node_id,
            new_content=payload.get('newContent', ''),
            new_title=payload.get('newTitle'),
            new_url=payload.get('newUrl'),
        )
        return JSONResponse(content={'success': True, **result})
    except Exception as e:
        logger.error(f'smart-notifications/simulate error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/prefs/get')
async def smart_notif_prefs_get(body: RequestBody, _: None = Depends(verify_api_key)):
    """Get the current user's smart notification preferences."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        prefs = _get_user_preferences(user_id)
        return JSONResponse(content={
            'success': True,
            'preferences': prefs,
            'presets': _SMART_NOTIF_PRESETS,
        })
    except Exception as e:
        logger.error(f'smart-notifications/prefs/get error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/prefs/set')
async def smart_notif_prefs_set(body: RequestBody, _: None = Depends(verify_api_key)):
    """Update the current user's smart notification preferences."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        payload = body.payload

        if 'preset' in payload:
            prefs = _apply_preset(user_id, payload['preset'])
        else:
            prefs = _set_user_preferences(
                user_id=user_id,
                threshold=payload.get('threshold'),
                enabled=payload.get('enabled'),
                slack_enabled=payload.get('slack_enabled'),
                delivery_mode=payload.get('delivery_mode'),
                digest_time=payload.get('digest_time'),
                digest_day=payload.get('digest_day'),
                timezone=payload.get('timezone'),
            )
        return JSONResponse(content={'success': True, 'preferences': prefs})
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'smart-notifications/prefs/set error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/tracked')
async def smart_notif_tracked(body: RequestBody, _: None = Depends(verify_api_key)):
    """List all nodes tracked for a given issue (debugging endpoint)."""
    try:
        issue_key = body.payload.get('issueKey')
        if not issue_key:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'issueKey is required'}
            )
        nodes = _get_nodes_for_issue(issue_key)
        return JSONResponse(content={
            'success': True,
            'nodes': nodes,
            'count': len(nodes),
        })
    except Exception as e:
        logger.error(f'smart-notifications/tracked error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/node')
async def smart_notif_node(body: RequestBody, _: None = Depends(verify_api_key)):
    """Get full metadata for a specific node (debugging endpoint)."""
    try:
        node_id = body.payload.get('nodeId')
        if not node_id:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'nodeId is required'}
            )
        data = _get_node_data(node_id)
        if not data:
            return JSONResponse(
                status_code=404,
                content={'success': False, 'error': 'Node not found'}
            )
        return JSONResponse(content={'success': True, 'node': data})
    except Exception as e:
        logger.error(f'smart-notifications/node error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


# ============================================================================
# SMART NOTIFICATIONS — Slack Webhooks (Sub-feature 2)
# ============================================================================
@app.post('/smart-notifications/slack/webhook/get')
async def slack_webhook_get(body: RequestBody, _: None = Depends(verify_api_key)):
    """Returns whether a Slack webhook is configured (masked URL for admin visibility)."""
    try:
        configured = _is_slack_configured()
        url = _get_slack_webhook()
        masked = f"https://hooks.slack.com/...{url[-8:]}" if url and len(url) >= 16 else None
        return JSONResponse(content={
            'success': True,
            'configured': configured,
            'webhook_masked': masked,
        })
    except Exception as e:
        logger.error(f'slack/webhook/get error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/slack/webhook/set')
async def slack_webhook_set(body: RequestBody, _: None = Depends(verify_api_key)):
    """Configures the Slack webhook URL."""
    try:
        url = body.payload.get('url')
        if url is None:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'url is required'}
            )
        _set_slack_webhook(url)
        masked = f"https://hooks.slack.com/...{url[-8:]}" if url and len(url) >= 16 else None
        return JSONResponse(content={
            'success': True,
            'configured': bool(url),
            'webhook_masked': masked,
        })
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'slack/webhook/set error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/slack/test')
async def slack_test(body: RequestBody, _: None = Depends(verify_api_key)):
    """Sends a test message to the configured Slack webhook."""
    try:
        result = _send_slack_test()
        if result.get('sent'):
            return JSONResponse(content={'success': True, **result})
        else:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': result.get('error', 'Test failed')}
            )
    except Exception as e:
        logger.error(f'slack/test error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


# ============================================================================
# SMART NOTIFICATIONS — Digest Mode (Sub-feature 3)
# ============================================================================
@app.post('/smart-notifications/digest/queue')
async def digest_queue(body: RequestBody, _: None = Depends(verify_api_key)):
    """Returns the current user's pending digest queue (for debugging/preview)."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        queue = _get_digest_queue(user_id)
        return JSONResponse(content={
            'success': True,
            'queue': queue,
            'count': len(queue),
        })
    except Exception as e:
        logger.error(f'digest/queue error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/digest/clear')
async def digest_clear(body: RequestBody, _: None = Depends(verify_api_key)):
    """Clears the current user's digest queue (manual reset)."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        count = _clear_digest_queue(user_id)
        return JSONResponse(content={'success': True, 'cleared': count})
    except Exception as e:
        logger.error(f'digest/clear error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/digest/preview')
async def digest_preview(body: RequestBody, _: None = Depends(verify_api_key)):
    """Compiles a preview of what the user's next digest would look like."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        queue = _get_digest_queue(user_id)
        digest = _compile_digest(user_id, queue)
        return JSONResponse(content={
            'success': True,
            'digest': digest,
            'delivery_mode': body.payload.get('delivery_mode', 'daily'),
        })
    except Exception as e:
        logger.error(f'digest/preview error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/digest/process')
async def digest_process(body: RequestBody, _: None = Depends(verify_api_key)):
    """
    Triggers digest processing for specified users.
    Called by external cron (e.g., GitHub Actions hourly).

    Payload:
      user_ids: [list of user IDs to process]
    """
    try:
        user_ids = body.payload.get('user_ids', [])
        if not user_ids:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'user_ids array is required'}
            )
        result = _process_all_digests(user_ids)
        return JSONResponse(content={'success': True, **result})
    except Exception as e:
        logger.error(f'digest/process error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/digest/process-self')
async def digest_process_self(body: RequestBody, _: None = Depends(verify_api_key)):
    """Processes the current user's digest immediately (for testing)."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        result = _process_user_digest(user_id)
        return JSONResponse(content={'success': True, **result})
    except Exception as e:
        logger.error(f'digest/process-self error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/digest/metadata')
async def digest_metadata(body: RequestBody, _: None = Depends(verify_api_key)):
    """Returns valid delivery modes, days, etc. for the UI."""
    return JSONResponse(content={
        'success': True,
        'delivery_modes': sorted(_VALID_DELIVERY_MODES),
        'days': sorted(_VALID_DAYS),
        'default_delivery_mode': 'immediate',
        'default_digest_time': '09:00',
        'default_timezone': 'UTC',
    })


@app.post('/smart-notifications/digest/users-with-digest')
async def digest_users_with_digest(body: RequestBody, _: None = Depends(verify_api_key)):
    """
    Returns all user IDs who have digest mode enabled.
    Used by external cron to know who to process.
    """
    try:
        user_ids = []

        if STORAGE_BACKEND == 'sqlite':
            cursor = storage_adapter.conn.execute(
                "SELECT key, value FROM storage WHERE key LIKE 'smart_notif_prefs_%'"
            )
            for key, value in cursor.fetchall():
                user_id = key.replace('smart_notif_prefs_', '')
                try:
                    prefs = json.loads(value)
                    if prefs.get('delivery_mode') in ('daily', 'weekly'):
                        user_ids.append(user_id)
                except json.JSONDecodeError:
                    pass
        else:
            with storage_adapter.conn.cursor() as cur:
                cur.execute(
                    "SELECT key, value FROM storage WHERE key LIKE 'smart_notif_prefs_%'"
                )
                for key, value in cur.fetchall():
                    user_id = key.replace('smart_notif_prefs_', '')
                    try:
                        prefs = json.loads(value)
                        if prefs.get('delivery_mode') in ('daily', 'weekly'):
                            user_ids.append(user_id)
                    except json.JSONDecodeError:
                        pass

        return JSONResponse(content={'success': True, 'users': user_ids})
    except Exception as e:
        logger.error(f'digest/users-with-digest error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


# ============================================================================
# SMART NOTIFICATIONS — Staleness Alerts (Sub-feature 4)
# ============================================================================
@app.post('/smart-notifications/staleness/report')
async def staleness_report(body: RequestBody, _: None = Depends(verify_api_key)):
    """Returns the staleness report (cached, 24h TTL)."""
    try:
        force_refresh = body.payload.get('forceRefresh', False)
        report = _generate_staleness_report(force_refresh=force_refresh)
        return JSONResponse(content={'success': True, **report})
    except Exception as e:
        logger.error(f'staleness/report error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/staleness/check-node')
async def staleness_check_node(body: RequestBody, _: None = Depends(verify_api_key)):
    """Checks staleness of a specific node."""
    try:
        node_id = body.payload.get('nodeId')
        if not node_id:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': 'nodeId is required'}
            )
        result = _check_node_staleness(node_id)
        if not result:
            return JSONResponse(
                status_code=404,
                content={'success': False, 'error': 'Node not tracked'}
            )
        return JSONResponse(content={'success': True, 'staleness': result})
    except Exception as e:
        logger.error(f'staleness/check-node error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


# ============================================================================
# SMART NOTIFICATIONS — External Webhooks (Sub-feature 5)
# ============================================================================
@app.post('/smart-notifications/webhooks/list')
async def webhooks_list(body: RequestBody, _: None = Depends(verify_api_key)):
    """Lists all webhooks for this install."""
    webhooks = _list_webhooks()
    return JSONResponse(content={
        'success': True,
        'webhooks': webhooks,
        'count': len(webhooks),
        'max_allowed': _MAX_WEBHOOKS,
        'event_types': sorted(_VALID_EVENT_TYPES),
    })


@app.post('/smart-notifications/webhooks/create')
async def webhooks_create(body: RequestBody, _: None = Depends(verify_api_key)):
    """Creates a new webhook."""
    try:
        user_id = _extract_user_id(body.forgeContext)
        payload = body.payload
        webhook = _create_webhook(
            name=payload.get('name'),
            url=payload.get('url'),
            event_types=payload.get('eventTypes', []),
            created_by=user_id,
            active=payload.get('active', True),
        )
        secret = webhook.pop('secret')
        return JSONResponse(content={
            'success': True,
            'webhook': webhook,
            'secret': secret,
            'warning': 'Save this secret now. It cannot be retrieved later, only regenerated.',
        })
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'webhooks/create error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/webhooks/get')
async def webhooks_get(body: RequestBody, _: None = Depends(verify_api_key)):
    """Gets a single webhook (without secret)."""
    webhook_id = body.payload.get('webhookId')
    if not webhook_id:
        return JSONResponse(status_code=400, content={'success': False, 'error': 'webhookId required'})
    webhook = _get_webhook(webhook_id)
    if not webhook:
        return JSONResponse(status_code=404, content={'success': False, 'error': 'Webhook not found'})
    return JSONResponse(content={'success': True, 'webhook': webhook})


@app.post('/smart-notifications/webhooks/update')
async def webhooks_update(body: RequestBody, _: None = Depends(verify_api_key)):
    """Updates a webhook."""
    try:
        payload = body.payload
        webhook = _update_webhook(
            webhook_id=payload.get('webhookId'),
            name=payload.get('name'),
            url=payload.get('url'),
            event_types=payload.get('eventTypes'),
            active=payload.get('active'),
        )
        return JSONResponse(content={'success': True, 'webhook': webhook})
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'webhooks/update error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/webhooks/delete')
async def webhooks_delete(body: RequestBody, _: None = Depends(verify_api_key)):
    """Deletes a webhook."""
    webhook_id = body.payload.get('webhookId')
    if not webhook_id:
        return JSONResponse(status_code=400, content={'success': False, 'error': 'webhookId required'})
    deleted = _delete_webhook(webhook_id)
    return JSONResponse(content={'success': True, 'deleted': deleted})


@app.post('/smart-notifications/webhooks/regenerate-secret')
async def webhooks_regen_secret(body: RequestBody, _: None = Depends(verify_api_key)):
    """Regenerates a webhook's secret (returns new secret once)."""
    try:
        webhook_id = body.payload.get('webhookId')
        if not webhook_id:
            return JSONResponse(status_code=400, content={'success': False, 'error': 'webhookId required'})
        new_secret = _regenerate_webhook_secret(webhook_id)
        return JSONResponse(content={
            'success': True,
            'secret': new_secret,
            'warning': 'Save this secret now. It cannot be retrieved later.',
        })
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'webhooks/regenerate-secret error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/webhooks/test')
async def webhooks_test(body: RequestBody, _: None = Depends(verify_api_key)):
    """Sends a test event to a webhook."""
    try:
        webhook_id = body.payload.get('webhookId')
        if not webhook_id:
            return JSONResponse(status_code=400, content={'success': False, 'error': 'webhookId required'})
        result = _send_webhook_test(webhook_id)
        if result.get('success'):
            return JSONResponse(content={'success': True, **result})
        else:
            return JSONResponse(
                status_code=400,
                content={'success': False, 'error': result.get('error', 'Test failed')}
            )
    except ValueError as e:
        return JSONResponse(status_code=400, content={'success': False, 'error': str(e)})
    except Exception as e:
        logger.error(f'webhooks/test error: {e}', exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'error': str(e)})


@app.post('/smart-notifications/webhooks/metadata')
async def webhooks_metadata(body: RequestBody, _: None = Depends(verify_api_key)):
    """Returns available event types and limits."""
    return JSONResponse(content={
        'success': True,
        'event_types': sorted(_VALID_EVENT_TYPES),
        'max_webhooks': _MAX_WEBHOOKS,
    })


# ============================================================================
# GLOBAL ERROR HANDLER
# ============================================================================
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all error handler — returns consistent JSON error responses."""
    logger.error(f'Unhandled error on {request.url.path}: {exc}', exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            'success': False,
            'error': f'Internal server error: {str(exc)}',
            'path': str(request.url.path),
        },
    )


# ============================================================================
# ENTRY POINT
# ============================================================================
if __name__ == '__main__':
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', '8000'))
    reload = os.environ.get('RELOAD', 'false').lower() == 'true'

    logger.info(f'Starting ContextShip service on {host}:{port} (reload={reload})')

    uvicorn.run(
        'main:app',
        host=host,
        port=port,
        reload=reload,
        log_level='info',
        access_log=True,
    )