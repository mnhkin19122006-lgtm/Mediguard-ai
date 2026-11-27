import test from 'node:test';
import assert from 'node:assert/strict';
import { createApiClient } from '../src/api.js';

test('deployed Mini App refuses insecure remote API URLs', () => {
  assert.throws(() => createApiClient('http://192.168.0.100:8000'), /HTTPS/);
  assert.doesNotThrow(() => createApiClient('http://localhost:8000'));
});

test('caregiver login and linked reads use the MediGuard API without URL tokens', async () => {
  const calls = [];
  const transport = async (url, options) => {
    calls.push({ url, options });
    return { ok: true, json: async () => url.endsWith('/login')
      ? { access_token: 'synthetic-token', role: 'CAREGIVER' }
      : [] };
  };
  const api = createApiClient('https://api.example.test/', transport);
  assert.equal((await api.login('caregiver', 'test-password')).role, 'CAREGIVER');
  await api.elders('synthetic-token');
  await api.schedules('synthetic-token', 3);
  await api.messages('synthetic-token', 3);
  assert.deepEqual(calls.map((call) => new URL(call.url).pathname), [
    '/api/auth/login', '/api/auth/elders', '/api/schedules/', '/api/zalo/messages',
  ]);
  assert.equal(calls[0].options.headers.Authorization, undefined);
  assert.equal(calls[1].options.headers.Authorization, 'Bearer synthetic-token');
  assert.ok(calls.every((call) => !call.url.includes('synthetic-token')));
});

test('backend failures are reported and never become empty success data', async () => {
  const api = createApiClient('https://api.example.test', async () => ({
    ok: false, status: 403, json: async () => ({ detail: 'Không có quyền xem hồ sơ' }),
  }));
  await assert.rejects(api.elders('token'), (error) => error.status === 403 && /Không có quyền/.test(error.message));
});
