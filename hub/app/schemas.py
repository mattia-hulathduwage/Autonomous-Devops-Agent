from datetime import datetime

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    agent_id: str
    hostname: str = ""


class HeartbeatRequest(BaseModel):
    agent_id: str


class TelemetryRequest(BaseModel):
    agent_id: str
    container_name: str
    signal: str  # e.g. "status:exited", or a log line that tripped a threshold
    log_snippet: str = ""
    cpu_percent: float | None = None
    memory_percent: float | None = None


class IncidentOut(BaseModel):
    id: int
    agent_id: str
    container_name: str
    detected_at: datetime
    resolved_at: datetime | None
    signal: str
    log_snippet: str
    cpu_percent: float | None
    memory_percent: float | None
    diagnosis_tier: str
    reasoning: str
    action: str
    status: str
    outcome_detail: str

    class Config:
        from_attributes = True


class CommandOut(BaseModel):
    incident_id: int
    container_name: str
    action: str


class ReportRequest(BaseModel):
    success: bool
    detail: str = ""


class ApprovalDecision(BaseModel):
    approve: bool
