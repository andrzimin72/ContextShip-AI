import os
import json
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from openai import OpenAI

logger = logging.getLogger()

# ==========================================
# CONFIG
# ==========================================
JUDGE_API_KEY = os.environ.get("JUDGE_API_KEY", os.environ.get("OPENAI_API_KEY"))
JUDGE_BASE_URL = os.environ.get("JUDGE_BASE_URL", "https://api.openai.com/v1")
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "gpt-4o")  # Use a strong model for judging

judge_client = OpenAI(api_key=JUDGE_API_KEY, base_url=JUDGE_BASE_URL)


# ==========================================
# EVALUATION SCHEMAS (Pydantic)
# ==========================================
class DimensionScore(BaseModel):
    """Score for a single evaluation dimension."""
    dimension: str = Field(description="Name of the dimension being evaluated")
    score: float = Field(ge=0.0, le=1.0, description="Score from 0.0 to 1.0")
    reasoning: str = Field(description="Step-by-step reasoning for this score")
    issues: List[str] = Field(default_factory=list, description="Specific problems found")
    strengths: List[str] = Field(default_factory=list, description="What was done well")


class SummaryEvaluation(BaseModel):
    """Complete evaluation of an AI summary."""
    accuracy: DimensionScore = Field(description="Are facts correct?")
    completeness: DimensionScore = Field(description="Are all key points covered?")
    faithfulness: DimensionScore = Field(description="Any hallucinations?")
    relevance: DimensionScore = Field(description="Is content relevant to the issue?")
    actionability: DimensionScore = Field(description="Can devs act on this?")
    overall_score: float = Field(ge=0.0, le=1.0, description="Weighted average")
    overall_reasoning: str = Field(description="Summary of evaluation")


class RetrievalEvaluation(BaseModel):
    """Evaluation of retrieval quality."""
    precision: float = Field(ge=0.0, le=1.0, description="% of retrieved items that are relevant")
    recall: float = Field(ge=0.0, le=1.0, description="% of relevant items that were retrieved")
    f1_score: float = Field(ge=0.0, le=1.0, description="Harmonic mean of precision and recall")
    missed_critical: List[str] = Field(default_factory=list, description="Important items not retrieved")
    irrelevant_retrieved: List[str] = Field(default_factory=list, description="Noise in results")


class ActionEvaluation(BaseModel):
    """Evaluation of automated action decision."""
    correct_action: bool = Field(description="Did AI choose the right action type?")
    correct_payload: bool = Field(description="Is the action payload appropriate?")
    confidence_calibration: float = Field(
        ge=0.0, le=1.0,
        description="How well does confidence match correctness? (1.0 = perfect)"
    )
    reasoning: str


# ==========================================
# LLM-AS-JUDGE: SUMMARY EVALUATION
# ==========================================
def judge_summary(
    issue_context: str,
    source_context: str,
    generated_summary: str,
    expected_facts: List[str]
) -> SummaryEvaluation:
    """
    Uses a strong LLM to evaluate the quality of a generated summary.
    
    Args:
        issue_context: The Jira issue being analyzed
        source_context: The raw context retrieved from the knowledge graph
        generated_summary: The AI-generated summary to evaluate
        expected_facts: Key facts that MUST appear in the summary
    
    Returns:
        Structured evaluation with scores for each dimension
    """
    system_prompt = """
    You are an expert AI quality evaluator for enterprise software engineering tools.
    
    Your job is to rigorously evaluate AI-generated summaries that help developers 
    understand the context of their work.
    
    Evaluate on these 5 dimensions (score 0.0 to 1.0):
    
    1. ACCURACY: Are all stated facts correct and supported by the source context?
       - 1.0: All facts are correct and verifiable
       - 0.5: Some minor inaccuracies
       - 0.0: Major factual errors or contradictions
    
    2. COMPLETENESS: Are all expected key facts covered?
       - 1.0: All expected facts are present
       - 0.5: Some key facts missing
       - 0.0: Critical information omitted
    
    3. FAITHFULNESS: Is there any hallucination (information not in source)?
       - 1.0: Everything is grounded in source
       - 0.5: Minor unsupported claims
       - 0.0: Significant hallucinations
    
    4. RELEVANCE: Is the content relevant to the issue?
       - 1.0: Perfectly focused on the issue
       - 0.5: Some tangential information
       - 0.0: Mostly irrelevant
    
    5. ACTIONABILITY: Can a developer act on this information?
       - 1.0: Clear, specific, actionable
       - 0.5: Somewhat vague
       - 0.0: Too abstract to be useful
    
    You MUST return valid JSON matching the SummaryEvaluation schema.
    Be strict but fair. Provide specific evidence for your scores.
    """
    
    user_prompt = f"""
    ## ISSUE CONTEXT
    {issue_context}
    
    ## SOURCE CONTEXT (Retrieved from Knowledge Graph)
    {source_context}
    
    ## GENERATED SUMMARY (TO EVALUATE)
    {generated_summary}
    
    ## EXPECTED KEY FACTS (Must appear in summary)
    {json.dumps(expected_facts, indent=2)}
    
    Evaluate the summary rigorously. Return JSON matching SummaryEvaluation schema.
    """
    
    try:
        completion = judge_client.beta.chat.completions.parse(
            model=JUDGE_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format=SummaryEvaluation,
            temperature=0.1,  # Low temperature for consistent judging
        )
        
        evaluation = completion.choices[0].message.parsed
        
        # Calculate overall score as weighted average
        weights = {
            "accuracy": 0.30,
            "completeness": 0.25,
            "faithfulness": 0.25,
            "relevance": 0.10,
            "actionability": 0.10
        }
        
        overall = (
            weights["accuracy"] * evaluation.accuracy.score +
            weights["completeness"] * evaluation.completeness.score +
            weights["faithfulness"] * evaluation.faithfulness.score +
            weights["relevance"] * evaluation.relevance.score +
            weights["actionability"] * evaluation.actionability.score
        )
        evaluation.overall_score = round(overall, 3)
        
        return evaluation
        
    except Exception as e:
        logger.error(f"LLM judge failed: {e}")
        # Return a neutral evaluation on failure
        return SummaryEvaluation(
            accuracy=DimensionScore(dimension="accuracy", score=0.5, reasoning=f"Judge failed: {e}"),
            completeness=DimensionScore(dimension="completeness", score=0.5, reasoning="Judge failed"),
            faithfulness=DimensionScore(dimension="faithfulness", score=0.5, reasoning="Judge failed"),
            relevance=DimensionScore(dimension="relevance", score=0.5, reasoning="Judge failed"),
            actionability=DimensionScore(dimension="actionability", score=0.5, reasoning="Judge failed"),
            overall_score=0.5,
            overall_reasoning=f"Evaluation failed: {e}"
        )


# ==========================================
# LLM-AS-JUDGE: ACTION EVALUATION
# ==========================================
def judge_action(
    issue_context: str,
    source_context: str,
    action_taken: Dict[str, Any],
    expected_action: Dict[str, Any]
) -> ActionEvaluation:
    """
    Evaluates whether the AI chose the correct automated action.
    """
    system_prompt = """
    You are an expert evaluator for AI automation decisions in software engineering.
    
    Evaluate whether the AI's automated action decision was correct given the context.
    
    Consider:
    - Was the action TYPE correct? (create ticket vs flag PR vs alert vs no action)
    - Was the action PAYLOAD appropriate? (correct project, severity, message, etc.)
    - Was the confidence level well-calibrated? (high confidence for clear cases, low for ambiguous)
    
    Return valid JSON matching ActionEvaluation schema.
    """
    
    user_prompt = f"""
    ## ISSUE CONTEXT
    {issue_context}
    
    ## SOURCE CONTEXT
    {source_context}
    
    ## ACTION TAKEN BY AI
    {json.dumps(action_taken, indent=2)}
    
    ## EXPECTED ACTION
    {json.dumps(expected_action, indent=2)}
    
    Evaluate the AI's decision. Return JSON matching ActionEvaluation schema.
    """
    
    try:
        completion = judge_client.beta.chat.completions.parse(
            model=JUDGE_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format=ActionEvaluation,
            temperature=0.1,
        )
        
        return completion.choices[0].message.parsed
        
    except Exception as e:
        logger.error(f"Action judge failed: {e}")
        return ActionEvaluation(
            correct_action=False,
            correct_payload=False,
            confidence_calibration=0.5,
            reasoning=f"Evaluation failed: {e}"
        )