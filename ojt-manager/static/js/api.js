/**
 * api.js - Complete shared helpers for ClockInEDU
 */

const ROLE_DASHBOARDS = {
  student: '/student/dashboard/',
  industry_mentor: '/mentor/dashboard/',
  faculty_adviser: '/adviser/dashboard/',
  system_admin: '/admin-panel/dashboard/',
};

function extractUserAndRole(payload) {
  if (!payload || typeof payload !== 'object') return { user: null, role: null };
  const candidate = payload.result || payload.user || payload;
  const role =
    candidate.role ||
    (candidate.profile && candidate.profile.role) ||
    payload.role ||
    null;
  return { user: candidate, role };
}

// ---------- CSRF ----------
function getCookie(name) {
  const match = document.cookie.match(new RegExp('(^|;\\s*)' + name + '=([^;]*)'));
  return match ? decodeURIComponent(match[2]) : '';
}

async function ensureCsrfToken() {
  let token = getCookie('csrftoken');
  if (!token) {
    const res = await fetch('/api/auth/csrf/', { credentials: 'same-origin' });
    const data = await res.json();
    token = data.csrfToken || getCookie('csrftoken');
  }
  return token;
}

// ---------- Fetch Wrapper ----------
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

  if (method !== 'GET' && method !== 'HEAD') {
    headers['X-CSRFToken'] = await ensureCsrfToken();
  }

  let response;
  try {
    response = await fetch(url, { ...options, method, headers, body, credentials: 'same-origin' });
  } catch (networkError) {
    throw new Error('Cannot reach the server. Check your connection and try again.');
  }

  let data = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    data = await response.json();
  }

  if (response.status === 401 && !window.location.pathname.startsWith('/login') && window.location.pathname !== '/') {
    window.location.href = '/login/';
    throw new Error('Your session has expired. Please log in again.');
  }

  if (!response.ok) {
    const message = (data && (data.detail || data.error || data.message)) ||
                    `Something went wrong (error ${response.status}).`;
    const err = new Error(message);
    err.status = response.status;
    err.data = data;
    throw err;
  }
  return data;
}

// ---------- Auth Session & Sidebar Hydration ----------
async function initSessionUser(expectedRole = null) {
  try {
    const response = await apiFetch('/api/auth/me/');
    const { user, role } = extractUserAndRole(response);
    if (user && !user.role && role) user.role = role;

    if (expectedRole && role !== expectedRole) {
      window.location.href = ROLE_DASHBOARDS[role] || '/login/';
      return null;
    }

    renderNavbarForUser(user);
    return user;
  } catch (err) {
    if (expectedRole) {
      window.location.href = '/login/';
    }
    return null;
  }
}

function renderNavbarForUser(user) {
  const navLinks = document.getElementById('navLinks');
  const navUser = document.getElementById('navUserSection');
  const roleBadge = document.getElementById('topbarRoleBadge');
  if (!navLinks || !navUser || !user) return;

  const roleLabels = {
    student: 'Student Trainee',
    industry_mentor: 'Industry Mentor',
    faculty_adviser: 'Faculty Adviser',
    system_admin: 'System Administrator',
  };

  const linksByRole = {
    student: [
      { label: 'Overview', href: '/student/dashboard/', icon: 'bi-grid-1x2-fill' },
      { label: 'Attendance & Logs', href: '/student/dashboard/#logs-section', icon: 'bi-clock-history' },
      { label: 'Weekly Reports', href: '/student/dashboard/#reports-section', icon: 'bi-file-earmark-pdf' },
      { label: 'Milestones', href: '/student/dashboard/#milestones-section', icon: 'bi-flag' },
    ],
    industry_mentor: [
      { label: 'Mentor Overview', href: '/mentor/dashboard/', icon: 'bi-grid-1x2-fill' },
      { label: 'Trainee Queue', href: '/mentor/dashboard/#review-queue', icon: 'bi-check2-square' },
      { label: 'Evaluations', href: '/mentor/dashboard/#evaluations', icon: 'bi-clipboard-data' },
    ],
    faculty_adviser: [
      { label: 'Adviser Overview', href: '/adviser/dashboard/', icon: 'bi-grid-1x2-fill' },
      { label: 'Advisee Risk Monitor', href: '/adviser/dashboard/#risk-table', icon: 'bi-people' },
      { label: 'Milestones & Grading', href: '/adviser/dashboard/#grading', icon: 'bi-award' },
    ],
    system_admin: [
      { label: 'Platform Summary', href: '/admin-panel/dashboard/', icon: 'bi-speedometer2' },
      { label: 'Django Admin', href: '/admin/', icon: 'bi-gear' },
    ],
  };

  if (roleBadge) {
    roleBadge.innerHTML = '';
    const icon = document.createElement('i');
    icon.className = 'bi bi-person-badge text-primary';
    const text = document.createElement('span');
    text.textContent = roleLabels[user.role] || user.role;
    roleBadge.append(icon, text);
  }

  navLinks.innerHTML = '';
  const currentPath = window.location.pathname;
  (linksByRole[user.role] || []).forEach(item => {
    const li = document.createElement('li');
    li.className = 'nav-item';

    const a = document.createElement('a');
    const isActive = item.href.split('#')[0] === currentPath && !item.href.includes('#');
    a.className = `nav-link ${isActive ? 'active' : ''}`;
    a.href = item.href;

    const iconEl = document.createElement('i');
    iconEl.className = `bi ${item.icon}`;

    const labelEl = document.createElement('span');
    labelEl.textContent = item.label;

    a.append(iconEl, labelEl);
    li.appendChild(a);
    navLinks.appendChild(li);
  });

  const displayName = user.full_name || user.username || 'User';
  const initials = displayName
    .split(' ')
    .map(part => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  navUser.innerHTML = '';
  const card = document.createElement('div');
  card.className = 'sidebar-user-card d-flex align-items-center justify-content-between gap-2';

  const leftGroup = document.createElement('div');
  leftGroup.className = 'd-flex align-items-center gap-2 overflow-hidden';

  const avatar = document.createElement('div');
  avatar.className = 'user-avatar-initials';
  avatar.textContent = initials || 'U';

  const info = document.createElement('div');
  info.className = 'overflow-hidden';

  const nameDiv = document.createElement('div');
  nameDiv.className = 'fw-semibold small text-truncate';
  nameDiv.textContent = displayName;

  const roleDiv = document.createElement('div');
  roleDiv.className = 'text-muted text-truncate';
  roleDiv.style.fontSize = '0.75rem';
  roleDiv.textContent = roleLabels[user.role] || user.role;

  info.append(nameDiv, roleDiv);
  leftGroup.append(avatar, info);

  const logoutBtn = document.createElement('button');
  logoutBtn.type = 'button';
  logoutBtn.className = 'btn btn-sm btn-outline-secondary border-0';
  logoutBtn.title = 'Sign out';
  logoutBtn.setAttribute('aria-label', 'Sign out');
  logoutBtn.innerHTML = '<i class="bi bi-box-arrow-right"></i>';
  logoutBtn.addEventListener('click', async () => {
    try {
      await apiFetch('/api/auth/logout/', { method: 'POST' });
    } finally {
      window.location.href = '/login/';
    }
  });

  card.append(leftGroup, logoutBtn);
  navUser.appendChild(card);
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
  bodyEl.textContent = message;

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

// ---------- XSS & Form Helpers ----------
function escapeHTML(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML;
}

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

function debounce(fn, ms = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}