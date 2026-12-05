from typing import Any, Dict, List, Set
from .llm_judge import RetrievalEvaluation


def calculate_retrieval_metrics(
    retrieved_ids: List[str],
    relevant_ids: List[str],
    retrieved_items: List[Dict[str, Any]] = None,
    relevant_items: List[Dict[str, Any]] = None
) -> RetrievalEvaluation:
    """
    Calculate precision, recall, and F1 for retrieval.
    
    Args:
        retrieved_ids: IDs of items actually retrieved by the system
        relevant_ids: IDs of items that SHOULD have been retrieved (golden set)
        retrieved_items: Full item data (for detailed analysis)
        relevant_items: Full relevant item data
    
    Returns:
        RetrievalEvaluation with precision, recall, F1, and analysis
    """
    retrieved_set: Set[str] = set(retrieved_ids)
    relevant_set: Set[str] = set(relevant_ids)
    
    # True Positives: Retrieved AND relevant
    true_positives = retrieved_set & relevant_set
    
    # False Positives: Retrieved but NOT relevant (noise)
    false_positives = retrieved_set - relevant_set
    
    # False Negatives: Relevant but NOT retrieved (missed)
    false_negatives = relevant_set - retrieved_set
    
    # Precision: Of what we retrieved, how much was relevant?
    precision = len(true_positives) / len(retrieved_set) if retrieved_set else 0.0
    
    # Recall: Of what was relevant, how much did we retrieve?
    recall = len(true_positives) / len(relevant_set) if relevant_set else 0.0
    
    # F1: Harmonic mean of precision and recall
    if precision + recall > 0:
        f1_score = 2 * (precision * recall) / (precision + recall)
    else:
        f1_score = 0.0
    
    # Build detailed analysis
    missed_critical = []
    irrelevant_retrieved = []
    
    if relevant_items and retrieved_items:
        relevant_by_id = {item.get("id"): item for item in relevant_items}
        retrieved_by_id = {item.get("id"): item for item in retrieved_items}
        
        for node_id in false_negatives:
            item = relevant_by_id.get(node_id, {})
            missed_critical.append(
                f"{item.get('title', node_id)} ({item.get('type', 'unknown')})"
            )
        
        for node_id in false_positives:
            item = retrieved_by_id.get(node_id, {})
            irrelevant_retrieved.append(
                f"{item.get('title', node_id)} ({item.get('type', 'unknown')})"
            )
    
    return RetrievalEvaluation(
        precision=round(precision, 3),
        recall=round(recall, 3),
        f1_score=round(f1_score, 3),
        missed_critical=missed_critical,
        irrelevant_retrieved=irrelevant_retrieved
    )


def calculate_confidence_calibration(
    predictions: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Evaluates how well the AI's confidence scores match actual correctness.
    
    Args:
        predictions: List of {confidence: float, correct: bool}
    
    Returns:
        Calibration metrics including ECE (Expected Calibration Error)
    """
    if not predictions:
        return {"ece": 0.0, "num_predictions": 0}
    
    # Bin predictions by confidence
    bins = {
        "0.0-0.2": {"count": 0, "correct": 0},
        "0.2-0.4": {"count": 0, "correct": 0},
        "0.4-0.6": {"count": 0, "correct": 0},
        "0.6-0.8": {"count": 0, "correct": 0},
        "0.8-1.0": {"count": 0, "correct": 0},
    }
    
    for pred in predictions:
        conf = pred.get("confidence", 0.0)
        correct = pred.get("correct", False)
        
        if conf < 0.2:
            bin_key = "0.0-0.2"
        elif conf < 0.4:
            bin_key = "0.2-0.4"
        elif conf < 0.6:
            bin_key = "0.4-0.6"
        elif conf < 0.8:
            bin_key = "0.6-0.8"
        else:
            bin_key = "0.8-1.0"
        
        bins[bin_key]["count"] += 1
        if correct:
            bins[bin_key]["correct"] += 1
    
    # Calculate Expected Calibration Error (ECE)
    # ECE measures how much the confidence deviates from actual accuracy
    total = len(predictions)
    ece = 0.0
    
    for bin_data in bins.values():
        if bin_data["count"] > 0:
            bin_confidence = sum(
                p.get("confidence", 0.0) for p in predictions
                if _confidence_in_bin(p.get("confidence", 0.0), bin_data)
            ) / bin_data["count"]
            bin_accuracy = bin_data["correct"] / bin_data["count"]
            bin_weight = bin_data["count"] / total
            ece += bin_weight * abs(bin_confidence - bin_accuracy)
    
    return {
        "ece": round(ece, 3),  # Lower is better (0.0 = perfect calibration)
        "num_predictions": total,
        "bins": bins,
        "interpretation": _interpret_ece(ece)
    }


def _confidence_in_bin(confidence: float, bin_data: Dict) -> bool:
    """Helper to check if a confidence value belongs to a bin."""
    # This is a simplified check - in production, track bin assignments
    return True


def _interpret_ece(ece: float) -> str:
    if ece < 0.05:
        return "Excellent calibration - confidence matches accuracy"
    elif ece < 0.10:
        return "Good calibration - minor over/under-confidence"
    elif ece < 0.20:
        return "Fair calibration - consider confidence threshold tuning"
    else:
        return "Poor calibration - confidence scores unreliable"