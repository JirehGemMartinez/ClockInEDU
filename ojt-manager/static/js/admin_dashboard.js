/**
 * admin_dashboard.js
 * Wires System Administrator dashboard to /api/auth/dashboard/admin/ and /api/auth/dashboard/charts/
 */

let adminCharts = [];

document.addEventListener('DOMContentLoaded', async () => {
  const user = await initSessionUser('system_admin');
  if (!user) return;

  await loadAdminDashboard();

  document.getElementById('refreshAdminBtn').addEventListener('click', async () => {
    await loadAdminDashboard();
    showToast('Platform metrics refreshed.', 'info');
  });
});

async function loadAdminDashboard() {
  try {
    const [dashRes, chartsRes] = await Promise.allSettled([
      apiFetch('/api/auth/dashboard/admin/'),
      apiFetch('/api/auth/dashboard/charts/'),
    ]);

    const dash = dashRes.status === 'fulfilled' ? (dashRes.value.result || dashRes.value) : {};
    renderAdminSummary(dash);

    if (chartsRes.status === 'fulfilled') {
      renderAdminCharts(chartsRes.value.result || chartsRes.value);
    }
  } catch (err) {
    showToast(err.message || 'Failed to load administrator dashboard.', 'danger');
  }
}

function renderAdminSummary(dash) {
  if (dash.generated_at) {
    const ts = new Date(dash.generated_at);
    document.getElementById('adminGeneratedAt').textContent = Number.isNaN(ts.getTime())
      ? `Updated: ${dash.generated_at}`
      : `Updated: ${ts.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
  }

  const accounts = dash.accounts || dash.users || dash.user_summary || {};
  const orgs = dash.organizations || dash.organization_summary || {};
  const placements = dash.placements || dash.placement_summary || {};
  const audit = dash.audit || dash.audit_summary || dash.audit_logs || {};
  const settingsMeta = dash.settings || dash.system_settings || dash.settings_metadata || {};

  // Top KPIs
  const totalUsers = accounts.total ?? accounts.total_users ?? dash.total_users ?? 0;
  const totalOrgs = orgs.total ?? orgs.total_organizations ?? dash.total_organizations ?? 0;
  const totalPlacements = placements.total ?? placements.total_placements ?? dash.total_placements ?? 0;
  const totalAudits = audit.total ?? audit.total_events ?? dash.total_audit_events ?? 0;

  document.getElementById('kpiAdminUsers').textContent = totalUsers;
  document.getElementById('kpiAdminOrgs').textContent = totalOrgs;
  document.getElementById('kpiAdminPlacements').textContent = totalPlacements;
  document.getElementById('kpiAdminAudits').textContent = totalAudits;

  if (placements.active != null) {
    document.getElementById('kpiAdminPlacementsSub').textContent = `${placements.active} currently active`;
  }

  // Breakdown Table
  const breakdownBody = document.getElementById('adminBreakdownBody');
  breakdownBody.innerHTML = '';

  const rows = [];
  const roleCounts = accounts.by_role || accounts.roles || accounts;
  if (roleCounts && typeof roleCounts === 'object') {
    Object.entries(roleCounts).forEach(([key, val]) => {
      if (typeof val === 'number' && key !== 'total' && key !== 'total_users') {
        rows.push({ category: 'User Role', label: formatLabel(key), count: val });
      }
    });
  }

  const placementCounts = placements.by_status || placements;
  if (placementCounts && typeof placementCounts === 'object') {
    Object.entries(placementCounts).forEach(([key, val]) => {
      if (typeof val === 'number' && key !== 'total' && key !== 'total_placements') {
        rows.push({ category: 'Placement', label: formatLabel(key), count: val });
      }
    });
  }

  if (rows.length === 0) {
    appendEmptyRow(breakdownBody, 3, 'No role or placement breakdown counts returned.');
  } else {
    rows.forEach(r => {
      const tr = document.createElement('tr');
      const tdCat = document.createElement('td');
      tdCat.className = 'small text-secondary';
      tdCat.textContent = r.category;

      const tdLabel = document.createElement('td');
      tdLabel.className = 'fw-semibold';
      tdLabel.textContent = r.label;

      const tdCount = document.createElement('td');
      tdCount.className = 'text-end fw-bold';
      tdCount.textContent = r.count;

      tr.append(tdCat, tdLabel, tdCount);
      breakdownBody.appendChild(tr);
    });
  }

  // Settings Metadata & Audit Summary Table
  const metaBody = document.getElementById('adminMetadataBody');
  metaBody.innerHTML = '';
  const metaRows = [];

  if (Array.isArray(settingsMeta)) {
    settingsMeta.forEach(item => {
      metaRows.push({
        key: item.key || item.name || 'System Setting',
        val: item.status || (item.is_configured != null ? (item.is_configured ? 'Configured' : 'Unconfigured') : 'Redacted'),
      });
    });
  } else if (settingsMeta && typeof settingsMeta === 'object') {
    Object.entries(settingsMeta).forEach(([k, v]) => {
      metaRows.push({
        key: formatLabel(k),
        val: typeof v === 'object' ? JSON.stringify(v) : String(v),
      });
    });
  }

  if (audit && typeof audit === 'object') {
    Object.entries(audit).forEach(([k, v]) => {
      if (typeof v !== 'object') {
        metaRows.push({ key: `Audit: ${formatLabel(k)}`, val: String(v) });
      }
    });
  }

  if (metaRows.length === 0) {
    appendEmptyRow(metaBody, 2, 'System configuration and audit summaries are active.');
  } else {
    metaRows.forEach(item => {
      const tr = document.createElement('tr');
      const tdKey = document.createElement('td');
      tdKey.className = 'fw-semibold small';
      tdKey.textContent = item.key;

      const tdVal = document.createElement('td');
      tdVal.className = 'small text-secondary';
      tdVal.textContent = item.val;

      tr.append(tdKey, tdVal);
      metaBody.appendChild(tr);
    });
  }
}

function renderAdminCharts(payload) {
  adminCharts.forEach(c => c.destroy());
  adminCharts = [];

  const charts = (payload && Array.isArray(payload.charts)) ? payload.charts : [];
  if (charts.length === 0) return;

  const grid = document.getElementById('adminChartsGrid');
  grid.innerHTML = '';
  const palette = ['#2563eb', '#059669', '#d97706', '#7c3aed', '#0891b2'];

  charts.forEach((spec, idx) => {
    const col = document.createElement('div');
    col.className = charts.length > 1 ? 'col-12 col-lg-6' : 'col-12';

    const title = document.createElement('h4');
    title.className = 'h6 fw-semibold mb-2';
    title.textContent = spec.title || `Platform Chart ${idx + 1}`;

    const wrap = document.createElement('div');
    wrap.style.position = 'relative';
    wrap.style.height = '250px';
    wrap.style.width = '100%';

    const canvas = document.createElement('canvas');
    wrap.appendChild(canvas);
    col.append(title, wrap);
    grid.appendChild(col);

    if (idx === 0) {
      document.getElementById('adminPrimaryChartTitle').textContent = spec.title || 'Platform-Wide OJT Analytics';
    }

    const datasets = (spec.data && spec.data.datasets ? spec.data.datasets : []).map((ds, dIdx) => ({
      ...ds,
      backgroundColor: ds.backgroundColor || (spec.type === 'doughnut' || spec.type === 'pie' ? palette : 'rgba(37, 99, 235, 0.2)'),
      borderColor: ds.borderColor || palette[dIdx % palette.length],
      borderWidth: 2,
    }));

    const instance = new Chart(canvas.getContext('2d'), {
      type: spec.type || 'bar',
      data: {
        labels: (spec.data && spec.data.labels) || [],
        datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom' } },
      },
    });
    adminCharts.push(instance);
  });
}

function appendEmptyRow(tbody, colSpan, message) {
  const tr = document.createElement('tr');
  const td = document.createElement('td');
  td.colSpan = colSpan;
  td.className = 'text-center text-muted py-4';
  td.textContent = message;
  tr.appendChild(td);
  tbody.appendChild(tr);
}

function formatLabel(str) {
  return String(str || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, ch => ch.toUpperCase());
}