"""Versioned schema migrations.

The initial revision creates the full schema from SQLAlchemy metadata. Later
revisions append functions to MIGRATIONS; applied versions are recorded in
`schema_migrations` so `python -m app.migrate` is safe to run repeatedly.

For PostgreSQL deployments Alembic can be layered on top; this runner keeps the
zero-dependency local experience intact and is the documented procedure.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text

from .database import Base, engine


def _initial(conn) -> None:
    from . import models  # noqa: F401  (register mappers)

    Base.metadata.create_all(bind=conn)


MIGRATIONS: list[tuple[str, object]] = [
    ("0001_initial", _initial),
]


def run_migrations() -> list[str]:
    applied_now: list[str] = []
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(64) PRIMARY KEY, applied_at TIMESTAMP NOT NULL)"
            )
        )
        applied = {row[0] for row in conn.execute(text("SELECT version FROM schema_migrations"))}
        for version, migration in MIGRATIONS:
            if version in applied:
                continue
            migration(conn)  # type: ignore[operator]
            conn.execute(
                text("INSERT INTO schema_migrations (version, applied_at) VALUES (:v, :t)"),
                {"v": version, "t": datetime.now(timezone.utc)},
            )
            applied_now.append(version)
    return applied_now


if __name__ == "__main__":
    applied = run_migrations()
    print(f"Applied migrations: {', '.join(applied) if applied else 'none (already up to date)'}")
