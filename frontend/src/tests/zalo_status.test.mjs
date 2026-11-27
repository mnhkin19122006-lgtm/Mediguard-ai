import test from 'node:test';
import assert from 'node:assert/strict';
import { zaloMessageStatus, zaloConfigStatus } from '../utils/zaloStatus.js';
import { fetchZaloConfig, sendZaloPillReport } from '../services/api.js';

test('Delivery labels distinguish accepted, failed, unknown and legacy messages', () => {
  assert.match(zaloMessageStatus('SENT'), /chưa xác nhận đã nhận/);
  assert.match(zaloMessageStatus('FAILED'), /thất bại/);
  assert.match(zaloMessageStatus('UNKNOWN'), /kiểm tra trước khi gửi lại/);
  for (const status of ['DELIVERED', 'UNVERIFIED', undefined]) {
    assert.match(zaloMessageStatus(status), /[Cc]hưa xác minh/);
  }
  assert.match(zaloConfigStatus({ status: 'configured' }), /Chưa xác minh kết nối/);
  assert.match(zaloConfigStatus({ status: 'not_configured' }), /Chưa cấu hình/);
});

test('Configuration errors are unavailable and sends propagate provider errors', async () => {
  global.sessionStorage = global.localStorage = { getItem: () => null };
  global.fetch = async () => ({ ok: false, json: async () => ({ detail: 'Zalo từ chối tin nhắn' }) });
  assert.equal((await fetchZaloConfig()).status, 'unavailable');
  await assert.rejects(sendZaloPillReport({ elder_id: 1 }), /Zalo từ chối tin nhắn/);
  global.fetch = async () => { throw new Error('Offline'); };
  assert.equal((await fetchZaloConfig()).status, 'unavailable');
});
