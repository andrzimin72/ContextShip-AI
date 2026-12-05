import json
import logging
import datetime
import time
from forge_api import storage

from evaluation import EvaluationRunner, load_test_cases

logger = logging.getLogger()


# ==========================================
# FORGE FUNCTION: Run Evaluation Suite
# ==========================================
def run_evaluation(event, context):
    """
    Forge function that runs the full evaluation suite.
    Called from the Eval Dashboard UI.
    """
    try:
        payload = event.get('payload', {})
        run_id = payload.get('runId') or f"eval_{int(time.time())}"
        test_filter = payload.get('testFilter')  # Optional: run specific tests
        
        logger.info(f"Starting evaluation run: {run_id}")
        
        # Define the pipeline function that runs ContextShip logic
        def contextship_pipeline(issue_key, graph_nodes, graph_edges):
            """
            Simulates the ContextShip pipeline for evaluation.
            In production, this would call the actual pipeline functions.
            """
            # For evaluation, we import and call the real pipeline components
            from embeddings import hybrid_search, build_search_index
            from actions import determine_next_action
            
            # Step 1: Build index and run hybrid search
            build_search_index(graph_nodes, namespace=f"eval_{run_id}")
            retrieved = hybrid_search(
                issue_key=issue_key,
                raw_nodes=graph_nodes,
                raw_edges=graph_edges,
                query_context=f"Context for {issue_key}",
                namespace=f"eval_{run_id}"
            )
            
            # Step 2: Generate summary (simplified for evaluation)
            summary = _generate_eval_summary(issue_key, retrieved)
            
            # Step 3: Determine action
            action_plan = determine_next_action(
                issue_key=issue_key,
                context_summary=summary,
                visual_risks=[]
            )
            
            return {
                "retrieved_ids": [n.get("id") for n in retrieved],
                "summary": summary,
                "action_plan": {
                    "type": action_plan.get_primary_action_type(),
                    "confidence": action_plan.confidence_score,
                    "payload": _extract_action_payload(action_plan)
                }
            }
        
        # Run the evaluation
        runner = EvaluationRunner(run_id=run_id)
        results = runner.run_all_tests(contextship_pipeline)
        
        # Store results for historical tracking
        storage.set(f"evaluation_run_{run_id}", json.dumps(results))
        storage.set("evaluation_last_run", json.dumps(results))
        
        # Update the evaluation index
        _update_eval_index(run_id, results)
        
        return {
            "statusCode": 200,
            "body": json.dumps({
                "success": True,
                "runId": run_id,
                "results": results
            })
        }
        
    except Exception as e:
        logger.error(f"Evaluation run failed: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Get Evaluation History
# ==========================================
def get_evaluation_history(event, context):
    """Returns historical evaluation runs for trend analysis."""
    try:
        payload = event.get('payload', {})
        limit = payload.get('limit', 10)
        
        # Get the evaluation index
        index_raw = storage.get("evaluation_index")
        if not index_raw:
            return {
                "statusCode": 200,
                "body": json.dumps({"success": True, "runs": []})
            }
        
        index = json.loads(index_raw)
        
        # Get the most recent runs
        recent_run_ids = sorted(
            index.get("runs", []),
            key=lambda x: x.get("completed_at", ""),
            reverse=True
        )[:limit]
        
        runs = []
        for run_info in recent_run_ids:
            run_raw = storage.get(f"evaluation_run_{run_info['run_id']}")
            if run_raw:
                runs.append(json.loads(run_raw))
        
        return {
            "statusCode": 200,
            "body": json.dumps({"success": True, "runs": runs})
        }
        
    except Exception as e:
        logger.error(f"Failed to get evaluation history: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# FORGE FUNCTION: Manage Test Cases
# ==========================================
def manage_test_cases(event, context):
    """Add, update, or delete test cases."""
    try:
        payload = event.get('payload', {})
        action = payload.get('action')  # "list", "add", "update", "delete"
        
        test_cases = load_test_cases()
        
        if action == "list":
            return {
                "statusCode": 200,
                "body": json.dumps({"success": True, "testCases": test_cases})
            }
        
        elif action == "add":
            new_case = payload.get('testCase')
            if not new_case or not new_case.get('id'):
                return {
                    "statusCode": 400,
                    "body": json.dumps({"success": False, "error": "Invalid test case"})
                }
            test_cases.append(new_case)
            storage.set("evaluation_test_cases", json.dumps(test_cases))
            return {
                "statusCode": 200,
                "body": json.dumps({"success": True, "message": "Test case added"})
            }
        
        elif action == "update":
            updated_case = payload.get('testCase')
            test_id = updated_case.get('id')
            test_cases = [
                updated_case if tc.get('id') == test_id else tc
                for tc in test_cases
            ]
            storage.set("evaluation_test_cases", json.dumps(test_cases))
            return {
                "statusCode": 200,
                "body": json.dumps({"success": True, "message": "Test case updated"})
            }
        
        elif action == "delete":
            test_id = payload.get('testId')
            test_cases = [tc for tc in test_cases if tc.get('id') != test_id]
            storage.set("evaluation_test_cases", json.dumps(test_cases))
            return {
                "statusCode": 200,
                "body": json.dumps({"success": True, "message": "Test case deleted"})
            }
        
        return {
            "statusCode": 400,
            "body": json.dumps({"success": False, "error": f"Unknown action: {action}"})
        }
        
    except Exception as e:
        logger.error(f"Test case management failed: {str(e)}")
        return {
            "statusCode": 500,
            "body": json.dumps({"success": False, "error": str(e)})
        }


# ==========================================
# HELPER FUNCTIONS
# ==========================================
def _generate_eval_summary(issue_key: str, retrieved_context: list) -> str:
    """Generate a summary for evaluation (simplified version)."""
    if not retrieved_context:
        return f"No context available for {issue_key}."
    
    parts = [f"### 🧠 Context Brief for {issue_key}\n"]
    
    for node in retrieved_context[:5]:
        title = node.get("title", "Unknown")
        content = node.get("content", "")
        parts.append(f"**{title}**\n{content}\n")
    
    return "\n".join(parts)


def _extract_action_payload(action_plan) -> dict:
    """Extract the action payload for evaluation."""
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


def _update_eval_index(run_id: str, results: dict):
    """Update the evaluation index with the new run."""
    index_raw = storage.get("evaluation_index")
    index = json.loads(index_raw) if index_raw else {"runs": []}
    
    index["runs"].append({
        "run_id": run_id,
        "completed_at": results.get("completed_at"),
        "composite_avg": results.get("aggregate_scores", {}).get("composite_avg"),
        "total_tests": results.get("total_tests"),
        "error_count": results.get("error_count", 0)
    })
    
    # Keep only last 50 runs
    index["runs"] = index["runs"][-50:]
    
    storage.set("evaluation_index", json.dumps(index))