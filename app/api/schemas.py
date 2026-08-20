from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AgentRunRequest(BaseModel):
    agent_id: str
    task: str
    dry_run: bool = False


class AgentRunResponse(BaseModel):
    session_id: str
    task: str
    tool: str | None
    params: dict[str, Any] = Field(default_factory=dict)
    provider: str | None = None
    outcome: str | None = None
    matched_rule: str | None = None
    reason: str | None = None
    result: dict[str, Any] | None = None
    pending_id: str | None = None
    dry_run: bool = False
    message: str | None = None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    timestamp: datetime
    session_id: str
    agent_id: str
    tool: str
    params: dict[str, Any]
    outcome: str
    matched_rule: str | None
    reason: str | None
    result: dict[str, Any] | None


class AuditListResponse(BaseModel):
    items: list[AuditLogOut]
    total: int


class AuditStatsResponse(BaseModel):
    counts: dict[str, int]
    total: int


class PendingApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    resolved_at: datetime | None
    session_id: str
    agent_id: str
    tool: str
    params: dict[str, Any]
    matched_rule: str | None
    reason: str | None
    status: str
    resolver_note: str | None
    result: dict[str, Any] | None


class ApprovalActionRequest(BaseModel):
    note: str = ""


class PolicyRuleOut(BaseModel):
    id: str
    tool: str
    condition: str | None
    action: str
    reason: str


class PolicyResponse(BaseModel):
    rules: list[PolicyRuleOut]
    default_action: str


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    database: str
    llm_provider: str
