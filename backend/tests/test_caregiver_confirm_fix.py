import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db
from app.models.user import User, Role, caregiver_elder_link
from app.core.security import create_access_token, SECRET_KEY, ALGORITHM
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base

# Sử dụng SQLite in-memory cho test
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    def test_db():
        with TestingSessionLocal() as db:
            yield db
    app.dependency_overrides[get_db] = test_db
    yield
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine)

def get_token(user_id, role):
    return create_access_token({"sub": f"user_{user_id}", "user_id": user_id})

def test_caregiver_confirm_success():
    db = TestingSessionLocal()
    # 1. Tạo Elder và Caregiver
    elder = User(username="elder1", full_name="Elder 1", hashed_password="...", role=Role.ELDER)
    caregiver = User(username="cg1", full_name="CG 1", hashed_password="...", role=Role.CAREGIVER)
    db.add_all([elder, caregiver])
    db.commit()
    
    # 2. Liên kết
    db.execute(caregiver_elder_link.insert().values(caregiver_id=caregiver.id, elder_id=elder.id))
    db.commit()
    
    # 3. Tạo Schedule
    from app.models.schedule import Schedule
    sch = Schedule(elder_id=elder.id, time_period="Sáng", target_time="08:00", verified_by=caregiver.id)
    db.add(sch)
    db.commit()
    
    token = get_token(caregiver.id, Role.CAREGIVER)
    headers = {"Authorization": f"Bearer {token}"}
    
    # Case: Xác nhận thành công
    res = client.post(f"/api/logs/{sch.id}/caregiver-confirm", 
                      json={"notes": "OK", "caregiver_id": caregiver.id}, 
                      headers=headers)
    assert res.status_code == 200
    db.close()

def test_caregiver_confirm_forbidden_wrong_elder():
    db = TestingSessionLocal()
    elder1 = User(username="elder1", full_name="Elder 1", hashed_password="...", role=Role.ELDER)
    elder2 = User(username="elder2", full_name="Elder 2", hashed_password="...", role=Role.ELDER)
    caregiver = User(username="cg1", full_name="CG 1", hashed_password="...", role=Role.CAREGIVER)
    db.add_all([elder1, elder2, caregiver])
    db.commit()
    
    # CG1 chỉ quản lý Elder 1
    db.execute(caregiver_elder_link.insert().values(caregiver_id=caregiver.id, elder_id=elder1.id))
    db.commit()
    
    from app.models.schedule import Schedule
    sch2 = Schedule(elder_id=elder2.id, time_period="Sáng", target_time="08:00", verified_by=caregiver.id)
    db.add(sch2)
    db.commit()
    
    token = get_token(caregiver.id, Role.CAREGIVER)
    headers = {"Authorization": f"Bearer {token}"}
    
    # Case: Xác nhận lịch của Elder 2 (không quản lý) -> 403
    res = client.post(f"/api/logs/{sch2.id}/caregiver-confirm", 
                      json={"notes": "Hacker", "caregiver_id": caregiver.id}, 
                      headers=headers)
    assert res.status_code == 403
    db.close()

def test_caregiver_confirm_forbidden_wrong_id():
    db = TestingSessionLocal()
    elder = User(username="elder1", full_name="Elder 1", hashed_password="...", role=Role.ELDER)
    cg1 = User(username="cg1", full_name="CG 1", hashed_password="...", role=Role.CAREGIVER)
    cg2 = User(username="cg2", full_name="CG 2", hashed_password="...", role=Role.CAREGIVER)
    db.add_all([elder, cg1, cg2])
    db.commit()
    
    db.execute(caregiver_elder_link.insert().values(caregiver_id=cg1.id, elder_id=elder.id))
    db.commit()
    
    from app.models.schedule import Schedule
    sch = Schedule(elder_id=elder.id, time_period="Sáng", target_time="08:00", verified_by=cg1.id)
    db.add(sch)
    db.commit()
    
    token = get_token(cg1.id, Role.CAREGIVER)
    headers = {"Authorization": f"Bearer {token}"}
    
    # Case: Gửi caregiver_id của cg2 trong khi token là cg1 -> 403
    res = client.post(f"/api/logs/{sch.id}/caregiver-confirm", 
                      json={"notes": "Fake", "caregiver_id": cg2.id}, 
                      headers=headers)
    assert res.status_code == 403
    db.close()
