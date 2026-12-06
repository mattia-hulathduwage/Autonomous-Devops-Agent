from datetime import datetime, timezone

from pydantic import BaseModel, field_serializer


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
    command: str
    fix_description: str
    status: str
    outcome_detail: str

    class Config:
        from_attributes = True

    @field_serializer("detected_at", "resolved_at")
    def _serialize_utc(self, value: datetime | None) -> str | None:
        # Stored values are naive-but-UTC (see database.utcnow). Stamp the UTC
        # offset back on at the API boundary so the frontend's `new Date(...)`
        # doesn't misread them as local time.
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc).isoformat()


class ContainerSnapshotIn(BaseModel):
    name: str
    container_id: str
    image: str
    status: str
    cpu_percent: float | None = None
    memory_percent: float | None = None
    memory_usage_mb: float | None = None
    started_at: str | None = None
    health: str | None = None  # healthy/unhealthy/starting; None = no health check
    # Cumulative byte counters since the container started (None = not reported).
    net_rx_bytes: int | None = None
    net_tx_bytes: int | None = None
    block_read_bytes: int | None = None
    block_write_bytes: int | None = None


class ContainerReportRequest(BaseModel):
    agent_id: str
    containers: list[ContainerSnapshotIn]


class ContainerOut(ContainerSnapshotIn):
    agent_id: str
    updated_at: str


class StatsPoint(BaseModel):
    t: str  # ISO timestamp of the start of this point's time bucket
    cpu_percent: float | None
    memory_usage_mb: float | None
    memory_percent: float | None
    # Bytes per second, averaged over the bucket (None = no reading).
    net_rx_bps: float | None
    net_tx_bps: float | None
    block_read_bps: float | None
    block_write_bps: float | None


class RestartEvent(BaseModel):
    t: str  # when the restart finished (ISO, UTC)
    incident_id: int
    succeeded: bool
    reason: str  # the incident's signal, e.g. "resource:memory_high (96.9%)"


class StatsOut(BaseModel):
    now: str  # hub time the window ends at
    step_seconds: int  # width of each point's time bucket
    points: list[StatsPoint]
    restarts: list[RestartEvent] = []  # restarts the system carried out in this window


class CommandOut(BaseModel):
    incident_id: int
    container_name: str
    action: str
    command: str = ""


class ReportRequest(BaseModel):
    success: bool
    detail: str = ""


class ApprovalDecision(BaseModel):
    approve: bool


class LogPushRequest(BaseModel):
    container_name: str
    lines: list[str] = []
    reset: bool = False  # agent (re)attached and is resending the tail: drop the old buffer


class LogLine(BaseModel):
    seq: int
    text: str


class LogsOut(BaseModel):
    epoch: int  # 0 = agent hasn't attached yet; changes whenever the buffer is reset
    lines: list[LogLine]
    last_seq: int


# ---------- Users, organisations and apps ----------

class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    org_ids: list[int]


class LoginResponse(BaseModel):
    token: str
    user: UserOut


class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "user"
    org_ids: list[int] = []


class UserUpdate(BaseModel):
    password: str | None = None
    role: str | None = None
    org_ids: list[int] | None = None


class NameIn(BaseModel):
    name: str
    description: str = ""


class ContainerRef(BaseModel):
    agent_id: str
    container_name: str


class AppOut(BaseModel):
    id: int
    name: str
    description: str = ""
    containers: list[ContainerRef]


class OrgOut(BaseModel):
    id: int
    name: str
    description: str = ""
    apps: list[AppOut]
