"""Short write transaction for medication occurrence decisions."""

from sqlalchemy.orm import Session


def begin_occurrence_write(db: Session) -> None:
    """Serialize SQLite writers before reading ACK/alert state.

    Call only after any earlier read transaction has been ended. SQLite has no
    row locks; BEGIN IMMEDIATE reserves its single writer without waiting for
    a later INSERT to discover a stale snapshot.
    """
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    # Other databases acquire row locks in the caller's SELECT FOR UPDATE.
