from uuid import uuid4

from fastapi.testclient import TestClient

from main import app
from tests.auth_helpers import CAREGIVER_HEADERS, ELDER_HEADERS


def test_caregiver_creates_linked_elder_with_chosen_password():
    client = TestClient(app)
    username = "elder_" + uuid4().hex[:12]
    payload = {
        "username": username,
        "password": "unique-pass-2026",
        "full_name": "Người thân thử nghiệm",
    }
    assert client.post("/api/auth/elders", json=payload).status_code == 401
    assert client.post("/api/auth/elders", json=payload, headers=ELDER_HEADERS).status_code == 403
    assert client.post("/api/auth/elders", json={**payload, "password": "123456"}, headers=CAREGIVER_HEADERS).status_code == 422

    created = client.post("/api/auth/elders", json=payload, headers=CAREGIVER_HEADERS)
    assert created.status_code == 201
    elder_id = created.json()["id"]
    assert created.json()["role"] == "ELDER"
    assert any(item["id"] == elder_id for item in client.get("/api/auth/elders", headers=CAREGIVER_HEADERS).json())
    assert client.get(f"/api/schedules/?elder_id={elder_id}", headers=CAREGIVER_HEADERS).status_code == 200
    assert client.get(f"/api/schedules/?elder_id={elder_id}", headers=ELDER_HEADERS).status_code == 403
    assert client.post("/api/auth/login", json={"username": username, "password": payload["password"]}).status_code == 200


def test_caregiver_invites_colleague_only_to_accessible_elder():
    client = TestClient(app)
    username = "caregiver_" + uuid4().hex[:12]
    payload = {
        "elder_id": 1,
        "username": username,
        "password": "another-safe-password",
        "full_name": "Người đồng chăm sóc",
    }
    assert client.post("/api/auth/caregivers", json=payload, headers=ELDER_HEADERS).status_code == 403
    assert client.post("/api/auth/caregivers", json={**payload, "elder_id": 999999}, headers=CAREGIVER_HEADERS).status_code == 403
    created = client.post("/api/auth/caregivers", json=payload, headers=CAREGIVER_HEADERS)
    assert created.status_code == 201
    caregiver_id = created.json()["id"]
    listed = client.get("/api/auth/elders/1/caregivers", headers=CAREGIVER_HEADERS)
    assert listed.status_code == 200
    assert any(item["id"] == caregiver_id for item in listed.json())
    assert client.get("/api/auth/elders/999999/caregivers", headers=CAREGIVER_HEADERS).status_code == 403
    login = client.post("/api/auth/login", json={"username": username, "password": payload["password"]})
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert client.get("/api/schedules/?elder_id=1", headers=headers).status_code == 200


def test_profile_update_persists_and_rejects_blank_name():
    client = TestClient(app)
    username = "profile_" + uuid4().hex[:12]
    registered = client.post("/api/auth/register", json={
        "username": username, "password": "profile-pass-2026",
        "full_name": "Tên ban đầu", "role": "CAREGIVER",
    })
    assert registered.status_code == 200
    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}
    assert client.patch("/api/auth/me", json={"full_name": "   ", "phone_number": "0900000000"}, headers=headers).status_code == 422
    updated = client.patch("/api/auth/me", json={"full_name": "Tên đã sửa", "phone_number": "0900000000"}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Tên đã sửa"
    relogin = client.post("/api/auth/login", json={"username": username, "password": "profile-pass-2026"})
    assert relogin.json()["full_name"] == "Tên đã sửa"
    assert relogin.json()["phone_number"] == "0900000000"
