"""
ContextShip Streaming Pipeline Load Test
=========================================

Focused test for the /stream/start endpoint — the most expensive operation.
Use this to find the maximum throughput of your LLM integration.

⚠️  WARNING: This test makes REAL LLM calls unless MOCK_MODE=true.
   Each run costs ~$0.015 in LLM fees.

Usage:
    # Small test (10 users, 5 min) — ~$9 in LLM costs
    MOCK_MODE=false locust -f streaming_test.py --users 10 --spawn-rate 1 --run-time 5m

    # Large test (50 users, 10 min) — ~$450 in LLM costs!
    MOCK_MODE=false locust -f streaming_test.py --users 50 --spawn-rate 2 --run-time 10m
"""

import os
import time
import logging
from locust import HttpUser, task, between, constant

logger = logging.getLogger(__name__)

CONTEXTSHIP_URL = os.environ.get("CONTEXTSHIP_URL", "http://localhost:8000")
API_KEY = os.environ.get("CONTEXTSHIP_API_KEY", "test-load-key")
MOCK_MODE = os.environ.get("MOCK_MODE", "true").lower() == "true"

ISSUE_KEYS = [f"ENG-{100 + i}" for i in range(20)]


class StreamingPipelineUser(HttpUser):
    """Simulates a user running the full AI pipeline."""

    wait_time = constant(2)  # Fixed 2s between runs

    def on_start(self):
        import random
        self.issue_key = random.choice(ISSUE_KEYS)
        self.headers = {
            "Content-Type": "application/json",
            "X-API-Key": API_KEY,
        }
        self.forge_context = {
            "accountId": "stream-load-user",
            "clientContext": {"currentUser": {"accountId": "stream-load-user"}}
        }

    @task
    def run_full_pipeline(self):
        """Run the complete 10-step pipeline."""
        body = {
            "payload": {"issueKey": self.issue_key},
            "forgeContext": self.forge_context
        }

        start_time = time.time()

        with self.client.post(
            "/stream/start",
            json=body,
            headers=self.headers,
            name="pipeline_start",
            catch_response=True
        ) as response:
            if response.status_code != 200:
                response.failure(f"Pipeline failed: {response.status_code}")
                return

            try:
                data = response.json()
                stream_id = data.get("streamId")
                if not stream_id:
                    response.failure("No streamId in response")
                    return

                # Poll until done (max 60 seconds)
                last_index = -1
                total_chunks = 0
                poll_count = 0

                while poll_count < 150:  # 150 * 0.4s = 60s max
                    poll_body = {
                        "payload": {
                            "streamId": stream_id,
                            "lastIndex": last_index
                        },
                        "forgeContext": self.forge_context
                    }

                    with self.client.post(
                        "/stream/poll",
                        json=poll_body,
                        headers=self.headers,
                        name="pipeline_poll",
                        catch_response=True
                    ) as poll_response:
                        if poll_response.status_code != 200:
                            poll_response.failure(f"Poll failed: {poll_response.status_code}")
                            return

                        poll_data = poll_response.json()
                        chunks = poll_data.get("chunks", [])
                        total_chunks += len(chunks)

                        if chunks:
                            last_index = poll_data.get("nextIndex", last_index + len(chunks)) - 1

                        if poll_data.get("status") == "done":
                            elapsed = (time.time() - start_time) * 1000
                            logger.info(
                                f"Pipeline complete: {total_chunks} chunks in {elapsed:.0f}ms"
                            )
                            response.success()
                            return

                    time.sleep(0.4)  # Match frontend poll interval
                    poll_count += 1

                response.failure("Pipeline timeout after 60s")

            except Exception as e:
                response.failure(f"Pipeline error: {e}")