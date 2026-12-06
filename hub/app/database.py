from datetime import datetime, timezone

from sqlalchemy import ForeignKey, Index, UniqueConstraint, create_engine, inspect, text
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
    # Raw shell command for a non-whitelisted action. Only set when Tier 2 couldn't
    # match a whitelisted action; only ever run after a human approves it explicitly.
    command: Mapped[str] = mapped_column(default="")
    # Tier 2's plain-language summary of the fix. Informational only: never executed.
    fix_description: Mapped[str] = mapped_column(default="")

    # detected -> authorized -> executed -> succeeded/failed
    # detected -> pending_approval -> approved/rejected -> executed -> succeeded/failed
    status: Mapped[str] = mapped_column(default="detected", index=True)

    outcome_detail: Mapped[str] = mapped_column(default="")


# ---------- Users, organisations and container grouping ----------
#
# Organisation -> App -> containers, all grouped by hand by a super user.
# A container is identified by (agent_id, container_name), the same key the
# live inventory uses, and belongs to at most one app.
# Foreign keys aren't enforced by SQLite by default, so the API deletes
# children explicitly instead of relying on ON DELETE CASCADE.


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True, index=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(default="user")  # "super" | "user"
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True, index=True)  # sha256 of the bearer token
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class App(Base):
    __tablename__ = "apps"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AppContainer(Base):
    __tablename__ = "app_containers"
    __table_args__ = (UniqueConstraint("agent_id", "container_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id"), index=True)
    agent_id: Mapped[str]
    container_name: Mapped[str]


class UserOrg(Base):
    """Which organisations a regular user can see. Super users see everything."""

    __tablename__ = "user_orgs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)


# ---------- Container resource history (for the charts) ----------


class ContainerStat(Base):
    """One resource reading for one running container, written each time the
    agent reports (every few seconds). Network/disk are stored as per-second
    rates since the previous reading, so averaging over a time bucket is a plain
    AVG(). Rows older than STATS_RETENTION_DAYS are deleted by the hub."""

    __tablename__ = "container_stats"
    __table_args__ = (Index("ix_container_stats_lookup", "agent_id", "container_name", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[str]
    container_name: Mapped[str]
    ts: Mapped[int] = mapped_column(index=True)  # unix seconds (UTC); an int so time bucketing is integer division
    cpu_percent: Mapped[float | None] = mapped_column(default=None)
    memory_usage_mb: Mapped[float | None] = mapped_column(default=None)
    memory_percent: Mapped[float | None] = mapped_column(default=None)
    net_rx_bps: Mapped[float | None] = mapped_column(default=None)
    net_tx_bps: Mapped[float | None] = mapped_column(default=None)
    block_read_bps: Mapped[float | None] = mapped_column(default=None)
    block_write_bps: Mapped[float | None] = mapped_column(default=None)


# Columns added after their table first shipped. create_all() only creates
# missing tables, never missing columns, so add these by hand on startup.
_ADDED_COLUMNS = [
    ("organizations", "description", "VARCHAR NOT NULL DEFAULT ''"),
    ("apps", "description", "VARCHAR NOT NULL DEFAULT ''"),
    ("incidents", "fix_description", "VARCHAR NOT NULL DEFAULT ''"),
]


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            if column not in {c["name"] for c in inspector.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
