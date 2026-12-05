/**
 * ContextShip — Forge Node.js Resolver (Proxy)
 * ==============================================
 *
 * This file is the single entry point for ALL frontend invoke() calls.
 * It forwards each call to the external Python FastAPI service at
 * PYTHON_SERVICE_URL, attaching:
 *   - The original payload from the frontend
 *   - The Forge context (current user, issue, install context)
 *   - An API key for authentication
 *   - 🆕 Real graph data fetched from Atlassian APIs (for stream-starter)
 *
 * Architecture:
 *   Frontend (Custom UI)
 *       ↓ invoke('endpoint-name', payload)
 *   proxy.js (this file)
 *       ↓ HTTP POST with { payload, forgeContext, graphData? }
 *   Python FastAPI service
 *       ↓
 *   AI providers, vector DB, cache, storage
 *
 * Features:
 *   - 45+ endpoints across 9 categories
 *   - Automatic graph data fetching for stream-starter
 *   - Timeout handling (24s < Forge's 25s limit)
 *   - Request ID tracking for debugging
 *   - Graceful degradation if graph fetch fails
 */

import Resolver from '@forge/resolver';
import { fetchTeamworkGraph } from './graph_fetcher.js';

const resolver = new Resolver();

// ============================================================================
// CONFIGURATION
// ============================================================================
const PYTHON_SERVICE_URL =
  process.env.PYTHON_SERVICE_URL || 'https://api.contextship.your-domain.com';
const API_KEY = process.env.CONTEXTSHIP_API_KEY;
const REQUEST_TIMEOUT_MS = 24000; // 24s — Forge has a 25s hard limit

if (!API_KEY) {
  console.error(
    '⚠️  CONTEXTSHIP_API_KEY environment variable is not set. ' +
    'All Python service calls will fail with 401.'
  );
}

// ============================================================================
// HELPER: Call Python Service
// ============================================================================
/**
 * Forwards a request to the Python FastAPI service.
 *
 * @param {string} endpoint - The Python endpoint path (e.g. 'stream/start')
 * @param {object} payload - The payload from the frontend
 * @param {object} context - The Forge context
 * @returns {object} The parsed response body from Python
 */
async function callPython(endpoint, payload, context) {
  // Build the Forge context object to pass to Python.
  // Python uses this to identify the current user, issue, etc.
  const forgeContext = {
    clientContext: context?.clientContext || null,
    extension: context?.extension || null,
    installContext: context?.installContext || null,
    accountId: context?.clientContext?.currentUser?.accountId || null,
  };

  const url = `${PYTHON_SERVICE_URL.replace(/\/$/, '')}/${endpoint.replace(/^\//, '')}`;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-API-Key': API_KEY || '',
        'X-Forge-Context': JSON.stringify(forgeContext),
        'X-Request-Id': `req_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`,
      },
      body: JSON.stringify({
        payload: payload || {},
        forgeContext,
      }),
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (!response.ok) {
      const errorText = await response.text().catch(() => '<no body>');
      console.error(
        `Python service error (${response.status}) at ${endpoint}: ${errorText}`
      );
      throw new Error(
        `Python service returned ${response.status} for ${endpoint}`
      );
    }

    const data = await response.json();
    return data;
  } catch (err) {
    clearTimeout(timeoutId);

    if (err.name === 'AbortError') {
      console.error(`Timeout calling Python service at ${endpoint}`);
      throw new Error(`Request to ${endpoint} timed out after ${REQUEST_TIMEOUT_MS}ms`);
    }

    console.error(`Failed to call Python service at ${url}:`, err.message);
    throw err;
  }
}

// ============================================================================
// STREAMING ENDPOINTS (with live graph data)
// ============================================================================

/**
 * stream-starter — The main entry point for AI context retrieval.
 *
 * 🆕 ENHANCEMENT: Now fetches real graph data from Atlassian APIs
 * before forwarding to Python. This enables:
 *   - Real Jira issues, Confluence pages, and PRs
 *   - Automatic relationship discovery
 *   - Vision analysis on real architecture diagrams
 *
 * Graceful degradation: If graph fetch fails, continues with empty graph.
 */
resolver.define('stream-starter', async ({ payload, context }) => {
  const issueKey = payload?.issueKey;

  // 🆕 Fetch real graph data via Forge APIs
  let graphData = { nodes: [], edges: [] };

  if (issueKey) {
    try {
      console.log(`[Proxy] Fetching live graph for ${issueKey}`);
      graphData = await fetchTeamworkGraph(issueKey);
      console.log(
        `[Proxy] ✓ Fetched graph: ${graphData.nodes.length} nodes, ${graphData.edges.length} edges`
      );
    } catch (error) {
      console.error(`[Proxy] ✗ Failed to fetch graph for ${issueKey}:`, error.message);
      // Continue with empty graph — Python will handle gracefully
      graphData = { nodes: [], edges: [] };
    }
  }

  // 🆕 Pass graph data to Python service
  const enrichedPayload = {
    ...payload,
    graphData: graphData,
  };

  return callPython('stream/start', enrichedPayload, context);
});

resolver.define('stream-poller', async ({ payload, context }) => {
  return callPython('stream/poll', payload, context);
});

// ============================================================================
// FEEDBACK (Fine-Tuning Loop)
// ============================================================================
resolver.define('feedback-resolver', async ({ payload, context }) => {
  return callPython('feedback/submit', payload, context);
});

// ============================================================================
// COLLABORATION — Annotations
// ============================================================================
resolver.define('collab-annotations', async ({ payload, context }) => {
  return callPython('collab/annotations', payload, context);
});

// ============================================================================
// COLLABORATION — Discussions
// ============================================================================
resolver.define('collab-discussions', async ({ payload, context }) => {
  return callPython('collab/discussions', payload, context);
});

// ============================================================================
// COLLABORATION — Notifications
// ============================================================================
resolver.define('collab-notifications', async ({ payload, context }) => {
  return callPython('collab/notifications', payload, context);
});

// ============================================================================
// COLLABORATION — Templates Library
// ============================================================================
resolver.define('collab-templates', async ({ payload, context }) => {
  return callPython('collab/templates', payload, context);
});

// ============================================================================
// METRICS & OBSERVABILITY
// ============================================================================
resolver.define('metrics-viewer', async ({ payload, context }) => {
  return callPython('metrics/view', payload, context);
});

// ============================================================================
// EVALUATION FRAMEWORK
// ============================================================================
resolver.define('eval-runner', async ({ payload, context }) => {
  return callPython('eval/run', payload, context);
});

resolver.define('eval-history', async ({ payload, context }) => {
  return callPython('eval/history', payload, context);
});

resolver.define('eval-test-cases', async ({ payload, context }) => {
  return callPython('eval/test-cases', payload, context);
});

// ============================================================================
// SECURITY
// ============================================================================
resolver.define('pii-scanner', async ({ payload, context }) => {
  return callPython('security/pii-scan', payload, context);
});

resolver.define('audit-log-viewer', async ({ payload, context }) => {
  return callPython('security/audit-logs', payload, context);
});

// ============================================================================
// ANALYTICS
// ============================================================================
resolver.define('analytics-viewer', async ({ payload, context }) => {
  return callPython('analytics/view', payload, context);
});

resolver.define('analytics-refresh', async ({ payload, context }) => {
  return callPython('analytics/refresh', payload, context);
});

resolver.define('analytics-roi', async ({ payload, context }) => {
  return callPython('analytics/roi', payload, context);
});

resolver.define('analytics-predictive', async ({ payload, context }) => {
  return callPython('analytics/predictive', payload, context);
});

// ============================================================================
// SMART NOTIFICATIONS (Phase 3)
// ============================================================================

// Most of these are called internally by the Python pipeline,
// but we expose them for debugging and manual triggering.

resolver.define('smart-notif-detect', async ({ payload, context }) => {
  return callPython('smart-notifications/detect', payload, context);
});

resolver.define('smart-notif-simulate', async ({ payload, context }) => {
  return callPython('smart-notifications/simulate', payload, context);
});

resolver.define('smart-notif-prefs-get', async ({ payload, context }) => {
  return callPython('smart-notifications/prefs/get', payload, context);
});

resolver.define('smart-notif-prefs-set', async ({ payload, context }) => {
  return callPython('smart-notifications/prefs/set', payload, context);
});

resolver.define('smart-notif-tracked', async ({ payload, context }) => {
  return callPython('smart-notifications/tracked', payload, context);
});

resolver.define('smart-notif-node', async ({ payload, context }) => {
  return callPython('smart-notifications/node', payload, context);
});

// Slack integration
resolver.define('smart-notif-slack-get', async ({ payload, context }) => {
  return callPython('smart-notifications/slack/webhook/get', payload, context);
});

resolver.define('smart-notif-slack-set', async ({ payload, context }) => {
  return callPython('smart-notifications/slack/webhook/set', payload, context);
});

resolver.define('smart-notif-slack-test', async ({ payload, context }) => {
  return callPython('smart-notifications/slack/test', payload, context);
});

// Digest mode
resolver.define('smart-notif-digest-queue', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/queue', payload, context);
});

resolver.define('smart-notif-digest-clear', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/clear', payload, context);
});

resolver.define('smart-notif-digest-preview', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/preview', payload, context);
});

resolver.define('smart-notif-digest-process', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/process', payload, context);
});

resolver.define('smart-notif-digest-process-self', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/process-self', payload, context);
});

resolver.define('smart-notif-digest-metadata', async ({ payload, context }) => {
  return callPython('smart-notifications/digest/metadata', payload, context);
});

// Staleness alerts
resolver.define('smart-notif-staleness-report', async ({ payload, context }) => {
  return callPython('smart-notifications/staleness/report', payload, context);
});

resolver.define('smart-notif-staleness-check', async ({ payload, context }) => {
  return callPython('smart-notifications/staleness/check-node', payload, context);
});

// External webhooks
resolver.define('smart-notif-webhooks-list', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/list', payload, context);
});

resolver.define('smart-notif-webhooks-create', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/create', payload, context);
});

resolver.define('smart-notif-webhooks-get', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/get', payload, context);
});

resolver.define('smart-notif-webhooks-update', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/update', payload, context);
});

resolver.define('smart-notif-webhooks-delete', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/delete', payload, context);
});

resolver.define('smart-notif-webhooks-regen-secret', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/regenerate-secret', payload, context);
});

resolver.define('smart-notif-webhooks-test', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/test', payload, context);
});

resolver.define('smart-notif-webhooks-metadata', async ({ payload, context }) => {
  return callPython('smart-notifications/webhooks/metadata', payload, context);
});

// Record references (called by main pipeline)
resolver.define('smart-notif-record', async ({ payload, context }) => {
  return callPython('smart-notifications/record-references', payload, context);
});

// ============================================================================
// HEALTH CHECK (for monitoring)
// ============================================================================
resolver.define('health', async () => {
  try {
    const result = await callPython('health', {}, {});
    return {
      status: 'ok',
      pythonService: result,
      timestamp: new Date().toISOString(),
    };
  } catch (err) {
    return {
      status: 'degraded',
      error: err.message,
      timestamp: new Date().toISOString(),
    };
  }
});

// ============================================================================
// EXPORT
// ============================================================================
export const run = resolver.resolve;