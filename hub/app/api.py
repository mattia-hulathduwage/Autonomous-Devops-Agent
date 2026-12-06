import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Agent, ContainerStat, Incident, User, get_db, utcnow
from app.diagnosis import tier1_rules, tier2_ai
from app.schemas import (
    ApprovalDecision,
    CommandOut,
    ContainerOut,
    ContainerReportRequest,
    HeartbeatRequest,
    IncidentOut,
    LogPushRequest,
    LogsOut,
    RegisterRequest,
    ReportRequest,
    StatsOut,
    TelemetryRequest,
)
from app.security.auth import require_agent_key
from app.security.users import accessible_containers, current_user, require_container_access, require_super
from app.security.whitelist import is_whitelisted

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")

# Live container inventory, keyed by agent_id. Deliberately in-memory, not a DB
# table: this is a point-in-time status snapshot (like agent online/offline),
# not history worth persisting across restarts.
_container_inventory: dict[str, list[dict]] = {}

# Live log buffers for the dashboard's log viewer, keyed by (agent_id, container).
# Also in-memory: these are a rolling window of recent lines, not an audit log.
_LOG_BUFFER_LINES = 2000
_LOG_VIEW_TTL_SECONDS = 15  # stop asking the agent to stream once nobody has looked for this long


@dataclass
class _LogBuffer:
    lines: deque = field(default_factory=lambda: deque(maxlen=_LOG_BUFFER_LINES))  # (seq, text)
    next_seq: int = 1
    epoch: int = 0
    last_viewed: float = field(default_factory=time.monotonic)


_log_buffers: dict[tuple[str, str], _LogBuffer] = {}
_log_lock = threading.Lock()

# Resource history for the container charts is stored in the container_stats
# table. Network/disk arrive from the agent as cumulative byte counters; the hub
# keeps each container's previous counters here (in memory) to turn them into
# per-second rates before saving. After a hub restart the first reading for each
# container simply has no rate yet.
_COUNTERS = {
    "net_rx_bytes": "net_rx_bps",
    "net_tx_bytes": "net_tx_bps",
    "block_read_bytes": "block_read_bps",
    "block_write_bytes": "block_write_bps",
}
_RATE_MAX_GAP_SECONDS = 60  # a long silence isn't a rate over that whole gap
_STATS_TARGET_POINTS = 360  # roughly one point per 2-3px of chart width
_STATS_CLEANUP_EVERY_SECONDS = 10 * 60

_last_counters: dict[tuple[str, str], tuple[float, dict]] = {}  # (agent, container) -> (unix time, counters)
_stats_lock = threading.Lock()
_last_cleanup = 0.0


def _rates(key: tuple[str, str], counters: dict, now: float) -> dict:
    """Per-second rates since this container's previous reading (None where unknown)."""
    with _stats_lock:
        prev = _last_counters.get(key)
        _last_counters[key] = (now, counters)
    out = {rate: None for rate in _COUNTERS.values()}
    if prev is None:
        return out
    prev_at, prev_counters = prev
    elapsed = now - prev_at
    if elapsed <= 0 or elapsed > _RATE_MAX_GAP_SECONDS:
        return out
    for counter, rate in _COUNTERS.items():
        a, b = prev_counters.get(counter), counters.get(counter)
        if a is not None and b is not None and b >= a:  # b < a: counters reset (container restarted)
            out[rate] = (b - a) / elapsed
    return out


def _save_stats(db: Session, agent_id: str, containers: list, now: float) -> None:
    global _last_cleanup
    for c in containers:
        if c.status != "running":
            continue  # a stopped container has no usage; the gap shows on the chart
        rates = _rates((agent_id, c.name), {k: getattr(c, k) for k in _COUNTERS}, now)
        db.add(
            ContainerStat(
                agent_id=agent_id,
                container_name=c.name,
                ts=int(now),
                cpu_percent=c.cpu_percent,
                memory_usage_mb=c.memory_usage_mb,
                memory_percent=c.memory_percent,
                **rates,
            )
        )
    if now - _last_cleanup >= _STATS_CLEANUP_EVERY_SECONDS:
        _last_cleanup = now
        cutoff = int(now) - settings.stats_retention_days * 86400
        deleted = db.execute(delete(ContainerStat).where(ContainerStat.ts < cutoff)).rowcount
        if deleted:
            logger.info("deleted %d container readings older than %d days", deleted, settings.stats_retention_days)
    db.commit()


# ---------- Agent lifecycle ----------

@router.post("/agents/register")
def register_agent(body: RegisterRequest, db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.agent_id == body.agent_id))
    if agent is None:
        agent = Agent(agent_id=body.agent_id, hostname=body.hostname)
        db.add(agent)
    else:
        agent.hostname = body.hostname
        agent.last_heartbeat = utcnow()
    db.commit()
    return {"ok": True}


@router.post("/heartbeat", dependencies=[Depends(require_agent_key)])
def heartbeat(body: HeartbeatRequest, db: Session = Depends(get_db)):
    agent = db.scalar(select(Agent).where(Agent.agent_id == body.agent_id))
    if agent is None:
        agent = Agent(agent_id=body.agent_id)
        db.add(agent)
    agent.last_heartbeat = utcnow()
    db.commit()
    return {"ok": True}


@router.get("/agents", dependencies=[Depends(current_user)])
def list_agents(db: Session = Depends(get_db)):
    agents = db.scalars(select(Agent)).all()
    out = []
    for a in agents:
        stale = (utcnow() - a.last_heartbeat).total_seconds()
        out.append(
            {
                "agent_id": a.agent_id,
                "hostname": a.hostname,
                "last_heartbeat": a.last_heartbeat.replace(tzinfo=timezone.utc).isoformat(),
                "online": stale < settings.heartbeat_stale_seconds,
            }
        )
    return out


# ---------- Live container inventory (used by the dashboard) ----------

@router.post("/containers", dependencies=[Depends(require_agent_key)])
def report_containers(body: ContainerReportRequest, db: Session = Depends(get_db)):
    now = utcnow().replace(tzinfo=timezone.utc).isoformat()
    _container_inventory[body.agent_id] = [
        {**c.model_dump(), "agent_id": body.agent_id, "updated_at": now} for c in body.containers
    ]
    _save_stats(db, body.agent_id, body.containers, time.time())
    return {"ok": True}


@router.get("/containers", response_model=list[ContainerOut])
def list_containers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = accessible_containers(db, user)
    out: list[dict] = []
    for containers in _container_inventory.values():
        out.extend(c for c in containers if allowed is None or (c["agent_id"], c["name"]) in allowed)
    return out


@router.get("/containers/{agent_id}/{container_name}/stats", response_model=StatsOut)
def get_container_stats(
    agent_id: str,
    container_name: str,
    range_seconds: int = Query(900, alias="range", ge=60, description="How far back to look, in seconds"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """CPU, memory, network and disk readings for one container over the last
    `range` seconds, averaged into about 360 time buckets so a 7-day chart stays
    as light as a 5-minute one."""
    require_container_access(db, user, agent_id, container_name)
    range_seconds = min(range_seconds, settings.stats_retention_days * 86400)
    now = int(time.time())
    step = max(1, -(-range_seconds // _STATS_TARGET_POINTS))  # ceil division
    bucket = (ContainerStat.ts // step).label("bucket")  # floor division; plain / is true division in SQLAlchemy 2

    rows = db.execute(
        select(
            bucket,
            func.avg(ContainerStat.cpu_percent),
            func.avg(ContainerStat.memory_usage_mb),
            func.avg(ContainerStat.memory_percent),
            func.avg(ContainerStat.net_rx_bps),
            func.avg(ContainerStat.net_tx_bps),
            func.avg(ContainerStat.block_read_bps),
            func.avg(ContainerStat.block_write_bps),
        )
        .where(
            ContainerStat.agent_id == agent_id,
            ContainerStat.container_name == container_name,
            ContainerStat.ts >= now - range_seconds,
        )
        .group_by(bucket)
        .order_by(bucket)
    ).all()

    fields = (
        "cpu_percent", "memory_usage_mb", "memory_percent",
        "net_rx_bps", "net_tx_bps", "block_read_bps", "block_write_bps",
    )
    points = [
        {"t": _iso(int(r[0]) * step), **dict(zip(fields, r[1:]))}
        for r in rows
    ]

    # Restarts the system carried out in this window, marked on the charts.
    # resolved_at is when the agent reported the restart done (naive UTC).
    since = datetime.fromtimestamp(now - range_seconds, timezone.utc).replace(tzinfo=None)
    restarts = db.scalars(
        select(Incident)
        .where(
            Incident.agent_id == agent_id,
            Incident.container_name == container_name,
            Incident.action.in_(("restart_container", "start_dependencies")),  # both restart it
            Incident.status.in_(("succeeded", "failed")),
            Incident.resolved_at >= since,
        )
        .order_by(Incident.resolved_at)
    ).all()
    events = [
        {
            "t": i.resolved_at.replace(tzinfo=timezone.utc).isoformat(),
            "incident_id": i.id,
            "succeeded": i.status == "succeeded",
            "reason": i.signal,
        }
        for i in restarts
    ]
    return {"now": _iso(now), "step_seconds": step, "points": points, "restarts": events}


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


# ---------- Live container logs (dashboard <- hub <- agent) ----------

@router.get("/containers/{agent_id}/{container_name}/logs", response_model=LogsOut)
def get_container_logs(
    agent_id: str,
    container_name: str,
    after: int = 0,
    epoch: int = -1,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Polled by the log viewer. Calling it is also what keeps the agent streaming:
    it marks the container as being viewed. Pass back the epoch/last_seq from the
    previous response to get only new lines; if the epoch changed (agent
    re-attached), the full buffer comes back and the client should replace."""
    require_container_access(db, user, agent_id, container_name)
    with _log_lock:
        buf = _log_buffers.setdefault((agent_id, container_name), _LogBuffer())
        buf.last_viewed = time.monotonic()
        full = epoch != buf.epoch
        lines = [{"seq": n, "text": t} for n, t in buf.lines if full or n > after]
        return {"epoch": buf.epoch, "lines": lines, "last_seq": buf.next_seq - 1}


@router.get("/agents/{agent_id}/log-subscriptions", response_model=list[str], dependencies=[Depends(require_agent_key)])
def log_subscriptions(agent_id: str):
    now = time.monotonic()
    with _log_lock:
        for key in [k for k, b in _log_buffers.items() if now - b.last_viewed > _LOG_VIEW_TTL_SECONDS]:
            del _log_buffers[key]
        return [name for (aid, name) in _log_buffers if aid == agent_id]


@router.post("/agents/{agent_id}/logs", dependencies=[Depends(require_agent_key)])
def push_container_logs(agent_id: str, body: LogPushRequest):
    with _log_lock:
        buf = _log_buffers.get((agent_id, body.container_name))
        if buf is None:
            return {"ok": True, "subscribed": False}  # viewer went away; agent will stop on its next sync
        if body.reset:
            buf.lines.clear()
            buf.epoch += 1
        for text in body.lines:
            buf.lines.append((buf.next_seq, text))
            buf.next_seq += 1
    return {"ok": True, "subscribed": True}


# ---------- Telemetry ingestion + diagnosis pipeline ----------

@router.post("/telemetry", response_model=IncidentOut, dependencies=[Depends(require_agent_key)])
def ingest_telemetry(body: TelemetryRequest, db: Session = Depends(get_db)):
    # A container that stays broken gets re-reported every debounce window. If the
    # same problem already has an open incident (awaiting approval, or a fix is
    # queued/in flight), return that instead of opening a duplicate and paying for
    # another Tier 2 call. Compare signal kinds, not values: "resource:cpu_high
    # (93.1%)" and "(95.4%)" are the same problem. Compare the Tier 1 rule too, so
    # a new known failure isn't hidden behind an unrelated incident that happens to
    # share a signal (e.g. both "status:unhealthy").
    match = tier1_rules.diagnose(body.signal, body.log_snippet)
    rule = match.rule_name if match else None
    kind = body.signal.split(" (")[0]
    open_incidents = db.scalars(
        select(Incident)
        .where(
            Incident.agent_id == body.agent_id,
            Incident.container_name == body.container_name,
            Incident.status.in_(("pending_approval", "authorized", "dispatched")),
        )
        .order_by(Incident.detected_at.desc())
    ).all()
    for existing in open_incidents:
        existing_match = tier1_rules.diagnose(existing.signal, existing.log_snippet)
        existing_rule = existing_match.rule_name if existing_match else None
        if existing.signal.split(" (")[0] == kind and existing_rule == rule:
            logger.info(
                "Incident #%s on %s still open (%s); not re-diagnosing", existing.id, body.container_name, existing.status
            )
            return existing

    incident = Incident(
        agent_id=body.agent_id,
        container_name=body.container_name,
        signal=body.signal,
        log_snippet=body.log_snippet,
        cpu_percent=body.cpu_percent,
        memory_percent=body.memory_percent,
    )

    if match is not None:
        incident.diagnosis_tier = "tier1"
        incident.reasoning = f"Tier 1 rule matched: {match.rule_name}"
        incident.action = match.action
        incident.status = "authorized" if is_whitelisted(match.action) else "pending_approval"
    else:
        ai = tier2_ai.diagnose(body.container_name, body.log_snippet)
        if ai is None:
            incident.diagnosis_tier = "unmatched"
            incident.reasoning = "No Tier 1 rule matched; Tier 2 AI unavailable or failed"
            incident.status = "pending_approval"
        else:
            incident.diagnosis_tier = "tier2"
            incident.reasoning = f"Gemini (confidence {ai.confidence:.2f}): {ai.reasoning}"
            incident.action = ai.action
            incident.command = ai.command
            incident.fix_description = ai.fix_description
            confident_enough = ai.confidence >= settings.ai_confidence_threshold
            incident.status = (
                "authorized" if (is_whitelisted(ai.action) and confident_enough) else "pending_approval"
            )

    db.add(incident)
    db.commit()
    db.refresh(incident)
    logger.info("Incident #%s on %s -> %s (%s)", incident.id, incident.container_name, incident.status, incident.action)
    return incident


# ---------- Incident / approval queue (used by the dashboard) ----------

@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Incident).order_by(Incident.detected_at.desc()).limit(200)
    allowed = accessible_containers(db, user)
    if allowed is not None:
        if not allowed:
            return []
        query = query.where(tuple_(Incident.agent_id, Incident.container_name).in_(list(allowed)))
    return db.scalars(query).all()


# Approval requests (the human second check) go to super users only.
@router.post("/incidents/{incident_id}/decision", response_model=IncidentOut, dependencies=[Depends(require_super)])
def decide_incident(incident_id: int, body: ApprovalDecision, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "incident not found")
    if incident.status != "pending_approval":
        raise HTTPException(409, f"incident is '{incident.status}', not pending_approval")
    if body.approve:
        # Whitelisted actions run via their fixed handler. A non-whitelisted action
        # can still be approved for one-time dispatch, but only if the AI attached
        # an actual command for the agent to run — a human is approving that exact
        # command by approving this incident.
        if not is_whitelisted(incident.action) and not incident.command:
            raise HTTPException(400, "cannot approve: no command was proposed for this non-whitelisted action")
        incident.status = "authorized"
    else:
        incident.status = "rejected"
        incident.resolved_at = utcnow()
    db.commit()
    db.refresh(incident)
    return incident


# ---------- Command dispatch + outcome reporting (used by the agent) ----------

@router.get("/agents/{agent_id}/commands", response_model=list[CommandOut], dependencies=[Depends(require_agent_key)])
def poll_commands(agent_id: str, db: Session = Depends(get_db)):
    pending = db.scalars(
        select(Incident)
        .where(Incident.agent_id == agent_id, Incident.status == "authorized")
        .order_by(Incident.detected_at.asc())
    ).all()
    commands = [
        CommandOut(incident_id=i.id, container_name=i.container_name, action=i.action, command=i.command)
        for i in pending
    ]
    for i in pending:
        i.status = "dispatched"  # prevent re-delivery on the next poll before the agent reports back
    db.commit()
    return commands


@router.post("/incidents/{incident_id}/report", dependencies=[Depends(require_agent_key)])
def report_outcome(incident_id: int, body: ReportRequest, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "incident not found")
    incident.status = "succeeded" if body.success else "failed"
    incident.outcome_detail = body.detail
    incident.resolved_at = utcnow()
    db.commit()
    return {"ok": True}
