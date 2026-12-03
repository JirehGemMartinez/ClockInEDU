/**
 * api.js - shared helpers for ClockInEDU (loaded on every page via base.html)
 *
 *   apiFetch(url, options)   fetch wrapper: CSRF token, JSON, error handling
 *   showToast(message, type) Bootstrap toast (success | danger | warning | info)
 *   escapeHTML(str)          escape text before putting it in innerHTML
 *   validateForm(form)       Bootstrap-style client-side validation
 *   debounce(fn, ms)         for live search inputs
 */

// ---------- CSRF ----------
function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute('content') : '';
}

// ---------- fetch wrapper ----------
/**
 * Usage:
 *   const data = await apiFetch('/api/logs/');                       // GET
 *   const data = await apiFetch('/api/clock/in/', { method: 'POST' });
 *   const data = await apiFetch('/api/logs/', { method: 'POST', body: { task: 'Wrote tests' } });
 *
 * - Plain objects in `body` are sent as JSON. FormData (file uploads) is sent as-is.
 * - Throws an Error with a readable message on non-2xx responses.
 */
async function apiFetch(url, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = {
    'X-Requested-With': 'XMLHttpRequest',
    'Accept': 'application/json',
    ...(options.headers || {}),
  };

  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body === 'object') {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }

  // Every state-changing request carries the CSRF token
  if (method !== 'GET' && method !== 'HEAD') {
    headers['X-CSRFToken'] = getCsrfToken();
  }

  let response;
  try {
    response = await fetch(url, { ...options, method, headers, body, credentials: 'same-origin' });
  } catch (networkError) {
    throw new Error('Cannot reach the server. Check your connection and try again.');
  }

  if (response.status === 401) {
    window.location.href = '/login/';
    throw new Error('Your session has expired. Please log in again.');
  }
  if (response.status === 403) {
    throw new Error('You do not have permission to do that.');
  }

  let data = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    data = await response.json();
  }

  if (!response.ok) {
    const message = (data && (data.error || data.detail || data.message)) ||
                    `Something went wrong (error ${response.status}).`;
    const err = new Error(message);
    err.status = response.status;
    err.data = data; // e.g. field errors from server-side validation
    throw err;
  }
  return data;
}

// ---------- Toasts ----------
function showToast(message, type = 'success') {
  const container = document.getElementById('toastContainer');
  if (!container || !window.bootstrap) return;

  const toastEl = document.createElement('div');
  toastEl.className = `toast align-items-center text-bg-${type} border-0`;
  toastEl.setAttribute('role', type === 'danger' ? 'alert' : 'status');

  const flex = document.createElement('div');
  flex.className = 'd-flex';

  const bodyEl = document.createElement('div');
  bodyEl.className = 'toast-body';
  bodyEl.textContent = message; // textContent => no XSS

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'btn-close btn-close-white me-2 m-auto';
  closeBtn.setAttribute('data-bs-dismiss', 'toast');
  closeBtn.setAttribute('aria-label', 'Close');

  flex.append(bodyEl, closeBtn);
  toastEl.appendChild(flex);
  container.appendChild(toastEl);

  const toast = new bootstrap.Toast(toastEl, { delay: 4000 });
  toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
  toast.show();
}

// ---------- XSS helper ----------
// Prefer element.textContent. Only use this if you must build an innerHTML string.
function escapeHTML(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML;
}

// ---------- Client-side form validation ----------
// Add `novalidate` to the <form>, then call validateForm(form) in the submit handler.
// Returns true when valid. Server-side validation is still required.
function validateForm(form) {
  if (!form.checkValidity()) {
    form.classList.add('was-validated');
    const firstInvalid = form.querySelector(':invalid');
    if (firstInvalid) firstInvalid.focus();
    return false;
  }
  form.classList.remove('was-validated');
  return true;
}

// ---------- Misc ----------
function debounce(fn, ms = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

// Show Django flash messages (from the messages framework) as toasts
document.addEventListener('DOMContentLoaded', () => {
  const el = document.getElementById('django-messages');
  if (!el) return;
  try {
    JSON.parse(el.textContent).forEach(m => {
      const map = { error: 'danger', success: 'success', warning: 'warning', info: 'info', debug: 'info' };
      showToast(m.text, map[m.level] || 'info');
    });
  } catch (e) { /* ignore malformed JSON */ }
});