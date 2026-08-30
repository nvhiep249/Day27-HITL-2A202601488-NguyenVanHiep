import os
from datetime import datetime
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from models import AuditEntry, save_audit_entry


# ==============================================================================
# 1. State Definition (GraphState)
# ==============================================================================
class GraphState(TypedDict, total=False):
    """
    Persistent state for LangGraph workflow representing customer evaluation,
    agent proposals, confidence score, and human-in-the-loop decisions.
    """
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: Optional[str]  # "approve", "reject", "edit", or None
    customer_data: Optional[dict]
    action_details: Optional[str]   # Additional details, e.g. amount or notes
    execution_status: Optional[str] # "completed", "aborted", "auto_executed"
    reviewer_id: Optional[str]     # ID of the human operator who reviewed


# ==============================================================================
# 2. Agent Reasoning Node: evaluate_customer
# ==============================================================================
def evaluate_customer(state: GraphState) -> dict:
    """
    Simulates an AI Agent analyzing customer data (TOI, Churn Probability, Account Activity)
    and proposing a retention action with reasoning and confidence score.
    """
    customer_id = state.get("customer_id", "UNKNOWN")
    customer_data = state.get("customer_data") or {}

    churn_prob = customer_data.get("churn_probability", 0.5)
    toi = customer_data.get("toi", 50000000)  # Total Operating Income in VND
    scenario = customer_data.get("scenario")

    # Determine proposed action, confidence score, and reasoning
    if scenario == "high_risk_high_conf" or (churn_prob >= 0.7 and toi > 100000000):
        # Scenario: High churn risk VIP customer -> Requires credit limit increase
        proposed_action = "increase_credit_limit"
        confidence_score = 0.96
        reasoning = (
            f"Customer {customer_id} has high churn probability ({churn_prob:.2f}) and high TOI ({toi:,.0f} VND). "
            f"Increasing credit limit from 50M to 100M VND will incentivize retention."
        )
        action_details = "Increase credit limit by 50,000,000 VND"

    elif scenario == "low_risk_high_conf" or (churn_prob < 0.4):
        # Scenario: Low churn risk -> Standard appreciation email
        proposed_action = "send_email"
        confidence_score = 0.92
        reasoning = (
            f"Customer {customer_id} has moderate-to-low churn probability ({churn_prob:.2f}). "
            f"Standard loyalty appreciation email is sufficient without financial exposure."
        )
        action_details = "Send personalized VIP loyalty perk email"

    elif scenario == "low_risk_low_conf" or (0.4 <= churn_prob < 0.7):
        # Scenario: Ambiguous churn signals -> Email proposed with lower confidence
        proposed_action = "send_email"
        confidence_score = 0.80
        reasoning = (
            f"Customer {customer_id} has ambiguous activity patterns ({churn_prob:.2f} churn probability). "
            f"Agent recommends retention email with discount code, but confidence is below auto-execution threshold."
        )
        action_details = "Send retention email with 15% discount voucher"

    else:
        # Default fallback based on provided action or data
        proposed_action = state.get("proposed_action", "send_email")
        confidence_score = float(state.get("confidence_score", 0.88))
        reasoning = state.get("reasoning", "Standard customer evaluation logic applied.")
        action_details = state.get("action_details", "Execute proposed retention policy")

    return {
        "proposed_action": proposed_action,
        "confidence_score": confidence_score,
        "reasoning": reasoning,
        "action_details": action_details,
        "human_decision": None
    }


# ==============================================================================
# 3. Routing Logic: route_action
# ==============================================================================
def route_action(state: GraphState) -> str:
    """
    Determines next workflow step using a combination of Hard Policy Rules
    and Confidence Routing:
      - Rule 1 (Policy Override): 'increase_credit_limit' -> execute_high_risk_action
        (Always requires human review regardless of confidence score).
      - Rule 2 (Auto-Execute): Low-risk action ('send_email') and confidence >= 0.85 -> execute_low_risk_action.
      - Rule 3 (Escalate/Suggest): Any action with confidence < 0.85 -> execute_high_risk_action
        (Forces human review).
    """
    proposed_action = state.get("proposed_action", "")
    confidence = state.get("confidence_score", 0.0)

    # Rule 1: Hard Policy Override - High-risk financial action always demands Human Review
    if proposed_action == "increase_credit_limit":
        return "execute_high_risk_action"

    # Rule 2: Low-risk action with high confidence -> Auto-Execute
    if proposed_action == "send_email" and confidence >= 0.85:
        return "execute_low_risk_action"

    # Rule 3: Escalate / Suggest - Low confidence or unclassified action -> Human Review
    return "execute_high_risk_action"


# ==============================================================================
# 4. Action Execution Nodes
# ==============================================================================
def execute_low_risk_action(state: GraphState) -> dict:
    """
    Node that automatically executes safe/low-risk actions when confidence threshold is satisfied.
    Logs an automated audit entry to the audit trail.
    """
    action = state.get("proposed_action", "send_email")
    confidence = state.get("confidence_score", 0.0)
    customer_id = state.get("customer_id", "UNKNOWN")

    audit_entry = AuditEntry(
        timestamp=datetime.now().isoformat(),
        agent_id="churn-risk-agent",
        action=f"{action} for {customer_id}: {state.get('action_details', '')}",
        confidence=confidence,
        reviewer_id="system_auto",
        decision="auto_executed"
    )
    save_audit_entry(audit_entry)

    return {
        "execution_status": "auto_executed",
        "human_decision": "auto_approved"
    }


def execute_high_risk_action(state: GraphState) -> dict:
    """
    Node for high-risk or escalated actions that is paused via interrupt_before.
    When resumed with human_decision:
      - 'approve': Executes the proposed action.
      - 'reject': Aborts the proposed action.
      - 'edit': Executes the human-modified action.
    Logs the final human-reviewed decision into the audit trail.
    """
    human_decision = state.get("human_decision", "reject")
    action = state.get("proposed_action", "increase_credit_limit")
    confidence = state.get("confidence_score", 0.0)
    customer_id = state.get("customer_id", "UNKNOWN")
    reviewer_id = state.get("reviewer_id", "operator_01")
    action_details = state.get("action_details", "")

    if human_decision == "approve":
        status_msg = f"Action '{action}' APPROVED and successfully executed for customer {customer_id} ({action_details})."
        exec_status = "completed"
    elif human_decision == "edit":
        status_msg = f"Action '{action}' MODIFIED and executed for customer {customer_id} ({action_details})."
        exec_status = "completed_with_edit"
    else:  # reject
        status_msg = f"Action '{action}' REJECTED for customer {customer_id}. No action taken."
        exec_status = "aborted"

    # Persist in audit trail
    audit_entry = AuditEntry(
        timestamp=datetime.now().isoformat(),
        agent_id="churn-risk-agent",
        action=f"{action} for {customer_id}: {action_details}",
        confidence=confidence,
        reviewer_id=reviewer_id,
        decision=human_decision
    )
    save_audit_entry(audit_entry)

    return {
        "execution_status": exec_status,
        "reasoning": f"{state.get('reasoning', '')} | Outcome: {status_msg}"
    }


# ==============================================================================
# 5. Graph Assembly & Compilation with Interrupts
# ==============================================================================
def create_hitl_graph(checkpointer: Optional[MemorySaver] = None):
    """
    Builds and compiles the Human-in-the-Loop LangGraph workflow with MemorySaver
    and interrupt_before=['execute_high_risk_action'].
    """
    if checkpointer is None:
        checkpointer = MemorySaver()

    builder = StateGraph(GraphState)

    # Add Nodes
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)

    # Set Entry Point
    builder.set_entry_point("evaluate_customer")

    # Add Conditional Edges from Agent Evaluation
    builder.add_conditional_edges(
        "evaluate_customer",
        route_action,
        {
            "execute_low_risk_action": "execute_low_risk_action",
            "execute_high_risk_action": "execute_high_risk_action",
        }
    )

    # Connect execution nodes to Graph END
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)

    # Compile with checkpointer and interrupt_before
    compiled_graph = builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["execute_high_risk_action"]
    )

    return compiled_graph, checkpointer
