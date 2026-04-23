from typing import Dict, Any

def routing_logic(state: Dict[str, Any]) -> str:
    """
    Decides the next node based on the evaluation phase.
    If escalate flag is true, go to HITL wait queue.
    Otherwise, finalize the output.
    """
    if state.get("escalate", False):
        return "escalate"
    else:
        return "respond"
