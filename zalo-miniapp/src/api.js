export function createApiClient(baseUrl, transport = fetch) {
  const url = new URL(baseUrl);
  const local = ['localhost', '127.0.0.1'].includes(url.hostname);
  if (url.protocol !== 'https:' && !(local && url.protocol === 'http:')) {
    throw new Error('API MediGuard phải dùng HTTPS khi chạy trong Zalo.');
  }
  const origin = url.toString().replace(/\/$/, '');

  async function request(path, { token, method = 'GET', body } = {}) {
    const response = await transport(`${origin}${path}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(typeof result.detail === 'string' ? result.detail : `HTTP ${response.status}`);
      error.status = response.status;
      throw error;
    }
    return result;
  }

  return {
    login: (username, password) => request('/api/auth/login', {
      method: 'POST', body: { username, password },
    }),
    elders: (token) => request('/api/auth/elders', { token }),
    schedules: (token, elderId) => request(`/api/schedules/?elder_id=${encodeURIComponent(elderId)}`, { token }),
    messages: (token, elderId) => request(`/api/zalo/messages?elder_id=${encodeURIComponent(elderId)}`, { token }),
    zaloConfig: () => request('/api/zalo/config'),
  };
}

export const configuredApiBase = import.meta.env?.VITE_MEDIGUARD_API_BASE_URL
  || (import.meta.env?.DEV && typeof window !== 'undefined' ? window.location.origin : '');
