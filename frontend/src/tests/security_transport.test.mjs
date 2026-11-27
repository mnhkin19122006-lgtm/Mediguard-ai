import test from 'node:test';
import assert from 'node:assert/strict';

const storage = () => {
  const data = new Map();
  return { getItem: key => data.get(key) || null, setItem: (key, value) => data.set(key, value), removeItem: key => data.delete(key) };
};
global.sessionStorage = storage();
global.localStorage = storage();
global.window = { location: { protocol: 'https:', host: 'mediguard.test' } };
const api = await import('../services/api.js');

test('Media URLs never expose bearer tokens', () => {
  api.setStoredUser({ access_token: 'private-jwt' });
  assert.equal(api.getMediaUrl('/storage/audio_cache/test.mp3'), '/storage/audio_cache/test.mp3');
  assert.equal(api.getMediaUrl('/storage/reference_images/test.jpg'), '/storage/reference_images/test.jpg');
});

test('Protected directories and vision uploads include the current session token', async () => {
  api.setStoredUser({ user_id: 10, access_token: 'test-token' });
  const calls = [];
  global.fetch = async (url, options = {}) => {
    calls.push({ url, options });
    return { ok: true, json: async () => [] };
  };
  await api.fetchUsers();
  await api.fetchElders();
  await api.verifyPillImage(new FormData());
  await api.fetchTriageTickets();
  assert.equal(calls.length, 4);
  for (const { options } of calls) assert.equal(options.headers.Authorization, 'Bearer test-token');
  assert.equal(calls[2].options.headers['Content-Type'], undefined, 'Browser must generate the multipart boundary');
});

test('WebSocket authenticates through subprotocols without a token in the URL', () => {
  const connections = [];
  global.WebSocket = class {
    constructor(url, protocols) { connections.push({ url, protocols }); }
    close() {}
  };
  api.setStoredUser({ user_id: 10, access_token: 'ws-test-token' });
  const disconnect = api.connectRealtimeUpdates(() => {});
  assert.equal(connections.length, 1);
  assert.equal(connections[0].url, 'wss://mediguard.test/api/ws/updates');
  assert.deepEqual(connections[0].protocols, ['mediguard', 'bearer.ws-test-token']);
  disconnect();
  api.clearStoredUser();
  api.connectRealtimeUpdates(() => {})();
  assert.equal(connections.length, 1, 'Logged-out users must not open a socket');
});

test('Call and Zalo APIs send the current authentication token', async () => {
  api.setStoredUser({ user_id: 10, access_token: 'call-zalo-token' });
  const requests = [];
  global.fetch = async (url, options = {}) => {
    requests.push({ url, options });
    return { ok: true, json: async () => [] };
  };
  await api.fetchZaloMessages(1);
  await api.sendZaloPillReport({ elder_id: 1 });
  await api.confirmZaloMessage('message');
  await api.triggerAICall(1);
  await api.submitCallResult({ elder_id: 1 });
  await api.fetchCallReports();
  await api.fetchPendingCallbacks();
  await api.resolveCallback(1, 'Checked');
  await api.fetchApprovedQuestions();
  await api.updateApprovedQuestions([]);
  await api.fetchCallStats();
  assert.equal(requests.length, 11);
  for (const { options } of requests) {
    assert.equal(options.headers.Authorization, 'Bearer call-zalo-token');
  }
});

test('Clinical API failures propagate rather than reporting a successful resolution', async () => {
  api.setStoredUser({ user_id: 10, access_token: 'test-token' });
  global.fetch = async () => ({ ok: false, json: async () => ({ detail: 'Demo disabled' }) });
  await assert.rejects(api.fetchTriageTickets(), /Demo disabled/);
  await assert.rejects(api.resolveTriageTicket('test', 'resolve_safe', 'test notes'));
});

test('Visit share fetches send the secret in JSON bodies', async () => {
  api.setStoredUser({ user_id: 1, access_token: 'owner-token' });
  const requests = [];
  global.fetch = async (url, options = {}) => {
    requests.push({ url, options });
    return {
      ok: true,
      json: async () => ({ reason: 'Checkup' }),
      blob: async () => new Blob(['<svg/>'], { type: 'image/svg+xml' }),
    };
  };
  const originalCreateObjectURL = URL.createObjectURL;
  URL.createObjectURL = () => 'blob:qr-test';
  try {
    await api.getVisitShare('private-visit-token');
    await api.getVisitShareQR('private-visit-token', 'https://app.example.com/#visit=private-visit-token');
  } finally {
    URL.createObjectURL = originalCreateObjectURL;
  }
  assert.equal(requests.length, 2);
  for (const { url, options } of requests) {
    assert.equal(options.method, 'POST');
    assert.equal(url.includes('private-visit-token'), false);
    assert.equal(JSON.parse(options.body).token, 'private-visit-token');
  }
  assert.match(requests[0].url, /\/api\/visit-shares\/public$/);
  assert.match(requests[1].url, /\/api\/visit-shares\/qr$/);
  assert.equal(requests[1].options.headers.Authorization, 'Bearer owner-token');
});

test('TTS requests use the logged-in session token', async () => {
  api.setStoredUser({ user_id: 1, access_token: 'tts-session-token' });
  let request;
  global.fetch = async (url, options = {}) => {
    request = { url, options };
    return { ok: true, json: async () => ({ audio_url: '/storage/audio_cache/test.mp3' }) };
  };
  await api.speakText('Xin chào');
  assert.match(request.url, /\/api\/voice\/speak$/);
  assert.equal(request.options.headers.Authorization, 'Bearer tts-session-token');
});
