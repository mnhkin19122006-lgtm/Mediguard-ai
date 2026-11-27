export function buildVisitShareLink(token, configuredOrigin, currentOrigin) {
  const address = new URL(configuredOrigin || currentOrigin);
  const local = address.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(address.hostname);
  if (address.protocol !== 'https:' && !local) {
    throw new Error('Cần mở ứng dụng qua địa chỉ HTTPS công khai để bác sĩ quét mã QR.');
  }
  return `${address.origin}/#visit=${encodeURIComponent(token)}`;
}

export function readVisitToken(location) {
  return new URLSearchParams((location.hash || '').replace(/^#/, '')).get('visit')
    || new URLSearchParams(location.search || '').get('visit');
}
