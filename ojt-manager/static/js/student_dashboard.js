/**
 * student_dashboard.js
 * Wires Student Trainee dashboard to /api/auth/ endpoints
 */

let activeAttendanceId = null;
let chartInstances = [];
const MAX_FILE_BYTES = 10 * 1024 * 1024; // 10 MB per settings.py

document.addEventListener('DOMContentLoaded', async () => {
  const user = await initSessionUser('student');
  if (!user) return;

  await loadAllStudentData();
  bindStudentActions();
});

async function loadAllStudentData() {
  try {
    const [dashboardRes, chartsRes, attendanceRes, logsRes, reportsRes, milestonesRes] = await Promise.allSettled([
      apiFetch('/api/auth/dashboard/student/'),
      apiFetch('/api/auth/dashboard/charts/'),
      apiFetch('/api/auth/attendance/'),
      apiFetch('/api/auth/daily-logs/'),
      apiFetch('/api/auth/weekly-reports/'),
      apiFetch('/api/auth/milestones/'),
    ]);

    const dash = dashboardRes.status === 'fulfilled' ? (dashboardRes.value.result || dashboardRes.value) : {};
    const attendanceList = extractList(attendanceRes, dash.attendance || dash.recent_attendance);
    const logsList = extractList(logsRes, dash.daily_logs || dash.recent_daily_logs);
    const reportsList = extractList(reportsRes, dash.weekly_reports);
    const milestonesList = extractList(milestonesRes, dash.milestones);

    renderPlacementAndKPIs(dash);
    syncClockButtons(attendanceList, dash);
    renderLogsAndAttendanceTable(attendanceList, logsList);
    renderWeeklyReportsTable(reportsList);
    renderMilestonesTable(milestonesList);

    if (chartsRes.status === 'fulfilled') {
      const chartPayload = chartsRes.value.result || chartsRes.value;
      renderStudentCharts(chartPayload);
    }
  } catch (err) {
    showToast(err.message || 'Failed to load dashboard data.', 'danger');
  }
}

function extractList(settledResult, fallback) {
  if (settledResult && settledResult.status === 'fulfilled') {
    const val = settledResult.value;
    if (Array.isArray(val)) return val;
    if (val && Array.isArray(val.result)) return val.result;
    if (val && val.result && Array.isArray(val.result.items)) return val.result.items;
  }
  return Array.isArray(fallback) ? fallback : [];
}

// ---------- KPI & Progress Hydration ----------
function renderPlacementAndKPIs(dash) {
  const placement = dash.placement || dash.active_placement || {};
  const progress = dash.progress || dash.hours || {};
  const risk = dash.risk || {};
  const evaluation = dash.academic_evaluation || dash.released_grade || {};

  // Placement Banner
  const companyEl = document.getElementById('placementCompanyName');
  const statusEl = document.getElementById('placementStatusBadge');
  const scheduleEl = document.getElementById('placementScheduleText');
  const supervisorEl = document.getElementById('placementSupervisorInfo');

  companyEl.textContent = placement.organization_name || placement.company_name || 'Active OJT Placement';
  statusEl.textContent = formatLabel(placement.status || 'Active');
  if (placement.start_date && placement.end_date) {
    scheduleEl.textContent = `${placement.start_date} to ${placement.end_date}`;
  }

  const mentorName = placement.mentor_name || placement.industry_mentor_name || 'Assigned Mentor';
  const adviserName = placement.adviser_name || placement.faculty_adviser_name || 'Assigned Adviser';
  supervisorEl.textContent = `Industry Mentor: ${mentorName} · Faculty Adviser: ${adviserName}`;

  // Hours & Progress
  const approved = Number(progress.approved_hours ?? progress.rendered_hours ?? 0);
  const pending = Number(progress.pending_hours ?? 0);
  const required = Number(progress.required_hours ?? placement.required_hours ?? 0);
  const remaining = Number(progress.remaining_hours ?? Math.max(0, required - approved));
  const pct = required > 0
    ? Math.min(100, Number(progress.completion_percentage ?? ((approved / required) * 100))).toFixed(1)
    : '0.0';

  document.getElementById('kpiApprovedHours').textContent = approved.toFixed(1);
  document.getElementById('kpiRequiredHours').textContent = `of ${required} required hours`;
  document.getElementById('kpiPendingHours').textContent = pending.toFixed(1);
  document.getElementById('kpiRemainingHours').textContent = remaining.toFixed(1);

  const riskLabel = risk.status || risk.classification || dash.risk_status || 'Unclassified';
  document.getElementById('kpiRiskStatus').textContent = formatLabel(riskLabel);

  const gradeText = evaluation.final_grade != null || evaluation.score != null
    ? `Final Grade: ${evaluation.final_grade ?? evaluation.score}`
    : 'Final Grade: Pending Release';
  document.getElementById('kpiGradeStatus').textContent = gradeText;

  // Progress Bar
  document.getElementById('progressPercentLabel').textContent = `${pct}%`;
  const bar = document.getElementById('hoursProgressBar');
  const container = document.getElementById('hoursProgressBarContainer');
  bar.style.width = `${pct}%`;
  container.setAttribute('aria-valuenow', pct);
}

// ---------- Clock-In / Clock-Out State ----------
function syncClockButtons(attendanceList, dash) {
  const openShift = dash.active_attendance || attendanceList.find(item => item.clock_in && !item.clock_out);
  const clockInBtn = document.getElementById('clockInBtn');
  const clockOutBtn = document.getElementById('clockOutBtn');
  const shiftLabel = document.getElementById('activeShiftLabel');

  if (openShift) {
    activeAttendanceId = openShift.id;
    clockInBtn.classList.add('d-none');
    clockOutBtn.classList.remove('d-none');
    shiftLabel.textContent = `Clocked in since ${formatTime(openShift.clock_in)}`;
    shiftLabel.className = 'fw-semibold small text-success';
  } else {
    activeAttendanceId = null;
    clockOutBtn.classList.add('d-none');
    clockInBtn.classList.remove('d-none');
    shiftLabel.textContent = 'Not clocked in';
    shiftLabel.className = 'fw-semibold small text-secondary';
  }
}

// ---------- Tables (Strictly XSS-Safe via textContent) ----------
function renderLogsAndAttendanceTable(attendanceList, logsList) {
  const tbody = document.getElementById('dailyLogsTableBody');
  const select = document.getElementById('logAttendanceSelect');
  tbody.innerHTML = '';
  select.innerHTML = '<option value="">Select a completed attendance shift...</option>';

  const logsByAttendance = new Map();
  logsList.forEach(log => {
    const attId = log.attendance_id || (log.attendance && log.attendance.id);
    if (attId) logsByAttendance.set(attId, log);
  });

  // Populate shift dropdown for Daily Log modal
  attendanceList.forEach(att => {
    if (att.clock_out) {
      const opt = document.createElement('option');
      opt.value = att.id;
      opt.textContent = `${att.date || att.attendance_date || 'Shift #' + att.id} (${formatTime(att.clock_in)} - ${formatTime(att.clock_out)})`;
      select.appendChild(opt);
    }
  });

  const rows = attendanceList.length > 0 ? attendanceList : logsList;
  if (rows.length === 0) {
    appendEmptyRow(tbody, 5, 'No attendance or daily log entries recorded yet.');
    return;
  }

  rows.forEach(item => {
    const tr = document.createElement('tr');
    const log = logsByAttendance.get(item.id) || (item.tasks_completed || item.description ? item : null);

    const tdDate = document.createElement('td');
    tdDate.className = 'fw-semibold';
    tdDate.textContent = item.date || item.attendance_date || item.log_date || '--';

    const tdTime = document.createElement('td');
    tdTime.className = 'small text-secondary';
    tdTime.textContent = item.clock_in
      ? `${formatTime(item.clock_in)} – ${item.clock_out ? formatTime(item.clock_out) : 'In Progress'}`
      : 'Logged Entry';

    const tdHours = document.createElement('td');
    const hrs = item.rendered_hours ?? item.hours ?? item.total_hours;
    tdHours.textContent = hrs != null ? `${Number(hrs).toFixed(2)} hrs` : '--';

    const tdTask = document.createElement('td');
    tdTask.className = 'small';
    tdTask.style.maxWidth = '340px';
    tdTask.textContent = log
      ? (log.tasks_completed || log.activities || log.description || 'Submitted')
      : 'No daily log submitted yet';

    const tdStatus = document.createElement('td');
    const statusText = (log && (log.status || log.review_status)) || item.status || item.review_status || 'Pending';
    tdStatus.appendChild(createStatusBadge(statusText));

    tr.append(tdDate, tdTime, tdHours, tdTask, tdStatus);
    tbody.appendChild(tr);
  });
}

function renderWeeklyReportsTable(reports) {
  const tbody = document.getElementById('weeklyReportsTableBody');
  tbody.innerHTML = '';

  if (reports.length === 0) {
    appendEmptyRow(tbody, 4, 'No weekly PDF reports uploaded yet.');
    return;
  }

  reports.forEach(rep => {
    const tr = document.createElement('tr');

    const tdWeek = document.createElement('td');
    tdWeek.className = 'fw-semibold';
    tdWeek.textContent = rep.week_number ? `Week ${rep.week_number}` : `Report #${rep.id}`;

    const tdDate = document.createElement('td');
    tdDate.className = 'small text-secondary';
    tdDate.textContent = rep.week_start_date || formatDate(rep.submitted_at || rep.created_at);

    const tdStatus = document.createElement('td');
    tdStatus.appendChild(createStatusBadge(rep.status || rep.review_status || 'Submitted'));

    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';
    const dlLink = document.createElement('a');
    dlLink.href = `/api/auth/weekly-reports/${rep.id}/download/`;
    dlLink.className = 'btn btn-sm btn-outline-primary';
    dlLink.innerHTML = '<i class="bi bi-download"></i> PDF';
    tdAction.appendChild(dlLink);

    tr.append(tdWeek, tdDate, tdStatus, tdAction);
    tbody.appendChild(tr);
  });
}

function renderMilestonesTable(milestones) {
  const tbody = document.getElementById('milestonesTableBody');
  tbody.innerHTML = '';

  if (milestones.length === 0) {
    appendEmptyRow(tbody, 4, 'No milestones assigned yet.');
    return;
  }

  milestones.forEach(ms => {
    const tr = document.createElement('tr');

    const tdTitle = document.createElement('td');
    tdTitle.className = 'fw-semibold';
    tdTitle.textContent = ms.title || ms.name || `Milestone #${ms.id}`;

    const tdDue = document.createElement('td');
    tdDue.className = 'small text-secondary';
    tdDue.textContent = ms.due_date || '--';

    const tdStatus = document.createElement('td');
    const scoreStr = ms.score != null ? ` (${ms.score}/${ms.maximum_score || 100})` : '';
    tdStatus.appendChild(createStatusBadge((ms.status || 'Open') + scoreStr));

    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';
    const statusLower = String(ms.status || '').toLowerCase();
    if (statusLower !== 'cancelled' && statusLower !== 'approved' && statusLower !== 'completed') {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-sm btn-primary';
      btn.textContent = 'Submit';
      btn.addEventListener('click', () => openMilestoneModal(ms));
      tdAction.appendChild(btn);
    } else {
      const span = document.createElement('span');
      span.className = 'small text-muted';
      span.textContent = 'Closed';
      tdAction.appendChild(span);
    }

    tr.append(tdTitle, tdDue, tdStatus, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Chart.js Integration (chartjs_data_v1 Contract) ----------
function renderStudentCharts(payload) {
  chartInstances.forEach(c => c.destroy());
  chartInstances = [];

  const charts = (payload && Array.isArray(payload.charts)) ? payload.charts : [];
  if (charts.length === 0) return;

  const grid = document.getElementById('chartsGrid');
  grid.innerHTML = '';

  const palette = ['#2563eb', '#059669', '#d97706', '#7c3aed', '#0891b2'];

  charts.forEach((chartSpec, idx) => {
    const col = document.createElement('div');
    col.className = charts.length > 1 ? 'col-12 col-lg-6' : 'col-12';

    const title = document.createElement('h4');
    title.className = 'h6 fw-semibold mb-2';
    title.textContent = chartSpec.title || `Analytics Chart ${idx + 1}`;

    const canvasWrap = document.createElement('div');
    canvasWrap.style.position = 'relative';
    canvasWrap.style.height = '260px';
    canvasWrap.style.width = '100%';

    const canvas = document.createElement('canvas');
    canvasWrap.appendChild(canvas);
    col.append(title, canvasWrap);
    grid.appendChild(col);

    if (idx === 0) {
      document.getElementById('primaryChartTitle').textContent = chartSpec.title || 'Rendered Hours & Activity Trend';
    }

    const datasets = (chartSpec.data && chartSpec.data.datasets ? chartSpec.data.datasets : []).map((ds, dIdx) => ({
      ...ds,
      backgroundColor: ds.backgroundColor || (chartSpec.type === 'doughnut' || chartSpec.type === 'pie'
        ? palette
        : 'rgba(37, 99, 235, 0.16)'),
      borderColor: ds.borderColor || palette[dIdx % palette.length],
      borderWidth: 2,
      tension: 0.3,
      fill: chartSpec.type === 'line',
    }));

    const instance = new Chart(canvas.getContext('2d'), {
      type: chartSpec.type || 'bar',
      data: {
        labels: (chartSpec.data && chartSpec.data.labels) || [],
        datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom' },
        },
      },
    });
    chartInstances.push(instance);
  });
}

// ---------- Interactive Event Handlers ----------
function bindStudentActions() {
  // Refresh button
  document.getElementById('refreshDashboardBtn').addEventListener('click', () => {
    loadAllStudentData();
    showToast('Dashboard synchronized.', 'info');
  });

  // Clock In
  document.getElementById('clockInBtn').addEventListener('click', async () => {
    const btn = document.getElementById('clockInBtn');
    btn.disabled = true;
    try {
      await apiFetch('/api/auth/attendance/clock-in/', { method: 'POST', body: {} });
      showToast('Clocked in successfully!', 'success');
      await loadAllStudentData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // Clock Out
  document.getElementById('clockOutBtn').addEventListener('click', async () => {
    if (!activeAttendanceId) return;
    const btn = document.getElementById('clockOutBtn');
    btn.disabled = true;
    try {
      await apiFetch(`/api/auth/attendance/${activeAttendanceId}/clock-out/`, { method: 'POST', body: {} });
      showToast('Clocked out! Shift recorded.', 'success');
      await loadAllStudentData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // Daily Log Form
  const dailyLogForm = document.getElementById('dailyLogForm');
  dailyLogForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm(dailyLogForm)) return;

    const btn = document.getElementById('submitDailyLogBtn');
    btn.disabled = true;
    try {
      const payload = {
        attendance_id: Number(document.getElementById('logAttendanceSelect').value),
        tasks_completed: document.getElementById('logTasksInput').value.trim(),
        activities: document.getElementById('logTasksInput').value.trim(),
        description: document.getElementById('logTasksInput').value.trim(),
        learnings: document.getElementById('logLearningsInput').value.trim(),
      };
      await apiFetch('/api/auth/daily-logs/', { method: 'POST', body: payload });
      bootstrap.Modal.getInstance(document.getElementById('dailyLogModal')).hide();
      dailyLogForm.reset();
      showToast('Daily task log submitted!', 'success');
      await loadAllStudentData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // Weekly Report PDF Form
  const weeklyReportForm = document.getElementById('weeklyReportForm');
  weeklyReportForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById('reportPdfFile');
    const file = fileInput.files[0];

    if (!file || !file.name.toLowerCase().endsWith('.pdf') || file.size > MAX_FILE_BYTES) {
      fileInput.setCustomValidity('Invalid PDF');
    } else {
      fileInput.setCustomValidity('');
    }

    if (!validateForm(weeklyReportForm)) return;

    const btn = document.getElementById('submitWeeklyReportBtn');
    btn.disabled = true;
    try {
      const formData = new FormData(weeklyReportForm);
      await apiFetch('/api/auth/weekly-reports/', { method: 'POST', body: formData });
      bootstrap.Modal.getInstance(document.getElementById('weeklyReportModal')).hide();
      weeklyReportForm.reset();
      showToast('Weekly PDF report uploaded!', 'success');
      await loadAllStudentData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // Milestone Deliverable Form
  const milestoneForm = document.getElementById('milestoneSubmitForm');
  milestoneForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById('submissionFile');
    const file = fileInput.files[0];
    if (!file || file.size > MAX_FILE_BYTES) {
      fileInput.setCustomValidity('File exceeds 10 MB');
    } else {
      fileInput.setCustomValidity('');
    }

    if (!validateForm(milestoneForm)) return;

    const milestoneId = document.getElementById('submissionMilestoneId').value;
    const btn = document.getElementById('submitMilestoneBtn');
    btn.disabled = true;
    try {
      const formData = new FormData(milestoneForm);
      await apiFetch(`/api/auth/milestones/${milestoneId}/submissions/`, { method: 'POST', body: formData });
      bootstrap.Modal.getInstance(document.getElementById('milestoneSubmitModal')).hide();
      milestoneForm.reset();
      showToast('Milestone deliverable submitted!', 'success');
      await loadAllStudentData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });
}

function openMilestoneModal(milestone) {
  document.getElementById('submissionMilestoneId').value = milestone.id;
  document.getElementById('submissionMilestoneTitle').textContent = milestone.title || milestone.name || `Milestone #${milestone.id}`;
  const modal = new bootstrap.Modal(document.getElementById('milestoneSubmitModal'));
  modal.show();
}

// ---------- Formatting Utilities ----------
function createStatusBadge(statusText) {
  const span = document.createElement('span');
  const norm = String(statusText || '').toLowerCase();
  let colorClass = 'text-bg-secondary';

  if (norm.includes('approv') || norm.includes('complet') || norm.includes('track')) {
    colorClass = 'text-bg-success';
  } else if (norm.includes('pend') || norm.includes('submit') || norm.includes('rev')) {
    colorClass = 'text-bg-warning';
  } else if (norm.includes('reject') || norm.includes('risk') || norm.includes('behind')) {
    colorClass = 'text-bg-danger';
  }

  span.className = `badge rounded-pill ${colorClass}`;
  span.textContent = formatLabel(statusText);
  return span;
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

function formatTime(isoOrTime) {
  if (!isoOrTime) return '--';
  const d = new Date(isoOrTime);
  if (Number.isNaN(d.getTime())) return String(isoOrTime);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatDate(isoStr) {
  if (!isoStr) return '--';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr);
  return d.toLocaleDateString();
}