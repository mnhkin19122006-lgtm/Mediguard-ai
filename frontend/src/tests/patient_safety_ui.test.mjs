import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8');

test('vitals view does not fabricate, assess, or claim device measurements', async () => {
  const source = await read('../pages/elder/ElderHealthVitalsTab.jsx');
  assert.doesNotMatch(source, /Math\.random|setTimeout|Đo thành công|BÌNH THƯỜNG|MỨC AN TOÀN|Đạt tiêu chuẩn/);
  assert.match(source, /chưa khả dụng/i);
  assert.match(source, /chưa bị xóa/);
  assert.match(source, /không hiển thị như số đo y tế/);
});

test('emergency UI uses Phase 1 request IDs and never claims dispatch success', async () => {
  const source = await read('../pages/elder/ElderEmergencyTab.jsx');
  assert.match(source, /reportSymptom\(/);
  assert.match(source, /requestId\.current/);
  assert.match(source, /PROVIDER_ACCEPTED/);
  assert.match(source, /CAREGIVER_ACKNOWLEDGED/);
  assert.match(source, /UNKNOWN/);
  assert.match(source, /không biết cuộc gọi đã được thực hiện/);
  assert.match(source, /catch \{/);
  assert.match(source, /setStatus\('UNKNOWN'\)/);
  assert.match(source, /if \(busy \|\| !targetId\) return/);
  assert.match(source, /Chưa có số điện thoại liên hệ/);
  assert.match(source, /href="tel:115"/);
  assert.doesNotMatch(source, /0903 124 888|0987 654 321|128 Nguyễn Trãi|kèm vị trí nhà|bệnh án tim mạch/);
  assert.doesNotMatch(source, /Đã gửi thông báo cho các con/);
});
