import { ENDPOINTS, API_BASE_URL } from '../lib/constants';

// Centralized API service — all backend calls must go through here.
// Every function rejects with a readable Error when the request fails, so
// screens show an error state and never present invented data as real.

async function request(path, { params = {}, ...options } = {}) {
  const url = new URL(`${API_BASE_URL}${path}`);
  Object.entries(params).forEach(([key, value]) => url.searchParams.append(key, value));

  let res;
  try {
    res = await fetch(url, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch (err) {
    throw new Error('Cannot reach the NomadReady server. Check that the backend is running.', { cause: err });
  }

  // Error pages may be HTML, so a body that is not JSON is treated as empty.
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(body?.error || body?.detail || `The server returned an error (${res.status}).`);
  }
  if (body === null) {
    throw new Error('The server returned an unreadable response.');
  }
  return body;
}

export function getCurrentScore() {
  return request(ENDPOINTS.CURRENT_SCORE);
}

export function recalculateScore() {
  return request(ENDPOINTS.RECALCULATE_SCORE, { method: 'POST' });
}

export function getListings(params = {}) {
  return request(ENDPOINTS.LISTINGS, { params });
}

export function getDestination(slug = 'carles') {
  return request(`${ENDPOINTS.DESTINATIONS}${slug}/`);
}

export function generateAIAdvice({ destination_name }) {
  return request(ENDPOINTS.AI_ADVISOR, {
    method: 'POST',
    body: JSON.stringify({ destination_name }),
  });
}

export default {
  getCurrentScore,
  recalculateScore,
  getListings,
  getDestination,
  generateAIAdvice,
};
