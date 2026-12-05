import os
import json
import logging
from typing import Literal, Optional, Union, List
from pydantic import BaseModel, Field
from openai import OpenAI

logger = logging.getLogger()

# Initialize OpenAI client (Works with OpenAI, or can be pointed to Groq/Together)
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
ACTION_MODEL = os.environ.get("ACTION_MODEL", "gpt-4o-mini") # Fast and cheap for routing

client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)

# ==========================================
# 1. DEFINE THE ACTION SCHEMAS (Pydantic)
# ==========================================

class CreateJiraTicket(BaseModel):
    """Action to create a new Jira ticket for a missing task or bug."""
    project_key: str = Field(description="The Jira project key, e.g., 'ENG' or 'SEC'")
    summary: str = Field(description="A concise title for the ticket")
    priority: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="Ticket priority")
    description: str = Field(description="Detailed description of the work needed")

class FlagPullRequest(BaseModel):
    """Action to leave a warning comment on a Bitbucket/GitHub PR."""
    pr_url: str = Field(description="The URL of the Pull Request")
    comment: str = Field(description="The technical warning or instruction to leave")
    severity: Literal["blocking", "warning", "info"] = Field(description="How severe the issue is")

class SendSlackAlert(BaseModel):
    """Action to send an urgent message to a team channel."""
    channel_name: str = Field(description="The Slack channel name, e.g., '#eng-alerts'")
    message: str = Field(description="The alert message")
    mention_user: Optional[str] = Field(None, description="Slack user ID to mention, if urgent")

class NoAction(BaseModel):
    """Use this when the context is fine and no automated action is needed."""
    reason: str = Field(description="Brief reason why no action is required")

# The Master Router Schema
class ContextShipAction(BaseModel):
    """
    The final decision made by the AI. 
    Exactly ONE of the action fields should be populated.
    """
    reasoning: str = Field(description="Step-by-step logic for why this action was chosen")
    confidence_score: float = Field(ge=0.0, le=1.0, description="Confidence in this decision")
    
    # The actual action to take
    create_jira_ticket: Optional[CreateJiraTicket] = None
    flag_pull_request: Optional[FlagPullRequest] = None
    send_slack_alert: Optional[SendSlackAlert] = None
    no_action: Optional[NoAction] = None

    def get_primary_action_type(self) -> str:
        if self.create_jira_ticket: return "create_jira_ticket"
        if self.flag_pull_request: return "flag_pull_request"
        if self.send_slack_alert: return "send_slack_alert"
        return "no_action"


# ==========================================
# 2. THE EXTERNAL API CALL (Structured Output)
# ==========================================

def determine_next_action(issue_key: str, context_summary: str, visual_risks: List[str]) -> ContextShipAction:
    """
    Calls the external AI API with strict JSON schema enforcement 
    to decide if ContextShip should automate a workflow.
    """
    logger.info(f"Determining automated action for {issue_key}...")

    system_prompt = """
    You are the ContextShip Automation Engine. 
    Your job is to analyze the provided engineering context and visual risks, 
    and decide if an automated action is required to protect the codebase or speed up delivery.
    
    RULES:
    - If a critical security risk or missing compliance step is found, create a Jira ticket or send an alert.
    - If a PR is violating an architecture decision, flag the PR.
    - If everything looks good, select no_action.
    - Be conservative. Only take action if absolutely necessary.
    """

    user_prompt = f"""
    JIRA ISSUE: {issue_key}
    
    AI CONTEXT SUMMARY:
    {context_summary}
    
    VISUAL RISKS IDENTIFIED FROM DIAGRAMS:
    {json.dumps(visual_risks) if visual_risks else "None"}
    
    Decide the next automated action.
    """

    try:
        # THE MAGIC: OpenAI Structured Outputs
        # By passing pydantic_model=ContextShipAction, the API is FORCED 
        # to return valid JSON that perfectly matches our Python classes.
        completion = client.beta.chat.completions.parse(
            model=ACTION_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=ContextShipAction, # <--- This guarantees valid JSON!
        )

        action_plan = completion.choices[0].message.parsed
        
        logger.info(f"Action decided: {action_plan.get_primary_action_type()} with confidence {action_plan.confidence_score}")
        return action_plan

    except Exception as e:
        logger.error(f"Failed to generate structured action: {e}")
        # Fallback to safe "no action" if the API fails
        return ContextShipAction(
            reasoning=f"API error occurred: {str(e)}",
            confidence_score=0.0,
            no_action=NoAction(reason="System error during action planning")
        )


# ==========================================
# 3. THE EXECUTION ROUTER
# ==========================================

def execute_action(action_plan: ContextShipAction, issue_key: str):
    """
    Routes the validated Pydantic object to the correct Atlassian/Slack API.
    """
    action_type = action_plan.get_primary_action_type()
    
    if action_type == "no_action":
        logger.info("No automated action required.")
        return {"status": "skipped", "reason": action_plan.no_action.reason}

    elif action_type == "create_jira_ticket":
        payload = action_plan.create_jira_ticket
        logger.info(f"EXECUTING: Creating Jira ticket in {payload.project_key}")
        # In production: 
        # jira_client.create_issue(project=payload.project_key, summary=payload.summary, ...)
        return {"status": "success", "action": "jira_created", "details": payload.model_dump()}

    elif action_type == "flag_pull_request":
        payload = action_plan.flag_pull_request
        logger.info(f"EXECUTING: Flagging PR {payload.pr_url} with severity {payload.severity}")
        # In production:
        # bitbucket_client.add_comment(pr_url=payload.pr_url, body=payload.comment)
        return {"status": "success", "action": "pr_flagged", "details": payload.model_dump()}

    elif action_type == "send_slack_alert":
        payload = action_plan.send_slack_alert
        logger.info(f"EXECUTING: Sending Slack alert to {payload.channel_name}")
        # In production:
        # slack_client.send_message(channel=payload.channel_name, text=payload.message)
        return {"status": "success", "action": "slack_alerted", "details": payload.model_dump()}

    return {"status": "unknown_action"}