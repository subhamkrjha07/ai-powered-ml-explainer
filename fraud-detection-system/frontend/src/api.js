const API_BASE = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  getSummary: () => request('/api/dashboard/summary'),
  getTransactions: (status = 'ALL', q = '', limit = 60) => {
    const params = new URLSearchParams({ status, q, limit: String(limit) });
    return request(`/api/transactions?${params.toString()}`);
  },
  getTrends: (hours = 24) => request(`/api/trends?hours=${hours}`),
  getAccounts: () => request('/api/accounts'),
  getModelInfo: () => request('/api/model/info'),
  getUserProfile: (userId) => request(`/api/users/${userId}/profile`),
  simulateTransaction: (scenario = 'random', accountId = null) =>
    request('/api/transactions/simulate', {
      method: 'POST',
      body: JSON.stringify({ scenario, account_id: accountId }),
    }),
  evaluateTransaction: (payload) =>
    request('/api/evaluate-transaction', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  ingestTransaction: (payload) =>
    request('/api/transactions/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  reviewFlag: (flagId, reviewStatus, reviewerNotes = '') =>
    request(`/api/flags/${flagId}/review`, {
      method: 'PATCH',
      body: JSON.stringify({
        review_status: reviewStatus,
        reviewer_notes: reviewerNotes,
      }),
    }),
};
