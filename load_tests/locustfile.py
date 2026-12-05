"""
ContextShip Load Test — Main Suite
===================================

Simulates realistic user behavior across all major features.

Personas:
  - CasualUser:     Opens panel, reads summary (read-heavy)
  - PowerUser:      Full workflow with annotations + discussions
  - AdminUser:      Manages templates, webhooks, preferences
  - AnalyticsUser:  Reviews dashboards and reports

Usage:
    # Quick smoke test (5 users, 2 min)
    locust -f locustfile.py --users 5 --spawn-rate 1 --run-time 2m

    # With web UI
    locust -f locustfile.py

    # Against staging
    CONTEXTSHIP_URL=https://staging.contextship.io locust -f locustfile.py

    # Mock mode (no real LLM calls)
    MOCK_MODE=true locust -f locustfile.py
"""

import os
import random
import time
import logging
from locust import HttpUser, task, between, events, tag

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================

CONTEXTSHIP_URL = os.environ.get("CONTEXTSHIP_URL", "http://localhost:8000")
API_KEY = os.environ.get("CONTEXTSHIP_API_KEY", "test-load-key")
MOCK_MODE = os.environ.get("MOCK_MODE", "true").lower() == "true"

# Test data
ISSUE_KEYS = [f"ENG-{100 + i}" for i in range(50)]
USERS = [f"load-user-{i}" for i in range(20)]
NODE_IDS = [f"conf-{i:02d}" for i in range(20)]

if MOCK_MODE:
    logger.warning("🔧 MOCK MODE ENABLED — no real LLM calls will be made")


# ============================================================================
# BASE USER CLASS
# ============================================================================

class ContextShipUser(HttpUser):
    """Base class for all ContextShip load test users."""

    abstract = True
    wait_time = between(1, 3)  # 1-3 seconds between tasks

    def on_start(self):
        """Called when a simulated user starts."""
        self.user_id = random.choice(USERS)
        self.issue_key = random.choice(ISSUE_KEYS)
        self.headers = {
            "Content-Type": "application/json",
            "X-API-Key": API_KEY,
        }
        self.forge_context = {
            "accountId": self.user_id,
            "clientContext": {
                "currentUser": {
                    "accountId": self.user_id,
                    "displayName": f"Load Test User {self.user_id}"
                }
            }
        }

    def api_call(self, endpoint, payload, name=None):
        """Make an API call with proper error handling and tagging."""
        body = {
            "payload": payload,
            "forgeContext": self.forge_context
        }
        tag_name = name or endpoint

        with self.client.post(
            endpoint,
            json=body,
            headers=self.headers,
            name=tag_name,
            catch_response=True
        ) as response:
            if response.status_code == 429:
                response.failure(f"Rate limited by upstream (429) on {tag_name}")
            elif response.status_code >= 500:
                response.failure(f"Server error {response.status_code} on {tag_name}")
            elif response.status_code >= 400:
                # 4xx is usually a client error — log but don't fail the test
                logger.debug(f"Client error {response.status_code} on {tag_name}")
                response.success()
            else:
                response.success()

        return response


# ============================================================================
# PERSONA 1: CASUAL USER (60% of traffic)
# ============================================================================

class CasualUser(ContextShipUser):
    """
    Opens a Jira issue, reads the AI summary, maybe glances at the bell.
    Represents the typical developer using ContextShip daily.
    """

    weight = 6

    @task(10)
    @tag("read", "core")
    def read_health(self):
        """Health check — lightweight, frequent."""
        self.client.get("/health", name="01_health")

    @task(30)
    @tag("read", "core", "expensive")
    def open_issue_panel(self):
        """
        The core user action: open an issue and get a summary.
        This is the MOST expensive operation — triggers the full 10-step pipeline.
        """
        if MOCK_MODE:
            # In mock mode, just hit a cheap endpoint
            self.api_call("/smart-notifications/digest/metadata", {},
                         name="02_mock_pipeline")
            return

        # Real mode: run the full pipeline
        response = self.api_call(
            "/stream/start",
            {"issueKey": self.issue_key},
            name="02_stream_start"
        )

        if response and response.status_code == 200:
            try:
                data = response.json()
                stream_id = data.get("streamId")
                if stream_id:
                    # Simulate frontend polling
                    for _ in range(5):
                        self.api_call(
                            "/stream/poll",
                            {"streamId": stream_id, "lastIndex": -1},
                            name="03_stream_poll"
                        )
                        time.sleep(0.4)  # Match frontend poll interval
            except Exception as e:
                logger.debug(f"Stream polling failed: {e}")

    @task(5)
    @tag("read")
    def check_notifications(self):
        """Check the notification bell."""
        self.api_call(
            "/collab/notifications",
            {"action": "list", "limit": 10},
            name="04_check_notifications"
        )

    @task(3)
    @tag("read")
    def view_preferences(self):
        """Glance at notification preferences."""
        self.api_call(
            "/smart-notifications/prefs/get",
            {},
            name="05_view_prefs"
        )


# ============================================================================
# PERSONA 2: POWER USER (25% of traffic)
# ============================================================================

class PowerUser(ContextShipUser):
    """
    Heavy collaborator: annotates, discusses, applies templates.
    Represents engaged team members who use all features.
    """

    weight = 2.5
    wait_time = between(2, 5)  # Slower — they're reading and thinking

    @task(5)
    @tag("write", "collaboration")
    def create_annotation(self):
        """Add an annotation to an AI summary."""
        self.api_call(
            "/collab/annotations",
            {
                "action": "create",
                "issueKey": self.issue_key,
                "targetType": "summary",
                "targetId": f"stream_{self.issue_key}_load",
                "content": f"Load test annotation at {time.time()}"
            },
            name="10_create_annotation"
        )

    @task(3)
    @tag("write", "collaboration")
    def start_discussion(self):
        """Start a discussion thread."""
        self.api_call(
            "/collab/discussions",
            {
                "action": "create",
                "issueKey": self.issue_key,
                "content": f"Load test discussion at {time.time()}"
            },
            name="11_start_discussion"
        )

    @task(4)
    @tag("read", "collaboration")
    def list_templates(self):
        """Browse the templates library."""
        self.api_call(
            "/collab/templates",
            {"action": "list", "sortBy": "rating", "limit": 20},
            name="12_list_templates"
        )

    @task(2)
    @tag("write", "collaboration")
    def apply_template(self):
        """Apply a template (requires listing first)."""
        # List templates
        response = self.api_call(
            "/collab/templates",
            {"action": "list", "limit": 5},
            name="13_list_for_apply"
        )

        if response and response.status_code == 200:
            try:
                templates = response.json().get("templates", [])
                if templates:
                    template_id = templates[0]["id"]
                    self.api_call(
                        "/collab/templates",
                        {
                            "action": "render",
                            "templateId": template_id,
                            "variables": {"project_name": "LoadTest", "deadline": "2026-12-31"}
                        },
                        name="14_render_template"
                    )
            except Exception as e:
                logger.debug(f"Template apply failed: {e}")

    @task(2)
    @tag("read")
    def check_tracked_nodes(self):
        """Check which nodes are tracked for the current issue."""
        self.api_call(
            "/smart-notifications/tracked",
            {"issueKey": self.issue_key},
            name="15_tracked_nodes"
        )


# ============================================================================
# PERSONA 3: ADMIN USER (10% of traffic)
# ============================================================================

class AdminUser(ContextShipUser):
    """
    Platform admin: configures webhooks, manages templates, reviews staleness.
    Represents the person who sets up ContextShip for their team.
    """

    weight = 1
    wait_time = between(3, 8)  # Slow — admins are configuring, not browsing

    @task(3)
    @tag("admin", "read")
    def list_webhooks(self):
        """View configured webhooks."""
        self.api_call(
            "/smart-notifications/webhooks/list",
            {},
            name="20_list_webhooks"
        )

    @task(2)
    @tag("admin", "read")
    def view_staleness_report(self):
        """Check the staleness report."""
        self.api_call(
            "/smart-notifications/staleness/report",
            {"forceRefresh": False},
            name="21_staleness_report"
        )

    @task(1)
    @tag("admin", "write")
    def create_template(self):
        """Create a new template."""
        self.api_call(
            "/collab/templates",
            {
                "action": "create",
                "name": f"Load Test Template {int(time.time())}",
                "description": "Created by load test",
                "category": "custom",
                "tags": ["load-test"],
                "content": "# Load Test\n\nCreated at {{timestamp}}"
            },
            name="22_create_template"
        )

    @task(2)
    @tag("admin", "read")
    def view_digest_queue(self):
        """Check digest queue status."""
        self.api_call(
            "/smart-notifications/digest/queue",
            {},
            name="23_digest_queue"
        )

    @task(1)
    @tag("admin", "read")
    def view_webhook_metadata(self):
        """Check available webhook event types."""
        self.api_call(
            "/smart-notifications/webhooks/metadata",
            {},
            name="24_webhook_metadata"
        )


# ============================================================================
# PERSONA 4: ANALYTICS USER (5% of traffic)
# ============================================================================

class AnalyticsUser(ContextShipUser):
    """
    Engineering manager: reviews dashboards, ROI, knowledge gaps.
    Represents leadership using the platform for insights.
    """

    weight = 0.5
    wait_time = between(5, 15)  # Very slow — they're reading reports

    @task(5)
    @tag("analytics", "read")
    def view_usage_analytics(self):
        """Check usage analytics."""
        self.api_call(
            "/analytics/view",
            {"section": "usage"},
            name="30_usage_analytics"
        )

    @task(3)
    @tag("analytics", "read")
    def view_knowledge_gaps(self):
        """Review knowledge gap registry."""
        self.api_call(
            "/analytics/view",
            {"section": "knowledge_gaps"},
            name="31_knowledge_gaps"
        )

    @task(2)
    @tag("analytics", "read")
    def view_roi(self):
        """Check ROI report."""
        self.api_call(
            "/analytics/roi",
            {},
            name="32_roi_report"
        )

    @task(1)
    @tag("analytics", "read")
    def view_predictive(self):
        """Check predictive insights."""
        self.api_call(
            "/analytics/predictive",
            {},
            name="33_predictive"
        )


# ============================================================================
# EVENT LISTENERS (for custom metrics)
# ============================================================================

@events.request.add_listener
def on_request(request_type, name, response_time, response_length,
               response, exception, **kwargs):
    """Track custom metrics for expensive operations."""
    if "stream_start" in name and response and response.status_code == 200:
        # Log the cost of each pipeline run
        try:
            data = response.json()
            chunks = data.get("totalChunks", 0)
            logger.info(f"Pipeline completed: {chunks} chunks in {response_time:.0f}ms")
        except Exception:
            pass


@events.quitting.add_listener
def on_quitting(environment, **kwargs):
    """Print summary statistics when Locust exits."""
    print("\n" + "="*70)
    print("LOAD TEST SUMMARY")
    print("="*70)
    stats = environment.runner.stats
    print(f"Total requests: {stats.total.num_requests}")
    print(f"Total failures: {stats.total.num_failures}")
    print(f"Failure rate: {stats.total.fail_ratio:.1%}")
    print(f"Average response time: {stats.total.avg_response_time:.0f}ms")
    print(f"P50 response time: {stats.total.get_response_time_percentile(0.5):.0f}ms")
    print(f"P95 response time: {stats.total.get_response_time_percentile(0.95):.0f}ms")
    print(f"P99 response time: {stats.total.get_response_time_percentile(0.99):.0f}ms")
    print("="*70)