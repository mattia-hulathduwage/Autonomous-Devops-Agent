from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def utcnow() -> datetime:
    # Naive UTC on purpose: SQLite drops tzinfo on round-trip, so storing aware
    # datetimes here would make every comparison against a freshly-read row
    # raise "can't subtract offset-naive and offset-aware datetimes". Everything
    # in this app treats naive datetimes as UTC consistently instead.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[str] = mapped_column(unique=True, index=True)
    hostname: Mapped[str] = mapped_column(default="")
    registered_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_heartbeat: Mapped[datetime] = mapped_column(default=utcnow)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[str] = mapped_column(index=True)
    container_name: Mapped[str] = mapped_column(default="")
    detected_at: Mapped[datetime] = mapped_column(default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)

    signal: Mapped[str] = mapped_column(default="")  # e.g. container status or log line that triggered this
    log_snippet: Mapped[str] = mapped_column(default="")
    cpu_percent: Mapped[float | None] = mapped_column(default=None)
    memory_percent: Mapped[float | None] = mapped_column(default=None)

    diagnosis_tier: Mapped[str] = mapped_column(default="")  # "tier1" | "tier2" | "unmatched"
    reasoning: Mapped[str] = mapped_column(default="")  # matched rule name, or AI's explanation

    action: Mapped[str] = mapped_column(default="")  # whitelisted action key, e.g. "restart_container"

    # detected -> authorized -> executed -> succeeded/failed
    # detected -> pending_approval -> approved/rejected -> executed -> succeeded/failed
    status: Mapped[str] = mapped_column(default="detected", index=True)

    outcome_detail: Mapped[str] = mapped_column(default="")


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
