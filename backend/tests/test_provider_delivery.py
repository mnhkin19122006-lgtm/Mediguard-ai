import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from main import app
from app.core import zalo_service as zalo
from app.services.voice_bot.telephony_client import telephony_client
from app.services.voice_bot.zalo_zns_service import zalo_zns_service
from app.workers.call_scheduler import call_scheduler_worker
from tests.auth_helpers import ELDER_HEADERS


client = TestClient(app)


@pytest.fixture
def outbox(monkeypatch, tmp_path):
    path = tmp_path / 'messages.json'
    events = []
    monkeypatch.setattr(zalo, 'ZALO_MESSAGES_FILE', path)
    monkeypatch.setattr(zalo, 'ZALO_ACCESS_TOKEN', 'synthetic-test-token')
    monkeypatch.setattr(zalo, 'ZALO_OA_ID', 'oa-id-is-not-a-recipient')
    monkeypatch.setenv('ZALO_RECIPIENT_IDS', '{"1":"caregiver-zalo-uid"}')
    monkeypatch.setattr(zalo.zalo_service, '_messages', [])
    monkeypatch.setattr(zalo, 'broadcast_sync', lambda event, message: events.append((event, dict(message))))

    async def no_network(*args, **kwargs):
        raise AssertionError('Tests must not send real requests')

    monkeypatch.setattr(httpx.AsyncHTTPTransport, 'handle_async_request', no_network)
    return path, events


def mock_provider(monkeypatch, handler):
    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(zalo.httpx, 'AsyncClient', lambda **kwargs: real_client(transport=transport, **kwargs))


def send_report():
    return client.post('/api/zalo/send-report', headers=ELDER_HEADERS, json={
        'elder_id': 1, 'time_period': 'Test', 'medications': [], 'notes': 'Synthetic connectivity test',
    })


@pytest.mark.parametrize('token,mapping,code', [
    ('', '{"1":"uid"}', 'NOT_CONFIGURED'),
    ('test', '{}', 'RECIPIENT_NOT_CONFIGURED'),
    ('test', '{"2":"other-family"}', 'RECIPIENT_NOT_CONFIGURED'),
    ('test', 'invalid-json', 'RECIPIENT_NOT_CONFIGURED'),
    ('test', '[]', 'RECIPIENT_NOT_CONFIGURED'),
    ('test', '{"1":123}', 'RECIPIENT_NOT_CONFIGURED'),
])
def test_missing_configuration_never_reports_sent(outbox, monkeypatch, token, mapping, code):
    monkeypatch.setattr(zalo, 'ZALO_ACCESS_TOKEN', token)
    monkeypatch.setenv('ZALO_RECIPIENT_IDS', mapping)
    response = send_report()
    assert response.status_code == 503
    assert response.json()['success'] is False
    message = response.json()['message']
    assert message['status'] == 'NOT_SENT' and message['error_code'] == code
    assert json.loads(outbox[0].read_text(encoding='utf-8'))[0]['status'] == 'NOT_SENT'
    assert [event for event, _ in outbox[1]] == ['zalo_message_updated']


@pytest.mark.parametrize('http_status,body,delivery_status,code', [
    (500, {'error': -1}, 'UNKNOWN', 'HTTP_ERROR'),
    (401, {'error': -1}, 'FAILED', 'HTTP_ERROR'),
    (200, {'error': -216, 'message': 'secret-provider-response'}, 'FAILED', 'PROVIDER_REJECTED'),
    (200, {'error': 0, 'data': {}}, 'UNKNOWN', 'INVALID_RESPONSE'),
    (200, {'error': 0, 'data': {'message_id': ''}}, 'UNKNOWN', 'INVALID_RESPONSE'),
    (200, {'error': False, 'data': {'message_id': 'fake'}}, 'UNKNOWN', 'INVALID_RESPONSE'),
    (200, [], 'UNKNOWN', 'INVALID_RESPONSE'),
    (200, 'not-json', 'UNKNOWN', 'INVALID_RESPONSE'),
])
def test_provider_failures_are_persisted_and_returned(outbox, monkeypatch, http_status, body, delivery_status, code):
    mock_provider(monkeypatch, lambda request: httpx.Response(http_status, text=body)
                  if isinstance(body, str) else httpx.Response(http_status, json=body))
    response = send_report()
    assert response.status_code == 502
    data = response.json()
    assert data['success'] is False
    assert data['message']['status'] == delivery_status
    assert data['message']['error_code'] == code
    assert 'provider_message_id' not in data['message']
    assert 'secret-provider-response' not in response.text
    assert [event for event, _ in outbox[1]] == ['zalo_message_updated']
    assert json.loads(outbox[0].read_text(encoding='utf-8'))[0]['status'] == delivery_status


@pytest.mark.parametrize('exception,status,code', [
    (httpx.ReadTimeout, 504, 'TIMEOUT'),
    (httpx.ConnectError, 502, 'NETWORK_ERROR'),
])
def test_transport_failure_does_not_claim_delivery(outbox, monkeypatch, exception, status, code):
    requests = []

    def fail(request):
        requests.append(request)
        raise exception('synthetic failure', request=request)

    mock_provider(monkeypatch, fail)
    response = send_report()
    assert response.status_code == status
    assert response.json()['message']['status'] == 'UNKNOWN'
    assert response.json()['message']['error_code'] == code
    assert len(requests) == 1, 'Do not retry ambiguous sends and risk duplicate messages'


def test_provider_acceptance_is_sent_not_delivered(outbox, monkeypatch):
    def accept(request):
        assert outbox[1] == [], 'Do not broadcast success before the provider responds'
        payload = json.loads(request.content)
        assert payload['recipient']['user_id'] == 'caregiver-zalo-uid'
        assert payload['recipient']['user_id'] != zalo.ZALO_OA_ID
        assert 'Synthetic connectivity test' in payload['message']['text']
        assert 'Đối chiếu ảnh: Chưa thực hiện hoặc chưa xác minh' in payload['message']['text']
        assert 'Độ tin cậy AI: 0%' not in payload['message']['text']
        assert 'Lời người cao tuổi:' not in payload['message']['text']
        return httpx.Response(200, json={'error': 0, 'data': {'message_id': 'real-provider-message-id'}})

    mock_provider(monkeypatch, accept)
    response = send_report()
    assert response.status_code == 200 and response.json()['success'] is True
    message = response.json()['message']
    assert message['status'] == 'SENT'
    assert message['provider_message_id'] == 'real-provider-message-id'
    assert [event for event, _ in outbox[1]] == ['zalo_message_sent']
    assert json.loads(outbox[0].read_text(encoding='utf-8'))[0]['provider_message_id'] == 'real-provider-message-id'


def test_configuration_is_not_account_verification(outbox, monkeypatch):
    configured = client.get('/api/zalo/config').json()
    assert configured['status'] == 'configured'
    assert configured['oa_verified'] is None
    assert 'ZALO_APP_ID' in configured['missing']
    assert 'synthetic-test-token' not in json.dumps(configured)
    assert 'caregiver-zalo-uid' not in json.dumps(configured)
    monkeypatch.setattr(zalo, 'ZALO_ACCESS_TOKEN', '')
    incomplete = client.get('/api/zalo/config').json()
    assert incomplete['status'] == 'not_configured'
    assert 'ZALO_ACCESS_TOKEN' in incomplete['missing']
    assert client.post('/api/zalo/webhook', json={'event': 'delivered'}).status_code == 503


@pytest.mark.parametrize('outcome', ['SENT', 'FAILED', 'UNKNOWN'])
def test_history_read_during_send_preserves_provider_result(outbox, monkeypatch, outcome):
    async def provider(message):
        # A history request may arrive while the real provider request is awaited.
        history = zalo.zalo_service.get_messages(allowed_elder_ids={1})
        assert history[0]['id'] == message['id']
        assert history[0]['status'] == 'PENDING'
        await zalo.zalo_service.confirm_message(message['id'], 'Test caregiver')
        if outcome != 'SENT':
            raise zalo.ZaloSendError('TEST_ERROR', 'Synthetic failure', 502, outcome)
        return 'provider-id-after-history-read'

    monkeypatch.setattr(zalo.zalo_service, '_call_zalo_openapi', provider)
    response = send_report()
    assert response.status_code == (200 if outcome == 'SENT' else 502)
    message = response.json()['message']
    persisted = json.loads(outbox[0].read_text(encoding='utf-8'))[0]
    assert message['status'] == persisted['status'] == outcome
    assert persisted['caregiver_confirmed'] is True
    assert 'Test caregiver' in persisted['notes']
    if outcome == 'SENT':
        assert persisted['provider_message_id'] == 'provider-id-after-history-read'
    else:
        assert persisted['error_code'] == 'TEST_ERROR'
    # The final result must also survive a service restart.
    assert zalo.ZaloService().get_message(message['id'])['status'] == outcome


def test_old_records_are_preserved_without_unproven_delivery(outbox):
    outbox[0].write_text(json.dumps([{'id': 'old', 'status': 'DELIVERED', 'notes': 'keep me'}]), encoding='utf-8')
    service = zalo.ZaloService()
    message = service.get_message('old')
    assert message['status'] == 'UNVERIFIED'
    assert message['notes'] == 'keep me' and message['legacy_status'] == 'DELIVERED'


def test_fresh_storage_does_not_generate_fake_delivered_messages(outbox):
    assert zalo.ZaloService().get_messages() == []


def test_unimplemented_integrations_fail_explicitly_even_with_credentials(outbox, monkeypatch):
    monkeypatch.setenv('STRINGEE_API_KEY_SID', 'configured')
    monkeypatch.setenv('STRINGEE_API_KEY_SECRET', 'configured')

    async def check():
        call = await telephony_client.initiate_outbound_call('TEST', 'Test', 'session', 'https://example.invalid')
        transfer = await telephony_client.transfer_to_hotline('call')
        precall = await zalo_zns_service.send_pre_call_notification('TEST', 'Test', '08:00', 'Test')
        fallback = await zalo_zns_service.send_missed_call_fallback('TEST', 'Test', 'patient')
        scheduler = await call_scheduler_worker.scan_and_dispatch_calls()
        for result in [call, transfer, precall, fallback, scheduler]:
            assert result['success'] is False and result['status'] == 'UNAVAILABLE'
            assert result['error_code'] == 'NOT_IMPLEMENTED'
            assert 'message_id' not in result and 'call_id' not in result
        assert transfer['transferred'] is False
        assert await telephony_client.hangup_call('call') is False
        assert scheduler['dispatched_count'] == 0

    asyncio.run(check())
