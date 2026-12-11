/**
 * mentor_dashboard.js
 * Wires Industry Mentor portal to /api/auth/ endpoints
 */

let mentorPlacements = [];
let mentorEvaluations = [];
let mentorCharts = [];
let activeEvalSubmitMode = 'draft';

document.addEventListener('DOMContentLoaded', async () => {
  const user = await initSessionUser('industry_mentor');
  if (!user) return;

  await loadAllMentorData();
  bindMentorEvents();
});

async function loadAllMentorData() {
  try {
    const [dashRes, chartsRes, placementsRes, attendanceRes, logsRes, evalsRes] = await Promise.allSettled([
      apiFetch('/api/auth/dashboard/mentor/'),
      apiFetch('/api/auth/dashboard/charts/'),
      apiFetch('/api/auth/placements/'),
      apiFetch('/api/auth/attendance/'),
      apiFetch('/api/auth/daily-logs/'),
      apiFetch('/api/auth/workplace-evaluations/'),
    ]);

    const dash = dashRes.status === 'fulfilled' ? (dashRes.value.result || dashRes.value) : {};
    mentorPlacements = extractList(placementsRes, dash.placements || dash.assigned_placements);
    const attendanceList = extractList(attendanceRes, dash.pending_attendance || dash.attendance);
    const logsList = extractList(logsRes, dash.pending_daily_logs || dash.daily_logs);
    mentorEvaluations = extractList(evalsRes, dash.workplace_evaluations);

    updateMentorKPIs(mentorPlacements, attendanceList, logsList, mentorEvaluations);
    renderAttendanceQueue(attendanceList);
    renderLogsQueue(logsList);
    renderAssignedTraineesTable();

    if (chartsRes.status === 'fulfilled') {
      renderMentorCharts(chartsRes.value.result || chartsRes.value);
    }
  } catch (err) {
    showToast(err.message || 'Failed to load mentor dashboard.', 'danger');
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

// ---------- KPI Summary Cards ----------
function updateMentorKPIs(placements, attendanceList, logsList, evaluations) {
  const pendingAtt = attendanceList.filter(a => isPendingStatus(a.status || a.review_status) && a.clock_out);
  const pendingLogs = logsList.filter(l => isPendingStatus(l.status || l.review_status));
  const submittedEvals = evaluations.filter(e => String(e.status || '').toLowerCase() === 'submitted');

  document.getElementById('kpiAssignedTrainees').textContent = placements.length;
  document.getElementById('kpiPendingAttendance').textContent = pendingAtt.length;
  document.getElementById('kpiPendingLogs').textContent = pendingLogs.length;
  document.getElementById('tabAttendanceBadge').textContent = pendingAtt.length;
  document.getElementById('tabLogsBadge').textContent = pendingLogs.length;

  document.getElementById('kpiEvaluationsCount').textContent = submittedEvals.length;
  document.getElementById('kpiEvaluationsSubtext').textContent = `${submittedEvals.length} of ${placements.length} submitted`;
}

// ---------- Queue 1: Attendance Verification ----------
function renderAttendanceQueue(attendanceList) {
  const tbody = document.getElementById('mentorAttendanceBody');
  tbody.innerHTML = '';

  if (attendanceList.length === 0) {
    appendEmptyRow(tbody, 6, 'No trainee attendance records found.');
    return;
  }

  attendanceList.forEach(item => {
    const tr = document.createElement('tr');
    const traineeName = item.student_name || (item.student && item.student.full_name) || `Placement #${item.placement_id || item.id}`;
    const statusText = item.review_status || item.status || (item.clock_out ? 'Pending' : 'In Progress');

    const tdStudent = document.createElement('td');
    tdStudent.className = 'fw-semibold';
    tdStudent.textContent = traineeName;

    const tdDate = document.createElement('td');
    tdDate.textContent = item.date || item.attendance_date || '--';

    const tdTime = document.createElement('td');
    tdTime.className = 'small text-secondary';
    tdTime.textContent = item.clock_in
      ? `${formatTime(item.clock_in)} – ${item.clock_out ? formatTime(item.clock_out) : 'Active'}`
      : '--';

    const tdHours = document.createElement('td');
    const hrs = item.rendered_hours ?? item.hours;
    tdHours.textContent = hrs != null ? `${Number(hrs).toFixed(2)} hrs` : '--';

    const tdStatus = document.createElement('td');
    tdStatus.appendChild(createStatusBadge(statusText));

    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';

    if (item.clock_out && isPendingStatus(statusText)) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-sm btn-primary';
      btn.textContent = 'Review';
      btn.addEventListener('click', () => openReviewModal('attendance', item.id, traineeName, `${tdDate.textContent} (${tdTime.textContent})`));
      tdAction.appendChild(btn);
    } else {
      const span = document.createElement('span');
      span.className = 'small text-muted';
      span.textContent = item.clock_out ? 'Reviewed' : 'Shift Open';
      tdAction.appendChild(span);
    }

    tr.append(tdStudent, tdDate, tdTime, tdHours, tdStatus, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Queue 2: Daily Task Logs ----------
function renderLogsQueue(logsList) {
  const tbody = document.getElementById('mentorLogsBody');
  tbody.innerHTML = '';

  if (logsList.length === 0) {
    appendEmptyRow(tbody, 5, 'No daily task logs submitted yet.');
    return;
  }

  logsList.forEach(log => {
    const tr = document.createElement('tr');
    const traineeName = log.student_name || (log.student && log.student.full_name) || `Log #${log.id}`;
    const taskSummary = log.tasks_completed || log.activities || log.description || 'No description';
    const statusText = log.review_status || log.status || 'Pending';

    const tdStudent = document.createElement('td');
    tdStudent.className = 'fw-semibold';
    tdStudent.textContent = traineeName;

    const tdDate = document.createElement('td');
    tdDate.className = 'small text-secondary';
    tdDate.textContent = log.date || log.log_date || '--';

    const tdTask = document.createElement('td');
    tdTask.className = 'small';
    tdTask.style.maxWidth = '380px';
    tdTask.textContent = taskSummary;

    const tdStatus = document.createElement('td');
    tdStatus.appendChild(createStatusBadge(statusText));

    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';

    if (isPendingStatus(statusText)) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-sm btn-primary';
      btn.textContent = 'Review Log';
      btn.addEventListener('click', () => openReviewModal('daily-log', log.id, traineeName, taskSummary));
      tdAction.appendChild(btn);
    } else {
      const span = document.createElement('span');
      span.className = 'small text-muted';
      span.textContent = 'Reviewed';
      tdAction.appendChild(span);
    }

    tr.append(tdStudent, tdDate, tdTask, tdStatus, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Assigned Trainees & Workplace Evaluation Table ----------
function renderAssignedTraineesTable() {
  const tbody = document.getElementById('mentorPlacementsBody');
  const query = document.getElementById('mentorTraineeSearch').value.trim().toLowerCase();
  const riskFilter = document.getElementById('mentorRiskFilter').value;
  tbody.innerHTML = '';

  const filtered = mentorPlacements.filter(pl => {
    const name = String(pl.student_name || (pl.student && pl.student.full_name) || '').toLowerCase();
    const risk = String(pl.risk_status || (pl.risk && pl.risk.status) || 'on_track').toLowerCase().replace(/\s+/g, '_');
    const matchesSearch = !query || name.includes(query);
    const matchesRisk = riskFilter === 'all' || risk.includes(riskFilter);
    return matchesSearch && matchesRisk;
  });

  if (filtered.length === 0) {
    appendEmptyRow(tbody, 5, 'No matching student placements found.');
    return;
  }

  filtered.forEach(pl => {
    const tr = document.createElement('tr');
    const traineeName = pl.student_name || (pl.student && pl.student.full_name) || `Trainee #${pl.id}`;
    const approved = Number(pl.approved_hours ?? pl.rendered_hours ?? 0);
    const required = Number(pl.required_hours ?? 0);
    const pct = required > 0 ? Math.min(100, Math.round((approved / required) * 100)) : 0;

    // Match existing workplace evaluation for this placement
    const existingEval = mentorEvaluations.find(e => (e.placement_id || (e.placement && e.placement.id)) === pl.id);
    const evalStatus = existingEval ? (existingEval.status || 'Draft') : 'Not Started';

    // Col 1: Student Name
    const tdName = document.createElement('td');
    tdName.className = 'fw-semibold';
    tdName.textContent = traineeName;

    // Col 2: Hours Progress Bar
    const tdProgress = document.createElement('td');
    tdProgress.style.minWidth = '180px';
    const labelDiv = document.createElement('div');
    labelDiv.className = 'small text-secondary mb-1';
    labelDiv.textContent = `${approved.toFixed(1)} / ${required} hrs (${pct}%)`;

    const progWrap = document.createElement('div');
    progWrap.className = 'progress';
    progWrap.style.height = '7px';
    const progBar = document.createElement('div');
    progBar.className = 'progress-bar bg-primary';
    progBar.style.width = `${pct}%`;
    progWrap.appendChild(progBar);
    tdProgress.append(labelDiv, progWrap);

    // Col 3: Risk Standing
    const tdRisk = document.createElement('td');
    const riskText = pl.risk_status || (pl.risk && pl.risk.status) || 'On Track';
    tdRisk.appendChild(createStatusBadge(riskText));

    // Col 4: Evaluation Status
    const tdEvalStatus = document.createElement('td');
    tdEvalStatus.appendChild(createStatusBadge(evalStatus));

    // Col 5: Action Button
    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';
    const isSubmitted = String(evalStatus).toLowerCase() === 'submitted';

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = isSubmitted ? 'btn btn-sm btn-outline-secondary' : 'btn btn-sm btn-primary';
    btn.textContent = isSubmitted ? 'View Submitted' : (existingEval ? 'Continue Draft' : 'Evaluate Trainee');
    btn.addEventListener('click', () => openWorkplaceEvalModal(pl, existingEval, isSubmitted));
    tdAction.appendChild(btn);

    tr.append(tdName, tdProgress, tdRisk, tdEvalStatus, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Chart.js Integration ----------
function renderMentorCharts(payload) {
  mentorCharts.forEach(c => c.destroy());
  mentorCharts = [];

  const charts = (payload && Array.isArray(payload.charts)) ? payload.charts : [];
  if (charts.length === 0) return;

  const grid = document.getElementById('mentorChartsGrid');
  grid.innerHTML = '';
  const palette = ['#2563eb', '#059669', '#d97706', '#dc2626', '#7c3aed'];

  charts.forEach((spec, idx) => {
    const col = document.createElement('div');
    col.className = charts.length > 1 ? 'col-12 col-lg-6' : 'col-12';

    const title = document.createElement('h3');
    title.className = 'h6 fw-semibold mb-2';
    title.textContent = spec.title || `Mentor Chart ${idx + 1}`;

    const wrap = document.createElement('div');
    wrap.style.position = 'relative';
    wrap.style.height = '250px';
    wrap.style.width = '100%';

    const canvas = document.createElement('canvas');
    wrap.appendChild(canvas);
    col.append(title, wrap);
    grid.appendChild(col);

    if (idx === 0) {
      document.getElementById('mentorPrimaryChartTitle').textContent = spec.title || 'Trainee Hours & Risk Overview';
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
    mentorCharts.push(instance);
  });
}

// ---------- Modals & Async Submissions ----------
function openReviewModal(recordType, recordId, title, summary) {
  document.getElementById('reviewRecordType').value = recordType;
  document.getElementById('reviewRecordId').value = recordId;
  document.getElementById('mentorReviewModalLabel').textContent =
    recordType === 'attendance' ? 'Verify Attendance Shift' : 'Review Daily Task Log';
  document.getElementById('reviewRecordSummaryTitle').textContent = title;
  document.getElementById('reviewRecordSummaryBody').textContent = summary;
  document.getElementById('reviewDecisionSelect').value = 'approved';
  document.getElementById('reviewRemarksInput').value = '';

  new bootstrap.Modal(document.getElementById('mentorReviewModal')).show();
}

function openWorkplaceEvalModal(placement, existingEval, readOnly) {
  const traineeName = placement.student_name || (placement.student && placement.student.full_name) || `Trainee #${placement.id}`;
  document.getElementById('evalPlacementId').value = placement.id;
  document.getElementById('evalRecordId').value = existingEval ? existingEval.id : '';
  document.getElementById('evalTraineeName').textContent = traineeName;

  const form = document.getElementById('workplaceEvalForm');
  form.classList.remove('was-validated');

  document.getElementById('evalAttendancePunctuality').value = existingEval?.attendance_score ?? '';
  document.getElementById('evalTechnicalCompetence').value = existingEval?.technical_score ?? '';
  document.getElementById('evalWorkEthic').value = existingEval?.professionalism_score ?? '';
  document.getElementById('evalCommunication').value = existingEval?.communication_score ?? '';
  document.getElementById('evalOverallFeedback').value = existingEval?.feedback ?? existingEval?.comments ?? '';

  // Toggle read-only mode if already submitted
  form.querySelectorAll('input, textarea').forEach(el => {
    el.disabled = readOnly;
  });
  document.getElementById('saveEvalDraftBtn').classList.toggle('d-none', readOnly);
  document.getElementById('submitEvalFinalBtn').classList.toggle('d-none', readOnly);

  new bootstrap.Modal(document.getElementById('workplaceEvalModal')).show();
}

function bindMentorEvents() {
  document.getElementById('refreshMentorBtn').addEventListener('click', () => {
    loadAllMentorData();
    showToast('Mentor data refreshed.', 'info');
  });

  document.getElementById('mentorTraineeSearch').addEventListener('input', debounce(renderAssignedTraineesTable, 250));
  document.getElementById('mentorRiskFilter').addEventListener('change', renderAssignedTraineesTable);

  // Track which submit button was clicked on Workplace Evaluation modal
  document.getElementById('saveEvalDraftBtn').addEventListener('click', () => {
    activeEvalSubmitMode = 'draft';
  });
  document.getElementById('submitEvalFinalBtn').addEventListener('click', () => {
    activeEvalSubmitMode = 'submit';
  });

  // Submit Attendance or Daily Log Decision
  const reviewForm = document.getElementById('mentorReviewForm');
  reviewForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const decision = document.getElementById('reviewDecisionSelect').value;
    const remarksInput = document.getElementById('reviewRemarksInput');

    if (decision === 'rejected' && !remarksInput.value.trim()) {
      remarksInput.setCustomValidity('Remarks required when rejecting');
    } else {
      remarksInput.setCustomValidity('');
    }

    if (!validateForm(reviewForm)) return;

    const recordType = document.getElementById('reviewRecordType').value;
    const recordId = document.getElementById('reviewRecordId').value;
    const endpoint = recordType === 'attendance'
      ? `/api/auth/attendance/${recordId}/review/`
      : `/api/auth/daily-logs/${recordId}/review/`;

    const btn = document.getElementById('submitMentorReviewBtn');
    btn.disabled = true;
    try {
      await apiFetch(endpoint, {
        method: 'POST',
        body: {
          decision,
          status: decision,
          remarks: remarksInput.value.trim(),
          feedback: remarksInput.value.trim(),
        },
      });
      bootstrap.Modal.getInstance(document.getElementById('mentorReviewModal')).hide();
      showToast('Review decision saved!', 'success');
      await loadAllMentorData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // Save Draft or Submit Workplace Evaluation
  const evalForm = document.getElementById('workplaceEvalForm');
  evalForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm(evalForm)) return;

    const placementId = document.getElementById('evalPlacementId').value;
    let evalId = document.getElementById('evalRecordId').value;

    const payload = {
      attendance_score: Number(document.getElementById('evalAttendancePunctuality').value),
      technical_score: Number(document.getElementById('evalTechnicalCompetence').value),
      professionalism_score: Number(document.getElementById('evalWorkEthic').value),
      communication_score: Number(document.getElementById('evalCommunication').value),
      feedback: document.getElementById('evalOverallFeedback').value.trim(),
      comments: document.getElementById('evalOverallFeedback').value.trim(),
    };

    const draftBtn = document.getElementById('saveEvalDraftBtn');
    const submitBtn = document.getElementById('submitEvalFinalBtn');
    draftBtn.disabled = true;
    submitBtn.disabled = true;

    try {
      // 1. Create or update draft
      if (!evalId) {
        const createRes = await apiFetch(`/api/auth/placements/${placementId}/workplace-evaluations/`, {
          method: 'POST',
          body: payload,
        });
        const created = createRes.result || createRes;
        evalId = created.id;
      } else {
        await apiFetch(`/api/auth/workplace-evaluations/${evalId}/`, {
          method: 'PATCH',
          body: payload,
        });
      }

      // 2. If user clicked "Submit Final Evaluation", trigger submit endpoint
      if (activeEvalSubmitMode === 'submit' && evalId) {
        await apiFetch(`/api/auth/workplace-evaluations/${evalId}/submit/`, {
          method: 'POST',
          body: {},
        });
        showToast('Workplace evaluation submitted!', 'success');
      } else {
        showToast('Workplace evaluation draft saved.', 'success');
      }

      bootstrap.Modal.getInstance(document.getElementById('workplaceEvalModal')).hide();
      await loadAllMentorData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      draftBtn.disabled = false;
      submitBtn.disabled = false;
    }
  });
}

// ---------- Helpers ----------
function isPendingStatus(status) {
  const norm = String(status || '').toLowerCase();
  return norm.includes('pend') || norm.includes('submit') || norm === '';
}

function createStatusBadge(statusText) {
  const span = document.createElement('span');
  const norm = String(statusText || '').toLowerCase();
  let cls = 'text-bg-secondary';

  if (norm.includes('approv') || norm.includes('submit') || norm.includes('track')) {
    cls = 'text-bg-success';
  } else if (norm.includes('pend') || norm.includes('draft')) {
    cls = 'text-bg-warning';
  } else if (norm.includes('reject') || norm.includes('risk') || norm.includes('behind')) {
    cls = 'text-bg-danger';
  }

  span.className = `badge rounded-pill ${cls}`;
  span.textContent = String(statusText || '').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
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

function formatTime(isoOrTime) {
  if (!isoOrTime) return '--';
  const d = new Date(isoOrTime);
  if (Number.isNaN(d.getTime())) return String(isoOrTime);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}