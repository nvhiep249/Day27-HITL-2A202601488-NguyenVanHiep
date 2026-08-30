import json
import os
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    """Schema representing an immutable audit trail entry for agent & human decisions."""
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="ISO format timestamp of when the decision occurred"
    )
    agent_id: str = Field(
        default="churn-risk-agent",
        description="Identifier of the agent or model proposing the action"
    )
    action: str = Field(
        description="The action executed, aborted, or modified"
    )
    confidence: float = Field(
        description="Agent's confidence score (0.0 to 1.0)"
    )
    reviewer_id: str = Field(
        description="Identifier of the reviewer (e.g., operator_01) or 'system_auto' for automated flows"
    )
    decision: str = Field(
        description="Final decision outcome: 'approve', 'reject', 'edit', or 'auto_executed'"
    )


AUDIT_LOG_FILE = os.path.join(os.path.dirname(__file__), "audit_log.json")


def save_audit_entry(entry: AuditEntry, filepath: str = AUDIT_LOG_FILE) -> None:
    """Appends an AuditEntry to the JSON audit trail file."""
    logs: List[dict] = []
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                logs = json.load(f)
        except Exception:
            logs = []

    logs.append(entry.model_dump())

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)


def load_audit_logs(filepath: str = AUDIT_LOG_FILE) -> List[dict]:
    """Loads all audit logs from the JSON file."""
    if not os.path.exists(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []
