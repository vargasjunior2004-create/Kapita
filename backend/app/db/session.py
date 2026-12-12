"""Database engine and session factory."""

from collections.abc import Generator
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url,
    echo=settings.database_echo,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


RLS_INFO_KEY = "rls_context"

_SET_CONTEXT = text(
    "SELECT set_config('app.mode', :mode, true), set_config('app.user_id', :user_id, true), "
    "set_config('app.lender_id', :lender_id, true), set_config('app.role', :role, true), "
    "set_config('app.read_only', :read_only, true)"
)


@dataclass(frozen=True, slots=True)
class RlsContext:
    """Identity facts that PostgreSQL row level security policies rely on."""

    mode: str = "auth"
    user_id: UUID | None = None
    lender_id: UUID | None = None
    role: str | None = None
    read_only: bool = False


def _apply_context(connection: Connection, context: RlsContext) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(
        _SET_CONTEXT,
        {
            "mode": context.mode,
            "user_id": str(context.user_id) if context.user_id else "",
            "lender_id": str(context.lender_id) if context.lender_id else "",
            "role": context.role or "",
            "read_only": "true" if context.read_only else "false",
        },
    )


@event.listens_for(Session, "after_begin")
def _apply_context_on_begin(session: Session, transaction: object, connection: Connection) -> None:
    """Re-apply the verified context at the start of every transaction."""
    _apply_context(connection, session.info.get(RLS_INFO_KEY) or RlsContext())


def set_rls_context(db: Session, context: RlsContext) -> None:
    """Switch the session context for the current and following transactions."""
    db.info[RLS_INFO_KEY] = context
    _apply_context(db.connection(), context)


def derived_session(db: Session) -> Session:
    """Open an independent session on the same engine that keeps the verified context."""
    session = Session(bind=db.get_bind())
    context = db.info.get(RLS_INFO_KEY)
    if context is not None:
        session.info[RLS_INFO_KEY] = context
    return session


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
