from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import DATABASE_URL
import logging

logger = logging.getLogger(__name__)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def check_database_health(bind_engine=None) -> bool:
    """
    Kiểm tra cơ sở dữ liệu có khả năng truy vấn hay không.
    Trả về True nếu kết nối và truy vấn đơn giản thành công, False nếu CSDL hỏng,
    thiếu quyền ghi/đọc hoặc không thể truy cập.
    Không in token hay dữ liệu nhạy cảm ra log.
    """
    engine_to_use = bind_engine or engine
    db = SessionLocal(bind=engine_to_use)
    try:
        # Truy vấn sqlite_master bắt buộc SQLite đọc header tệp CSDL;
        # nếu tệp bị hỏng sẽ ném DatabaseError ngay tại đây.
        db.execute(text("SELECT 1 FROM sqlite_master LIMIT 1") if engine_to_use.dialect.name == "sqlite"
                   else text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("CSDL không khỏe: %s", type(exc).__name__)
        return False
    finally:
        db.close()


def schema_readiness(bind_engine=None):
    """Read-only check of migration revision and columns used at startup."""
    target = bind_engine or engine
    missing = []
    current = None
    try:
        from alembic.script import ScriptDirectory

        heads = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "alembic")).get_heads()
        expected = heads[0] if len(heads) == 1 else None
        with target.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            required = {
                "users": {"id", "username", "hashed_password", "timezone"},
                "schedules": {"id", "elder_id", "target_time", "reference_image", "compartment_number"},
                "medication_occurrences": {"id", "schedule_id", "timezone_verified", "status"},
                "interaction_logs": {"id", "elder_id", "event_type"},
                "missed_dose_deliveries": {"id", "occurrence_id", "patient_id", "alert_id", "channel", "status", "next_attempt_at", "lease_until", "claim_token", "updated_at"},
                "missed_dose_delivery_attempts": {"id", "delivery_id", "outcome"},
                "emergency_deliveries": {"id", "symptom_id", "status"},
            }
            for table, columns in required.items():
                if table not in tables:
                    missing.append(table)
                else:
                    found = {column["name"] for column in inspector.get_columns(table)}
                    missing.extend(f"{table}.{column}" for column in sorted(columns - found))
            if "alembic_version" in tables:
                revisions = [row[0] for row in connection.execute(text("SELECT version_num FROM alembic_version"))]
                current = revisions[0] if len(revisions) == 1 else None
            if current != expected:
                missing.append("alembic_revision")
        return {"ready": not missing, "missing": missing,
                "current_revision": current, "expected_revision": expected}
    except Exception as exc:
        logger.error("Database schema readiness failed: %s", type(exc).__name__)
        return {"ready": False, "missing": ["schema_inspection_failed"],
                "current_revision": current, "expected_revision": None}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
