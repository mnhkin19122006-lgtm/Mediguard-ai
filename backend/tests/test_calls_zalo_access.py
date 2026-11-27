import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from main import app
from app.api import calls
from app.core.security import create_access_token
from app.core.zalo_service import zalo_service
from app.database import SessionLocal
from app.models.user import User, Role
from app.models.schedule import Schedule
from app.models.call_report import AICallReport
from app.models.interaction_log import InteractionLog

client = TestClient(app)


@pytest.fixture
def family(monkeypatch):
    events = []
    monkeypatch.setattr(calls, 'broadcast_sync', lambda name, payload: events.append((name, payload)))
    monkeypatch.setattr(calls, 'send_telegram_alert', AsyncMock())
    monkeypatch.setattr(zalo_service, '_save_messages', lambda: None)
    monkeypatch.setattr(zalo_service, '_call_zalo_openapi', AsyncMock())
    with SessionLocal() as db:
        users = [User(username=uuid.uuid4().hex, full_name=f'Test {i}',
                      hashed_password='unused', role=role)
                 for i, role in enumerate([Role.ELDER, Role.ELDER, Role.CAREGIVER, Role.ADMIN])]
        users[2].assigned_elders.append(users[0])
        db.add_all(users)
        db.flush()
        data = {}
        for name, user in zip(['elder', 'other', 'caregiver', 'admin'], users):
            data[name] = {'id': user.id, 'name': user.full_name,
                          'headers': {'Authorization': 'Bearer ' + create_access_token({'user_id': user.id})}}
        for name in ['elder', 'other']:
            schedule = Schedule(elder_id=data[name]['id'], time_period='Sáng', target_time='08:00', verified_by=users[2].id)
            db.add(schedule)
            db.flush()
            report = AICallReport(elder_id=data[name]['id'], schedule_id=schedule.id,
                                  summary_report='Test report', requires_followup=True)
            db.add(report)
            db.flush()
            data[name].update(schedule=schedule.id, report=report.id)
        db.commit()
    monkeypatch.setattr(zalo_service, '_messages', [
        {'id': name, 'elder_id': data[name]['id'], 'timestamp': '2026-10-28', 'notes': ''}
        for name in ['other', 'elder']
    ])
    data['events'] = events
    return data


@pytest.mark.parametrize('method,path,payload', [
    ('GET', '/api/calls/reports', None),
    ('GET', '/api/calls/callbacks', None),
    ('GET', '/api/calls/stats', None),
    ('GET', '/api/calls/questions', None),
    ('POST', '/api/calls/questions', {'questions': []}),
    ('POST', '/api/calls/trigger', {'elder_id': 1}),
    ('POST', '/api/calls/submit-result', {'elder_id': 1}),
    ('POST', '/api/calls/resolve-callback/1', {'staff_notes': 'test'}),
    ('GET', '/api/zalo/messages', None),
    ('POST', '/api/zalo/send-report', {'elder_id': 1}),
    ('POST', '/api/zalo/confirm-message/test', {'caregiver_name': 'fake'}),
])
def test_anonymous_requests_rejected(method, path, payload):
    assert client.request(method, path, json=payload).status_code == 401


def test_lists_and_stats_are_scoped_to_family(family):
    for role in ['elder', 'caregiver']:
        headers = family[role]['headers']
        for path in ['/api/calls/reports', '/api/calls/callbacks', '/api/zalo/messages']:
            response = client.get(path, headers=headers)
            assert response.status_code == 200
            assert {item['elder_id'] for item in response.json()} == {family['elder']['id']}
            assert client.get(path, params={'elder_id': family['other']['id']}, headers=headers).status_code == 403
        stats = client.get('/api/calls/stats', headers=headers).json()
        assert stats['total_calls'] == 1
        assert client.get('/api/calls/stats', params={'elder_id': family['other']['id']}, headers=headers).status_code == 403
    # Filtering must happen before applying the limit, even if another family's message is first.
    result = client.get('/api/zalo/messages?limit=1', headers=family['caregiver']['headers']).json()
    assert [m['id'] for m in result] == ['elder']
    assert client.get('/api/calls/reports?limit=-1', headers=family['elder']['headers']).status_code == 422


def test_cross_family_writes_and_mismatched_schedules_rejected(family, monkeypatch):
    analysis = AsyncMock()
    monkeypatch.setattr(calls, 'analyze_transcript_and_generate_report', analysis)
    for endpoint in ['/api/calls/trigger', '/api/calls/submit-result', '/api/zalo/send-report']:
        headers = family['caregiver']['headers']
        assert client.post(endpoint, headers=headers, json={'elder_id': family['other']['id']}).status_code == 403
        payload = {'elder_id': family['elder']['id'], 'schedule_id': family['other']['schedule']}
        assert client.post(endpoint, headers=headers, json=payload).status_code == 403
        payload['schedule_id'] = 99999999
        assert client.post(endpoint, headers=headers, json=payload).status_code == 404
    analysis.assert_not_called()
    assert family['events'] == []


def test_callback_uses_authenticated_identity(family):
    path = f"/api/calls/resolve-callback/{family['elder']['report']}"
    payload = {'staff_notes': 'Checked', 'handled_by_name': 'Impostor', 'handled_by_user_id': family['admin']['id']}
    assert client.post(path, headers=family['elder']['headers'], json=payload).status_code == 403
    other_path = f"/api/calls/resolve-callback/{family['other']['report']}"
    assert client.post(other_path, headers=family['caregiver']['headers'], json=payload).status_code == 403
    assert client.post(path, headers=family['caregiver']['headers'], json=payload).status_code == 200
    with SessionLocal() as db:
        report = db.get(AICallReport, family['elder']['report'])
        assert report.handled_by_user_id == family['caregiver']['id']
        assert report.handled_by_name == family['caregiver']['name']
        log = db.query(InteractionLog).filter_by(elder_id=family['elder']['id'], event_type='caregiver_confirmed').one()
        assert log.confirmed_by == family['caregiver']['id']
        assert not db.get(AICallReport, family['other']['report']).handled_by_staff
    assert family['events'][-1][1]['elder_id'] == family['elder']['id']


def test_zalo_confirmation_uses_authenticated_caregiver(family):
    payload = {'caregiver_name': 'Impostor'}
    assert client.post('/api/zalo/confirm-message/elder', headers=family['elder']['headers'], json=payload).status_code == 403
    assert client.post('/api/zalo/confirm-message/other', headers=family['caregiver']['headers'], json=payload).status_code == 403
    assert client.post('/api/zalo/confirm-message/elder', headers=family['caregiver']['headers'], json=payload).status_code == 200
    assert family['caregiver']['name'] in zalo_service.get_message('elder')['notes']
    assert 'Impostor' not in zalo_service.get_message('elder')['notes']
    assert not zalo_service.get_message('other').get('caregiver_confirmed')


def test_question_updates_require_admin(family, monkeypatch):
    monkeypatch.setattr(calls, '_RUNTIME_APPROVED_QUESTIONS', [])
    for role in ['elder', 'caregiver']:
        assert client.post('/api/calls/questions', headers=family[role]['headers'], json={'questions': []}).status_code == 403
    assert client.post('/api/calls/questions', headers=family['admin']['headers'], json={'questions': []}).status_code == 200


def test_authorized_call_trigger(family):
    response = client.post('/api/calls/trigger', headers=family['caregiver']['headers'],
                           json={'elder_id': family['elder']['id'], 'schedule_id': family['elder']['schedule']})
    assert response.status_code == 200
    assert response.json()['call_payload']['elder_id'] == family['elder']['id']
    assert family['events'][-1][0] == 'incoming_call'


def test_authorized_call_result_is_saved_and_routes_alert_to_elder(family, monkeypatch):
    monkeypatch.setattr(calls, 'analyze_transcript_and_generate_report', lambda **kwargs: {
        'medication_adherence': 'UNCONFIRMED', 'adherence_notes': '',
        'reported_symptoms': [], 'patient_mood': '', 'summary_report': 'Test follow-up',
        'requires_followup': True, 'followup_reason': 'Test reason', 'followup_priority': 'HIGH',
    })
    response = client.post('/api/calls/submit-result', headers=family['elder']['headers'], json={
        'elder_id': family['elder']['id'], 'schedule_id': family['elder']['schedule'],
        'transcript': [{'speaker': 'PATIENT', 'text': 'Test response'}],
    })
    assert response.status_code == 200
    with SessionLocal() as db:
        report = db.get(AICallReport, response.json()['report_id'])
        assert report.elder_id == family['elder']['id']
        assert report.schedule_id == family['elder']['schedule']
    alert = next(payload for name, payload in family['events'] if name == 'urgent_callback_alert')
    assert alert['elder_id'] == family['elder']['id']
    calls.send_telegram_alert.assert_awaited_once()


def test_authorized_zalo_report_uses_actual_elder_name(family, monkeypatch):
    send = AsyncMock(return_value={'id': 'mock-message', 'status': 'SENT'})
    monkeypatch.setattr(zalo_service, 'send_pill_report', send)
    response = client.post('/api/zalo/send-report', headers=family['elder']['headers'], json={
        'elder_id': family['elder']['id'], 'schedule_id': family['elder']['schedule'],
        'elder_name': 'Impostor',
    })
    assert response.status_code == 200
    assert send.await_args.kwargs['elder_name'] == family['elder']['name']
    assert send.await_args.kwargs['elder_id'] == family['elder']['id']
