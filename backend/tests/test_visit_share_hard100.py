"""100 adversarial cases for patient-authorized visit QR summaries.

Each parametrized row is a separate pytest case with a stable H001-H100 ID.
The cases use the isolated database configured in tests/conftest.py.
"""

from datetime import timedelta
import hashlib
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api import visit_shares
from app.database import SessionLocal
from app.models.medication import Medication
from app.models.symptom_log import SymptomLog
from app.models.user import Role, User
from app.models.visit_share import VisitShare
from main import app
from tests.auth_helpers import ELDER_HEADERS, UNLINKED_CAREGIVER_HEADERS


BASE = "/api/visit-shares"
PAYLOAD = {"elder_id": 1, "reason": "Khám lại triệu chứng"}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def share(client):
    response = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


# H001-H015: token parsing must never fall through to another patient's record.
BAD_TOKENS = [
    "a", "a" * 42, "a" * 44, "a" * 100,
    "!" * 43, "$" * 43, "." * 43, "=" * 43,
    "+" * 43, " " * 43, "é" * 43, "中" * 43,
    "a" * 42 + "!", "a" * 42 + "=", "a" * 42 + ".",
]


@pytest.mark.parametrize("token", BAD_TOKENS, ids=[f"H{i:03d}" for i in range(1, 16)])
def test_malformed_public_token_is_inaccessible(client, token):
    created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
    with SessionLocal() as db:
        row = db.query(VisitShare).filter_by(id=created["id"]).one()
        original_hash = row.token_hash
        row.token_hash = hashlib.sha256(token.encode()).hexdigest()
        db.commit()
        try:
            response = client.get(f"{BASE}/public/{token}")
            assert response.status_code == 404
        finally:
            row.token_hash = original_hash
            db.commit()


# H016-H020: snapshots must remain truthful and isolated as source records change.
def test_H016_snapshot_name_is_immutable(client):
    created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
    db = SessionLocal()
    elder = db.query(User).filter_by(id=1).one()
    original = elder.full_name
    try:
        elder.full_name = "Tên đã thay đổi sau khi tạo mã"
        db.commit()
        response = client.get(f"{BASE}/public/{created['token']}")
        assert response.status_code == 200
        assert response.json()["patient_name"] == original
    finally:
        elder.full_name = original
        db.commit()
        db.close()


def test_H017_snapshot_keeps_medication_after_deactivation(client):
    db = SessionLocal()
    med = Medication(elder_id=1, name="H017-" + uuid4().hex, dosage="5 mg", instruction="Theo toa", time_period="Sáng")
    try:
        db.add(med)
        db.commit()
        created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
        med.is_active = False
        db.commit()
        response = client.get(f"{BASE}/public/{created['token']}")
        assert med.name in [item["name"] for item in response.json()["medications"]]
    finally:
        db.delete(med)
        db.commit()
        db.close()


def test_H018_inactive_medication_is_excluded(client):
    db = SessionLocal()
    med = Medication(elder_id=1, name="H018-" + uuid4().hex, dosage="5 mg", instruction="Theo toa",
                     time_period="Sáng", is_active=False)
    try:
        db.add(med)
        db.commit()
        created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
        response = client.get(f"{BASE}/public/{created['token']}")
        assert med.name not in [item["name"] for item in response.json()["medications"]]
    finally:
        db.delete(med)
        db.commit()
        db.close()


def test_H019_only_twenty_newest_symptoms_are_shared(client):
    db = SessionLocal()
    marker = uuid4().hex
    symptoms = [SymptomLog(elder_id=1, symptom_name=f"H019-{marker}-{i}", reported_date="2099-01-01",
                           reported_time="12:00", timestamp=visit_shares.utcnow() + timedelta(days=i + 1))
                for i in range(21)]
    try:
        db.add_all(symptoms)
        db.commit()
        created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
        response = client.get(f"{BASE}/public/{created['token']}")
        names = [item["name"] for item in response.json()["symptoms"]]
        assert len(names) == 20
        assert symptoms[0].symptom_name not in names
        assert symptoms[-1].symptom_name in names
    finally:
        for symptom in symptoms:
            db.delete(symptom)
        db.commit()
        db.close()


def test_H020_other_patient_symptoms_never_leak(client):
    db = SessionLocal()
    foreign = User(username="h020_" + uuid4().hex, full_name="Other patient", hashed_password="unused", role=Role.ELDER)
    db.add(foreign)
    db.flush()
    symptom = SymptomLog(elder_id=foreign.id, symptom_name="OTHER-PATIENT-SECRET-" + uuid4().hex,
                         reported_date="2099-01-01", timestamp=visit_shares.utcnow() + timedelta(days=100))
    try:
        db.add(symptom)
        db.commit()
        created = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
        response = client.get(f"{BASE}/public/{created['token']}")
        assert symptom.symptom_name not in [item["name"] for item in response.json()["symptoms"]]
    finally:
        db.delete(symptom)
        db.delete(foreign)
        db.commit()
        db.close()


# H021-H045: a valid share must not be encoded in a malformed or misleading QR URL.
def bad_qr_urls(token):
    return [
        f"http://example.com/?visit={token}",
        f"http://127.0.0.2/?visit={token}",
        f"http://localhost.evil.test/?visit={token}",
        f"javascript:alert(1)?visit={token}",
        f"data:text/html,hi?visit={token}",
        f"file:///tmp/?visit={token}",
        f"//example.com/?visit={token}",
        f"https:///?visit={token}",
        f"https://example.com:bad/?visit={token}",
        f"https://example.com/other?visit={token}",
        f"https://example.com/../?visit={token}",
        f"https://example.com/?visit={token}#fragment",
        f"https://user@example.com/?visit={token}",
        f"https://user:pass@example.com/?visit={token}",
        f"https://example.com/?visit=wrong",
        f"https://exa mple.com/?visit={token}",
        f"https://[::1]:/?visit={token}",
        f"https://example.com/?visit={token}&admin=1",
        f"https://example.com/?admin=1&visit={token}",
        f"https://example.com/?visit={token}&visit={token}",
        f"https://example.com/?VISIT={token}",
        f"https://example.com/?visit=",
        "https://example.com/",
        f"https://example.com/?visit%3D{token}",
        f"https://example.com/?visit={token}%00",
    ]


@pytest.mark.parametrize("index", range(25), ids=[f"H{i:03d}" for i in range(21, 46)])
def test_qr_url_attack_is_rejected(client, share, index):
    url = bad_qr_urls(share["token"])[index]
    response = client.post(f"{BASE}/{share['token']}/qr", json={"url": url}, headers=ELDER_HEADERS)
    assert response.status_code == 400, (url, response.status_code)


# H046-H065: schema boundaries must reject data before it becomes a clinical snapshot.
BAD_PAYLOADS = [
    {"reason": ""}, {"reason": " "}, {"reason": "\t\n"},
    {"reason": "x" * 501}, {"reason": None}, {"reason": 12},
    {"reason": []}, {"reason": {}},
    {"symptom_details": "x" * 3001}, {"medical_history": "x" * 3001},
    {"allergies": "x" * 1001}, {"notes": "x" * 3001},
    {"symptom_details": None}, {"medical_history": None},
    {"allergies": None}, {"notes": None},
    {"elder_id": "not-an-id"}, {"elder_id": []},
    {"elder_id": {}}, {"elder_id": None},
]


@pytest.mark.parametrize("change", BAD_PAYLOADS, ids=[f"H{i:03d}" for i in range(46, 66)])
def test_invalid_clinical_payload_is_rejected(client, change):
    with SessionLocal() as db:
        before = db.query(VisitShare).filter_by(elder_id=1).count()
    response = client.post(f"{BASE}/", json={**PAYLOAD, **change}, headers=ELDER_HEADERS)
    assert response.status_code == 422, (change, response.status_code)
    with SessionLocal() as db:
        assert db.query(VisitShare).filter_by(elder_id=1).count() == before


# H066-H080: authorization matrix for all mutating and private operations.
AUTH_CASES = [
    (operation, actor)
    for operation in ("create", "list", "qr", "revoke")
    for actor in ("anonymous", "unlinked", "invalid_jwt")
] + [("public", "anonymous"), ("list", "owner"), ("revoke", "owner")]


@pytest.mark.parametrize("operation,actor", AUTH_CASES, ids=[f"H{i:03d}" for i in range(66, 81)])
def test_access_matrix(client, share, operation, actor):
    headers = {
        "anonymous": {},
        "unlinked": UNLINKED_CAREGIVER_HEADERS,
        "invalid_jwt": {"Authorization": "Bearer malformed.jwt.token"},
        "owner": ELDER_HEADERS,
    }[actor]
    if operation == "create":
        response = client.post(f"{BASE}/", json=PAYLOAD, headers=headers)
    elif operation == "list":
        response = client.get(f"{BASE}/?elder_id=1", headers=headers)
    elif operation == "qr":
        response = client.post(
            f"{BASE}/{share['token']}/qr",
            json={"url": f"https://example.com/?visit={share['token']}"}, headers=headers,
        )
    elif operation == "revoke":
        response = client.delete(f"{BASE}/{share['id']}", headers=headers)
    else:
        response = client.get(f"{BASE}/public/{share['token']}", headers=headers)
    expected = 401 if actor in ("anonymous", "invalid_jwt") and operation != "public" else (
        403 if actor == "unlinked" else 204 if operation == "revoke" else 200
    )
    assert response.status_code == expected, (operation, actor, response.text)


# H081-H085: all manually supplied clinical fields are included verbatim after trimming.
@pytest.mark.parametrize("field", ("reason", "symptom_details", "medical_history", "allergies", "notes"),
                         ids=[f"H{i:03d}" for i in range(81, 86)])
def test_snapshot_preserves_clinical_field(client, field):
    payload = {**PAYLOAD, field: "  marker-value  "}
    created = client.post(f"{BASE}/", json=payload, headers=ELDER_HEADERS).json()
    response = client.get(f"{BASE}/public/{created['token']}")
    assert response.status_code == 200
    assert response.json()[field] == "marker-value"


# H086-H091: expiry is strict at the exact boundary and independent of list state.
@pytest.mark.parametrize("offset_seconds,active", [(-1, False), (0, False), (1, True),
                                                   (60, True), (3600, True), (86400, True)],
                         ids=[f"H{i:03d}" for i in range(86, 92)])
def test_exact_expiry_boundary(client, share, monkeypatch, offset_seconds, active):
    fixed = visit_shares.utcnow()
    db = SessionLocal()
    try:
        row = db.query(VisitShare).filter_by(id=share["id"]).one()
        row.expires_at = fixed + timedelta(seconds=offset_seconds)
        db.commit()
    finally:
        db.close()
    monkeypatch.setattr(visit_shares, "utcnow", lambda: fixed)
    response = client.get(f"{BASE}/public/{share['token']}")
    assert response.status_code == (200 if active else 404)
    listed = client.get(f"{BASE}/?elder_id=1", headers=ELDER_HEADERS).json()
    assert next(item for item in listed if item["id"] == share["id"])["active"] is active


# H092-H094: revocation must take effect across every read surface.
@pytest.mark.parametrize("surface", ("public", "qr", "list"), ids=["H092", "H093", "H094"])
def test_revocation_propagates(client, share, surface):
    assert client.delete(f"{BASE}/{share['id']}", headers=ELDER_HEADERS).status_code == 204
    if surface == "public":
        assert client.get(f"{BASE}/public/{share['token']}").status_code == 404
    elif surface == "qr":
        response = client.post(f"{BASE}/{share['token']}/qr", json={
            "url": f"https://example.com/?visit={share['token']}"
        }, headers=ELDER_HEADERS)
        assert response.status_code == 404
    else:
        listed = client.get(f"{BASE}/?elder_id=1", headers=ELDER_HEADERS).json()
        assert next(item for item in listed if item["id"] == share["id"])["active"] is False


# H095-H097: bearer tokens must be random, stored hashed, and tamper resistant.
@pytest.mark.parametrize("property_name", ("stored_hash", "uniqueness", "tamper"),
                         ids=["H095", "H096", "H097"])
def test_token_security(client, share, property_name):
    if property_name == "stored_hash":
        db = SessionLocal()
        try:
            row = db.query(VisitShare).filter_by(id=share["id"]).one()
            assert row.token_hash == hashlib.sha256(share["token"].encode()).hexdigest()
            assert share["token"] not in str(row.snapshot)
            assert share["token"] != row.token_hash
        finally:
            db.close()
    elif property_name == "uniqueness":
        second = client.post(f"{BASE}/", json=PAYLOAD, headers=ELDER_HEADERS).json()
        assert second["token"] != share["token"]
        assert second["id"] != share["id"]
    else:
        token = share["token"]
        altered = token[:-1] + ("A" if token[-1] != "A" else "B")
        assert client.get(f"{BASE}/public/{altered}").status_code == 404


# H098-H100: public clinical data cannot be cached, indexed, or leaked as a referrer.
@pytest.mark.parametrize("header,value", (("cache-control", "no-store"),
                                         ("x-robots-tag", "noindex"),
                                         ("referrer-policy", "no-referrer")),
                         ids=["H098", "H099", "H100"])
def test_public_response_privacy_headers(client, share, header, value):
    response = client.get(f"{BASE}/public/{share['token']}")
    assert response.status_code == 200
    assert value in response.headers[header]
