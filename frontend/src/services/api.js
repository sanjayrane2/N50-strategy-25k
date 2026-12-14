const API_BASE = import.meta.env.VITE_API_BASE || '';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let errMsg = data.message || `Request failed (${res.status})`;
    if (typeof data.detail === 'string') {
      errMsg = data.detail;
    } else if (Array.isArray(data.detail) && data.detail.length > 0) {
      errMsg = data.detail
        .map((d) => `${(d.loc || []).slice(-1)[0] || 'field'}: ${d.msg}`)
        .join('; ');
    }
    throw new Error(errMsg);
  }
  return data;
}

export const api = {
  getState: (filter = 'all') => request(`/api/state?filter=${encodeURIComponent(filter)}`),
  getTrades: (filter = 'all') => request(`/api/trades?filter=${encodeURIComponent(filter)}`),
  setMode: (mode) => request('/api/config/mode', { method: 'POST', body: JSON.stringify({ mode }) }),
  selectBroker: (broker) =>
    request('/api/config/broker', { method: 'POST', body: JSON.stringify({ broker }) }),
  saveToken: (accessToken, clientId = '') =>
    request('/api/config/token', {
      method: 'POST',
      body: JSON.stringify({
        access_token: accessToken,
        client_id: clientId || null,
      }),
    }),
  saveAngelOne: ({ apiKey, clientId, pin, totpSecret }) =>
    request('/api/config/angelone', {
      method: 'POST',
      body: JSON.stringify({
        api_key: apiKey,
        client_id: clientId,
        pin,
        totp_secret: totpSecret,
      }),
    }),
  syncAngelOne: () => request('/api/config/angelone/sync', { method: 'POST' }),
  toggleEngine: (payload) =>
    request('/api/engine/toggle', { method: 'POST', body: JSON.stringify(payload) }),
  manualSquareOff: () => request('/api/trade/square-off', { method: 'POST' }),
  resetPaperWallet: () => request('/api/paper/reset', { method: 'POST' }),
  listStrategies: () => request('/api/strategies'),
  createStrategy: (payload) =>
    request('/api/strategies', { method: 'POST', body: JSON.stringify(payload) }),
  updateStrategy: (id, payload) =>
    request(`/api/strategies/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteStrategy: (id) => request(`/api/strategies/${id}`, { method: 'DELETE' }),
  selectStrategy: (strategyId) =>
    request('/api/strategies/select', {
      method: 'POST',
      body: JSON.stringify({ strategy_id: strategyId }),
    }),
};

export function createLiveSocket({ onMessage, onStatus }) {
  let ws = null;
  let reconnectTimer = null;
  let closedByClient = false;

  const getWsUrl = () => {
    if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL;
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    return `${proto}://${window.location.host}/ws/live`;
  };

  const connect = () => {
    if (closedByClient) return;
    onStatus?.('connecting');
    try {
      ws = new WebSocket(getWsUrl());
    } catch {
      scheduleReconnect();
      return;
    }

    ws.onopen = () => {
      onStatus?.('connected');
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data);
        onMessage?.(parsed);
      } catch {
        // Ignore non-JSON heartbeat replies
      }
    };

    ws.onerror = () => {
      onStatus?.('disconnected');
    };

    ws.onclose = () => {
      onStatus?.('disconnected');
      scheduleReconnect();
    };
  };

  const scheduleReconnect = () => {
    if (closedByClient) return;
    clearTimeout(reconnectTimer);
    reconnectTimer = setTimeout(connect, 2500);
  };

  connect();

  return () => {
    closedByClient = true;
    clearTimeout(reconnectTimer);
    if (ws && ws.readyState <= WebSocket.OPEN) {
      ws.close();
    }
  };
}

export function formatINR(value, showSign = false) {
  const num = Number(value || 0);
  const absFormatted = Math.abs(num).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (num < 0) return `-₹${absFormatted}`;
  if (showSign && num > 0) return `+₹${absFormatted}`;
  return `₹${absFormatted}`;
}
