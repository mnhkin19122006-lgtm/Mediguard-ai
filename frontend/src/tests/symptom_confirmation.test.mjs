import test from 'node:test';
import assert from 'node:assert/strict';

const mockStorage = () => {
  const storage = new Map();
  return {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  };
};
global.sessionStorage = mockStorage();
global.localStorage = mockStorage();

const { confirmSymptom, setStoredUser } = await import('../services/api.js');

test('symptom confirmation uses the session token without a client supplied caregiver ID', async () => {
  setStoredUser({ access_token: 'test-token', role: 'CAREGIVER' });
  let request;
  global.fetch = async (url, options) => {
    request = { url, options };
    return { ok: true, json: async () => ({ success: true }) };
  };

  const result = await confirmSymptom(42, 'Đã gọi điện kiểm tra');

  assert.equal(result.success, true);
  assert.match(request.url, /\/api\/symptoms\/42\/confirm$/);
  assert.equal(request.options.headers.Authorization, 'Bearer test-token');
  assert.deepEqual(JSON.parse(request.options.body), { notes: 'Đã gọi điện kiểm tra' });
});

test('symptom confirmation shows the API rejection reason', async () => {
  global.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: 'Không có quyền truy cập hồ sơ này' }),
  });

  await assert.rejects(confirmSymptom(42, 'Đã kiểm tra'), /Không có quyền truy cập hồ sơ này/);
});

test('family PIN confirmation sends its scoped token', async () => {
  let request;
  global.fetch = async (url, options) => {
    request = { url, options };
    return { ok: true, json: async () => ({ success: true }) };
  };

  await confirmSymptom(42, 'Đã kiểm tra', 'family-pin-token');

  assert.equal(request.options.headers.Authorization, 'Bearer family-pin-token');
  assert.deepEqual(JSON.parse(request.options.body), { notes: 'Đã kiểm tra' });
});
