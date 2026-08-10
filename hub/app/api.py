import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Agent, Incident, get_db, utcnow
from app.diagnosis import tier1_rules, tier2_ai
from app.schemas import (
    ApprovalDecision,
    CommandOut,
    HeartbeatRequest,
    IncidentOut,
    RegisterRequest,
    ReportRequest,
    TelemetryRequest,
)
from app.security.auth import require_agent_key
from app.security.whitelist import is_whitelisted

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")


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


@router.get("/agents")
def list_agents(db: Session = Depends(get_db)):
    agents = db.scalars(select(Agent)).all()
    out = []
    for a in agents:
        stale = (utcnow() - a.last_heartbeat).total_seconds()
        out.append(
            {
                "agent_id": a.agent_id,
                "hostname": a.hostname,
                "last_heartbeat": a.last_heartbeat,
                "online": stale < settings.heartbeat_stale_seconds,
            }
        )
    return out


# ---------- Telemetry ingestion + diagnosis pipeline ----------

@router.post("/telemetry", response_model=IncidentOut, dependencies=[Depends(require_agent_key)])
def ingest_telemetry(body: TelemetryRequest, db: Session = Depends(get_db)):
    incident = Incident(
        agent_id=body.agent_id,
        container_name=body.container_name,
        signal=body.signal,
        log_snippet=body.log_snippet,
        cpu_percent=body.cpu_percent,
        memory_percent=body.memory_percent,
    )

    match = tier1_rules.diagnose(body.signal, body.log_snippet)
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
def list_incidents(db: Session = Depends(get_db)):
    incidents = db.scalars(select(Incident).order_by(Incident.detected_at.desc()).limit(200)).all()
    return incidents


@router.post("/incidents/{incident_id}/decision", response_model=IncidentOut)
def decide_incident(incident_id: int, body: ApprovalDecision, db: Session = Depends(get_db)):
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "incident not found")
    if incident.status != "pending_approval":
        raise HTTPException(409, f"incident is '{incident.status}', not pending_approval")
    if body.approve:
        if not is_whitelisted(incident.action):
            raise HTTPException(400, "cannot approve: action is not on the whitelist")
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
    commands = [CommandOut(incident_id=i.id, container_name=i.container_name, action=i.action) for i in pending]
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
