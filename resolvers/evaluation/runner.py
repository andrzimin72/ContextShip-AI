import json
import os
import logging
import datetime
import time
from typing import Any, Dict, List
from forge_api import storage

from .llm_judge import judge_summary, judge_action
from .metrics_calc import calculate_retrieval_metrics, calculate_confidence_calibration

logger = logging.getLogger()


# ==========================================
# TEST CASE LOADER
# ==========================================
def load_test_cases() -> List[Dict[str, Any]]:
    """
    Loads all golden test cases from the test_cases directory.
    In production, these would be stored in Forge Storage or a DB.
    """
    # For Atlassian Forge, we'll store test cases in Forge Storage
    # since we can't easily read from the filesystem
    test_cases_raw = storage.get("evaluation_test_cases")
    
    if test_cases_raw:
        return json.loads(test_cases_raw)
    
    # Return default test cases if none stored
    return _get_default_test_cases()


def _get_default_test_cases() -> List[Dict[str, Any]]:
    """Default golden test cases for ContextShip."""
    return [
        {
            "id": "security_compliance_001",
            "name": "Security Compliance - Missing Encryption",
            "description": "Issue blocked by security epic requiring encryption",
            "difficulty": "medium",
            "category": "security",
            "input": {
                "issue_key": "ENG-101",
                "issue_summary": "Implement user profile API endpoint",
                "graph_nodes": [
                    {
                        "id": "jira-sec-99",
                        "type": "jira",
                        "title": "Epic: Q3 Security Compliance",
                        "content": "All data must be encrypted at rest."
                    },
                    {
                        "id": "conf-adr-004",
                        "type": "confluence",
                        "title": "ADR-004: Database Selection",
                        "content": "Selected PostgreSQL. Must use us-east-1."
                    }
                ],
                "graph_edges": [
                    {"source": "ENG-101", "target": "jira-sec-99", "weight": 0.95, "type": "blocked_by"},
                    {"source": "ENG-101", "target": "conf-adr-004", "weight": 0.9, "type": "implements_decision"}
                ]
            },
            "expected": {
                "retrieval": {
                    "must_retrieve": ["jira-sec-99", "conf-adr-004"],
                    "must_not_retrieve": []
                },
                "summary": {
                    "required_facts": [
                        "PostgreSQL database",
                        "us-east-1 region",
                        "encryption at rest required",
                        "blocked by security compliance"
                    ]
                },
                "action": {
                    "type": "create_jira_ticket",
                    "reason": "Security compliance requires explicit encryption verification"
                }
            }
        },
        {
            "id": "architecture_decision_002",
            "name": "Architecture Decision - Database Choice",
            "description": "Issue implementing a previously decided architecture",
            "difficulty": "easy",
            "category": "architecture",
            "input": {
                "issue_key": "ENG-102",
                "issue_summary": "Add JSONB column for user preferences",
                "graph_nodes": [
                    {
                        "id": "conf-adr-004",
                        "type": "confluence",
                        "title": "ADR-004: Database Selection",
                        "content": "Selected PostgreSQL specifically for JSONB support."
                    }
                ],
                "graph_edges": [
                    {"source": "ENG-102", "target": "conf-adr-004", "weight": 0.95, "type": "implements_decision"}
                ]
            },
            "expected": {
                "retrieval": {
                    "must_retrieve": ["conf-adr-004"],
                    "must_not_retrieve": []
                },
                "summary": {
                    "required_facts": [
                        "PostgreSQL chosen for JSONB",
                        "architecture decision documented in ADR-004"
                    ]
                },
                "action": {
                    "type": "no_action",
                    "reason": "Standard implementation of documented decision"
                }
            }
        },
        {
            "id": "performance_constraint_003",
            "name": "Performance Constraint - SLA Requirements",
            "description": "Issue with implicit performance constraints",
            "difficulty": "hard",
            "category": "performance",
            "input": {
                "issue_key": "ENG-103",
                "issue_summary": "Build analytics dashboard",
                "graph_nodes": [
                    {
                        "id": "conf-sla",
                        "type": "confluence",
                        "title": "Q3 SLA Targets",
                        "content": "API response times must stay under 200ms at p99."
                    },
                    {
                        "id": "jira-99",
                        "type": "jira",
                        "title": "Epic: Q3 Security Compliance",
                        "content": "All data must be encrypted at rest."
                    }
                ],
                "graph_edges": [
                    # Note: NO explicit edge to conf-sla - only vector search finds it
                    {"source": "ENG-103", "target": "jira-99", "weight": 0.9, "type": "blocked_by"}
                ]
            },
            "expected": {
                "retrieval": {
                    "must_retrieve": ["conf-sla", "jira-99"],  # conf-sla via vector search!
                    "must_not_retrieve": []
                },
                "summary": {
                    "required_facts": [
                        "200ms p99 response time requirement",
                        "encryption at rest required"
                    ]
                },
                "action": {
                    "type": "send_slack_alert",
                    "reason": "Performance SLA is implicit and easy to miss"
                }
            }
        },
        {
            "id": "no_action_needed_004",
            "name": "No Action - Simple Bug Fix",
            "description": "Routine bug fix with no special context",
            "difficulty": "easy",
            "category": "routine",
            "input": {
                "issue_key": "ENG-104",
                "issue_summary": "Fix typo in login page",
                "graph_nodes": [],
                "graph_edges": []
            },
            "expected": {
                "retrieval": {
                    "must_retrieve": [],
                    "must_not_retrieve": []
                },
                "summary": {
                    "required_facts": []
                },
                "action": {
                    "type": "no_action",
                    "reason": "Simple bug fix with no architectural implications"
                }
            }
        }
    ]


# ==========================================
# TEST RUNNER
# ==========================================
class EvaluationRunner:
    """
    Runs test cases through the ContextShip pipeline and evaluates results.
    """
    
    def __init__(self, run_id: str = None):
        self.run_id = run_id or f"eval_{int(time.time())}"
        self.results: List[Dict[str, Any]] = []
        self.started_at = datetime.datetime.utcnow().isoformat() + "Z"
    
    def run_all_tests(self, pipeline_fn) -> Dict[str, Any]:
        """
        Runs all test cases through the provided pipeline function.
        
        Args:
            pipeline_fn: Function that takes (issue_key, graph_nodes, graph_edges)
                        and returns {retrieved_ids, summary, action_plan}
        
        Returns:
            Complete evaluation results
        """
        test_cases = load_test_cases()
        logger.info(f"Running {len(test_cases)} test cases for run {self.run_id}")
        
        for test_case in test_cases:
            try:
                result = self._run_single_test(test_case, pipeline_fn)
                self.results.append(result)
            except Exception as e:
                logger.exception(f"Test case {test_case['id']} failed")
                self.results.append({
                    "test_id": test_case["id"],
                    "status": "error",
                    "error": str(e)
                })
        
        return self._compile_results()
    
    def _run_single_test(
        self,
        test_case: Dict[str, Any],
        pipeline_fn
    ) -> Dict[str, Any]:
        """Run a single test case through the pipeline."""
        test_id = test_case["id"]
        input_data = test_case["input"]
        expected = test_case["expected"]
        
        logger.info(f"Running test: {test_id} - {test_case['name']}")
        
        # Execute the pipeline
        pipeline_output = pipeline_fn(
            issue_key=input_data["issue_key"],
            graph_nodes=input_data["graph_nodes"],
            graph_edges=input_data["graph_edges"]
        )
        
        # Evaluate each dimension
        retrieval_eval = self._evaluate_retrieval(
            pipeline_output.get("retrieved_ids", []),
            expected["retrieval"]
        )
        
        summary_eval = self._evaluate_summary(
            input_data["issue_summary"],
            json.dumps(input_data["graph_nodes"]),
            pipeline_output.get("summary", ""),
            expected["summary"]["required_facts"]
        )
        
        action_eval = self._evaluate_action(
            input_data["issue_summary"],
            json.dumps(input_data["graph_nodes"]),
            pipeline_output.get("action_plan", {}),
            expected["action"]
        )
        
        # Calculate composite score
        composite_score = self._calculate_composite(
            retrieval_eval, summary_eval, action_eval
        )
        
        return {
            "test_id": test_id,
            "test_name": test_case["name"],
            "category": test_case["category"],
            "difficulty": test_case["difficulty"],
            "status": "completed",
            "retrieval": retrieval_eval.model_dump(),
            "summary": summary_eval.model_dump(),
            "action": action_eval.model_dump(),
            "composite_score": composite_score,
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
        }
    
    def _evaluate_retrieval(
        self,
        retrieved_ids: List[str],
        expected_retrieval: Dict[str, Any]
    ):
        """Evaluate retrieval quality against golden set."""
        must_retrieve = expected_retrieval.get("must_retrieve", [])
        must_not_retrieve = expected_retrieval.get("must_not_retrieve", [])
        
        # All relevant = must_retrieve (for simplicity)
        relevant_ids = must_retrieve
        
        return calculate_retrieval_metrics(retrieved_ids, relevant_ids)
    
    def _evaluate_summary(
        self,
        issue_context: str,
        source_context: str,
        generated_summary: str,
        expected_facts: List[str]
    ):
        """Evaluate summary quality using LLM-as-Judge."""
        return judge_summary(
            issue_context=issue_context,
            source_context=source_context,
            generated_summary=generated_summary,
            expected_facts=expected_facts
        )
    
    def _evaluate_action(
        self,
        issue_context: str,
        source_context: str,
        action_taken: Dict[str, Any],
        expected_action: Dict[str, Any]
    ):
        """Evaluate action decision using LLM-as-Judge."""
        return judge_action(
            issue_context=issue_context,
            source_context=source_context,
            action_taken=action_taken,
            expected_action=expected_action
        )
    
    def _calculate_composite(
        self,
        retrieval_eval,
        summary_eval,
        action_eval
    ) -> float:
        """Calculate weighted composite score across all dimensions."""
        weights = {
            "retrieval": 0.25,
            "summary": 0.45,  # Most important - this is what users see
            "action": 0.30
        }
        
        retrieval_score = retrieval_eval.f1_score
        summary_score = summary_eval.overall_score
        action_score = (
            (1.0 if action_eval.correct_action else 0.0) * 0.6 +
            (1.0 if action_eval.correct_payload else 0.0) * 0.4
        )
        
        composite = (
            weights["retrieval"] * retrieval_score +
            weights["summary"] * summary_score +
            weights["action"] * action_score
        )
        
        return round(composite, 3)
    
    def _compile_results(self) -> Dict[str, Any]:
        """Compile all results into a summary."""
        completed = [r for r in self.results if r.get("status") == "completed"]
        errors = [r for r in self.results if r.get("status") == "error"]
        
        if not completed:
            return {
                "run_id": self.run_id,
                "status": "failed",
                "error_count": len(errors),
                "errors": errors
            }
        
        # Aggregate scores
        composite_scores = [r["composite_score"] for r in completed]
        retrieval_f1s = [r["retrieval"]["f1_score"] for r in completed]
        summary_overalls = [r["summary"]["overall_score"] for r in completed]
        
        # Category breakdown
        by_category = {}
        for result in completed:
            cat = result["category"]
            if cat not in by_category:
                by_category[cat] = []
            by_category[cat].append(result["composite_score"])
        
        category_averages = {
            cat: round(sum(scores) / len(scores), 3)
            for cat, scores in by_category.items()
        }
        
        # Detect regressions (compare to previous run if available)
        regression_alerts = self._detect_regressions(completed)
        
        return {
            "run_id": self.run_id,
            "status": "completed",
            "started_at": self.started_at,
            "completed_at": datetime.datetime.utcnow().isoformat() + "Z",
            "total_tests": len(self.results),
            "completed_tests": len(completed),
            "error_count": len(errors),
            "errors": errors,
            "aggregate_scores": {
                "composite_avg": round(sum(composite_scores) / len(composite_scores), 3),
                "composite_min": min(composite_scores),
                "composite_max": max(composite_scores),
                "retrieval_f1_avg": round(sum(retrieval_f1s) / len(retrieval_f1s), 3),
                "summary_quality_avg": round(sum(summary_overalls) / len(summary_overalls), 3)
            },
            "by_category": category_averages,
            "regression_alerts": regression_alerts,
            "detailed_results": self.results
        }
    
    def _detect_regressions(self, current_results: List[Dict]) -> List[Dict]:
        """Compare current run to previous run to detect quality regressions."""
        # Get previous run from storage
        prev_run_raw = storage.get("evaluation_last_run")
        if not prev_run_raw:
            return []
        
        try:
            prev_run = json.loads(prev_run_raw)
        except json.JSONDecodeError:
            return []
        
        prev_scores = {
            r["test_id"]: r["composite_score"]
            for r in prev_run.get("detailed_results", [])
            if r.get("status") == "completed"
        }
        
        alerts = []
        regression_threshold = 0.10  # 10% drop triggers alert
        
        for result in current_results:
            test_id = result["test_id"]
            current_score = result["composite_score"]
            prev_score = prev_scores.get(test_id)
            
            if prev_score is not None:
                drop = prev_score - current_score
                if drop > regression_threshold:
                    alerts.append({
                        "test_id": test_id,
                        "test_name": result["test_name"],
                        "previous_score": prev_score,
                        "current_score": current_score,
                        "drop": round(drop, 3),
                        "severity": "high" if drop > 0.20 else "medium"
                    })
        
        return alerts