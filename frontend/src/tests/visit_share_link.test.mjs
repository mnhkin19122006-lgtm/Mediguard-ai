import test from 'node:test';
import assert from 'node:assert/strict';

import { buildVisitShareLink, readVisitToken } from '../utils/visitShareLink.js';

test('new QR links keep the bearer token in the fragment', () => {
  const link = buildVisitShareLink('secret_token', '', 'https://app.example.com');
  assert.equal(link, 'https://app.example.com/#visit=secret_token');
  assert.equal(new URL(link).search, '');
});

test('public HTTPS origin works; remote HTTP is refused', () => {
  assert.equal(buildVisitShareLink('abc', 'https://doctor.example.org/path', 'http://localhost:5173'),
    'https://doctor.example.org/#visit=abc');
  assert.equal(buildVisitShareLink('abc', '', 'http://localhost:5173'),
    'http://localhost:5173/#visit=abc');
  assert.throws(() => buildVisitShareLink('abc', '', 'http://remote.example.org'), /HTTPS/);
});

test('reader prioritizes fragment and still accepts legacy query links', () => {
  assert.equal(readVisitToken({ hash: '#visit=new', search: '?visit=old' }), 'new');
  assert.equal(readVisitToken({ hash: '', search: '?visit=old' }), 'old');
  assert.equal(readVisitToken({ hash: '#other=x', search: '' }), null);
});
