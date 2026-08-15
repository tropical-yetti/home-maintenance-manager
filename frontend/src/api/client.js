// Defaults to the same host the page was loaded from (just port 8000), so the app
// works unmodified when opened via a LAN IP (e.g. from a phone) and not just
// "localhost". Set VITE_API_BASE_URL to override for tunnels/public domains/reverse
// proxies where the backend isn't reachable at "<page host>:8000".
const DEFAULT_API_BASE = `${window.location.protocol}//${window.location.hostname}:8000/api`;
const API_BASE = import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE;

async function handleResponse(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

function request(path, options = {}) {
  return fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  }).then(handleResponse);
}

export const api = {
  get: (path) => request(path),
  post: (path, data) => request(path, { method: "POST", body: JSON.stringify(data) }),
  put: (path, data) => request(path, { method: "PUT", body: JSON.stringify(data) }),
  del: (path) => request(path, { method: "DELETE" }),
  // No Content-Type header here: the browser sets multipart/form-data with the
  // correct boundary itself, which it can only do if we don't set it manually.
  upload: (path, file) => {
    const formData = new FormData();
    formData.append("file", file);
    return fetch(`${API_BASE}${path}`, { method: "POST", body: formData }).then(handleResponse);
  },
  // For direct links (<a href>, window.open) rather than fetch()-mediated calls.
  url: (path) => `${API_BASE}${path}`,
};
