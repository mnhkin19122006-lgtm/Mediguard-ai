import os
import shutil
import tempfile
from pathlib import Path

import pytest


# Keep test database and uploaded/session files away from a developer's real data.
TEST_ROOT = Path(tempfile.mkdtemp(prefix="mediguard-pytest-")).resolve()
TEST_STORAGE = TEST_ROOT / "storage"
os.environ["MEDIGUARD_STORAGE_DIR"] = str(TEST_STORAGE)
os.environ["SECRET_KEY"] = "mediguard-test-key-unique-to-isolated-pytest-only"
os.environ["ENV"] = "dev"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["MEDIGUARD_DEFAULT_TIMEZONE"] = "UTC"
for _key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "ZALO_ACCESS_TOKEN", "ZALO_OA_ACCESS_TOKEN"):
    os.environ[_key] = ""

test_database_url = os.getenv("MEDIGUARD_TEST_DATABASE_URL")
if test_database_url:
    os.environ["DATABASE_URL"] = test_database_url
else:
    test_database_path = TEST_ROOT / "mediguard.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{test_database_path.as_posix()}"

from app.core.security import get_password_hash  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import *  # noqa: F403,E402
from app.models.user import Role, User  # noqa: E402
from main import seed_sample_data  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def initialize_test_environment():
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    seed_sample_data()

    db = SessionLocal()
    try:
        # Several legacy behavior tests use caregiver ID 7; seed it as an
        # unlinked account so authorization tests remain deterministic.
        if db.query(User).filter(User.id == 7).first() is None:
            db.add(User(
                id=7,
                username="test_caregiver_7",
                full_name="Hà Yến Nhi",
                hashed_password=get_password_hash("test-password"),
                role=Role.CAREGIVER,
            ))
            db.commit()
    finally:
        db.close()

    yield

    engine.dispose()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if (
        TEST_ROOT.parent == temp_root
        and TEST_ROOT.name.startswith("mediguard-pytest-")
    ):
        shutil.rmtree(TEST_ROOT, ignore_errors=True)
