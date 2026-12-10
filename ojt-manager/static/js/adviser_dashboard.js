/**
 * adviser_dashboard.js
 * Wires Faculty Adviser portal to /api/auth/ endpoints
 */

let adviserPlacements = [];
let adviserWorkplaceEvals = [];
let adviserAcademicEvals = [];
let adviserCharts = [];
let acadSubmitMode = 'draft';

document.addEventListener('DOMContentLoaded', async () => {
  const user = await initSessionUser('faculty_adviser');
  if (!user) return;

  await loadAllAdviserData();
  bindAdviserEvents();
});

async function loadAllAdviserData() {
  try {
    const [
      dashRes,
      chartsRes,
      placementsRes,
      reportsRes,
      milestonesRes,
      submissionsRes,
      workplaceEvalsRes,
      academicEvalsRes,
    ] = await Promise.allSettled([
      apiFetch('/api/auth/dashboard/adviser/'),
      apiFetch('/api/auth/dashboard/charts/'),
      apiFetch('/api/auth/placements/'),
      apiFetch('/api/auth/weekly-reports/'),
      apiFetch('/api/auth/milestones/'),
      apiFetch('/api/auth/milestone-submissions/'),
      apiFetch('/api/auth/workplace-evaluations/'),
      apiFetch('/api/auth/academic-evaluations/'),
    ]);

    const dash = dashRes.status === 'fulfilled' ? (dashRes.value.result || dashRes.value) : {};
    adviserPlacements = extractList(placementsRes, dash.placements || dash.advised_placements);
    const reportsList = extractList(reportsRes, dash.weekly_reports || dash.pending_weekly_reports);
    const milestonesList = extractList(milestonesRes, dash.milestones);
    const submissionsList = extractList(submissionsRes, dash.milestone_submissions || dash.pending_submissions);
    adviserWorkplaceEvals = extractList(workplaceEvalsRes, dash.workplace_evaluations);
    adviserAcademicEvals = extractList(academicEvalsRes, dash.academic_evaluations);

    updateAdviserKPIs(adviserPlacements, reportsList, submissionsList);
    populatePlacementDropdown(adviserPlacements);
    renderAdviseesTable();
    renderAdviserReportsTable(reportsList);
    renderAdviserSubmissionsTable(submissionsList);
    renderAdviserMilestonesTable(milestonesList);

    if (chartsRes.status === 'fulfilled') {
      renderAdviserCharts(chartsRes.value.result || chartsRes.value);
    }
  } catch (err) {
    showToast(err.message || 'Failed to load adviser dashboard.', 'danger');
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
function updateAdviserKPIs(placements, reports, submissions) {
  const atRiskCount = placements.filter(pl => {
    const r = String(pl.risk_status || (pl.risk && pl.risk.status) || '').toLowerCase();
    return r.includes('risk') || r.includes('behind');
  }).length;

  const pendingReports = reports.filter(r => isPendingStatus(r.status || r.review_status)).length;
  const pendingSubs = submissions.filter(s => isPendingStatus(s.status || s.grading_status)).length;

  document.getElementById('kpiTotalAdvisees').textContent = placements.length;
  document.getElementById('kpiAtRiskCount').textContent = atRiskCount;
  document.getElementById('kpiPendingReports').textContent = pendingReports;
  document.getElementById('kpiPendingSubmissions').textContent = pendingSubs;

  document.getElementById('advReportsBadge').textContent = pendingReports;
  document.getElementById('advSubmissionsBadge').textContent = pendingSubs;
}

function populatePlacementDropdown(placements) {
  const select = document.getElementById('milestonePlacementSelect');
  select.innerHTML = '<option value="">Select student placement...</option>';
  placements.forEach(pl => {
    const opt = document.createElement('option');
    opt.value = pl.id;
    const name = pl.student_name || (pl.student && pl.student.full_name) || `Placement #${pl.id}`;
    const org = pl.organization_name || pl.company_name || '';
    opt.textContent = org ? `${name} (${org})` : name;
    select.appendChild(opt);
  });
}

// ---------- AJAX Risk Monitor & Grade Release Table ----------
function renderAdviseesTable() {
  const tbody = document.getElementById('adviserPlacementsBody');
  const query = document.getElementById('adviserSearchInput').value.trim().toLowerCase();
  const riskFilter = document.getElementById('adviserRiskFilter').value;
  tbody.innerHTML = '';

  const filtered = adviserPlacements.filter(pl => {
    const studentName = String(pl.student_name || (pl.student && pl.student.full_name) || '').toLowerCase();
    const orgName = String(pl.organization_name || pl.company_name || '').toLowerCase();
    const riskRaw = String(pl.risk_status || (pl.risk && pl.risk.status) || 'on_track').toLowerCase().replace(/\s+/g, '_');

    const matchesSearch = !query || studentName.includes(query) || orgName.includes(query);
    const matchesRisk = riskFilter === 'all' || riskRaw.includes(riskFilter);
    return matchesSearch && matchesRisk;
  });

  if (filtered.length === 0) {
    appendEmptyRow(tbody, 7, 'No matching advisee placements found.');
    return;
  }

  filtered.forEach(pl => {
    const tr = document.createElement('tr');
    const studentName = pl.student_name || (pl.student && pl.student.full_name) || `Student #${pl.id}`;
    const orgName = pl.organization_name || pl.company_name || 'Host Organization';
    const approved = Number(pl.approved_hours ?? pl.rendered_hours ?? 0);
    const required = Number(pl.required_hours ?? 0);
    const pct = required > 0 ? Math.min(100, Math.round((approved / required) * 100)) : 0;

    const mentorEval = adviserWorkplaceEvals.find(e => (e.placement_id || (e.placement && e.placement.id)) === pl.id);
    const acadEval = adviserAcademicEvals.find(e => (e.placement_id || (e.placement && e.placement.id)) === pl.id);

    // Col 1: Student
    const tdStudent = document.createElement('td');
    tdStudent.className = 'fw-semibold';
    tdStudent.textContent = studentName;

    // Col 2: Org
    const tdOrg = document.createElement('td');
    tdOrg.className = 'small text-secondary';
    tdOrg.textContent = orgName;

    // Col 3: Progress
    const tdProgress = document.createElement('td');
    tdProgress.style.minWidth = '165px';
    const label = document.createElement('div');
    label.className = 'small text-secondary mb-1';
    label.textContent = `${approved.toFixed(1)} / ${required} hrs (${pct}%)`;
    const barWrap = document.createElement('div');
    barWrap.className = 'progress';
    barWrap.style.height = '7px';
    const bar = document.createElement('div');
    bar.className = 'progress-bar bg-primary';
    bar.style.width = `${pct}%`;
    barWrap.appendChild(bar);
    tdProgress.append(label, barWrap);

    // Col 4: Risk
    const tdRisk = document.createElement('td');
    tdRisk.appendChild(createStatusBadge(pl.risk_status || (pl.risk && pl.risk.status) || 'On Track'));

    // Col 5: Mentor Eval
    const tdMentorEval = document.createElement('td');
    tdMentorEval.appendChild(createStatusBadge(mentorEval ? (mentorEval.status || 'Submitted') : 'Pending Mentor'));

    // Col 6: Academic Grade
    const tdAcad = document.createElement('td');
    if (acadEval && String(acadEval.status || '').toLowerCase() === 'released') {
      tdAcad.appendChild(createStatusBadge(`Released: ${acadEval.final_grade ?? 'Graded'}`));
    } else {
      tdAcad.appendChild(createStatusBadge(acadEval ? 'Draft Saved' : 'Not Graded'));
    }

    // Col 7: Action
    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';
    const isReleased = acadEval && String(acadEval.status || '').toLowerCase() === 'released';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = isReleased ? 'btn btn-sm btn-outline-secondary' : 'btn btn-sm btn-primary';
    btn.textContent = isReleased ? 'View Grade' : 'Evaluate / Release';
    btn.addEventListener('click', () => openAcademicEvalModal(pl, acadEval, isReleased));
    tdAction.appendChild(btn);

    tr.append(tdStudent, tdOrg, tdProgress, tdRisk, tdMentorEval, tdAcad, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Weekly Reports Table ----------
function renderAdviserReportsTable(reports) {
  const tbody = document.getElementById('adviserReportsBody');
  tbody.innerHTML = '';

  if (reports.length === 0) {
    appendEmptyRow(tbody, 5, 'No weekly PDF reports submitted by advisees yet.');
    return;
  }

  reports.forEach(rep => {
    const tr = document.createElement('tr');
    const studentName = rep.student_name || (rep.student && rep.student.full_name) || `Student #${rep.id}`;
    const weekLabel = rep.week_number ? `Week ${rep.week_number}` : `Report #${rep.id}`;
    const statusText = rep.review_status || rep.status || 'Submitted';

    const tdStudent = document.createElement('td');
    tdStudent.className = 'fw-semibold';
    tdStudent.textContent = studentName;

    const tdWeek = document.createElement('td');
    tdWeek.textContent = weekLabel;

    const tdSummary = document.createElement('td');
    tdSummary.className = 'small text-secondary';
    tdSummary.style.maxWidth = '320px';
    tdSummary.textContent = rep.summary || 'Weekly accomplishment PDF';

    const tdStatus = document.createElement('td');
    tdStatus.appendChild(createStatusBadge(statusText));

    const tdActions = document.createElement('td');
    tdActions.className = 'text-end d-flex justify-content-end gap-2';

    const dlLink = document.createElement('a');
    dlLink.href = `/api/auth/weekly-reports/${rep.id}/download/`;
    dlLink.className = 'btn btn-sm btn-outline-secondary';
    dlLink.innerHTML = '<i class="bi bi-download"></i> PDF';
    tdActions.appendChild(dlLink);

    if (isPendingStatus(statusText)) {
      const revBtn = document.createElement('button');
      revBtn.type = 'button';
      revBtn.className = 'btn btn-sm btn-primary';
      revBtn.textContent = 'Review';
      revBtn.addEventListener('click', () => {
        document.getElementById('reviewReportId').value = rep.id;
        document.getElementById('reviewReportTitle').textContent = `${studentName} — ${weekLabel}`;
        document.getElementById('reviewReportSummary').textContent = rep.summary || 'No text summary provided.';
        document.getElementById('reportReviewDecision').value = 'approved';
        document.getElementById('reportReviewRemarks').value = '';
        new bootstrap.Modal(document.getElementById('weeklyReportReviewModal')).show();
      });
      tdActions.appendChild(revBtn);
    }

    tr.append(tdStudent, tdWeek, tdSummary, tdStatus, tdActions);
    tbody.appendChild(tr);
  });
}

// ---------- Milestone Submissions Table ----------
function renderAdviserSubmissionsTable(submissions) {
  const tbody = document.getElementById('adviserSubmissionsBody');
  tbody.innerHTML = '';

  if (submissions.length === 0) {
    appendEmptyRow(tbody, 5, 'No milestone submissions to grade yet.');
    return;
  }

  submissions.forEach(sub => {
    const tr = document.createElement('tr');
    const studentName = sub.student_name || (sub.student && sub.student.full_name) || `Student #${sub.id}`;
    const milestoneTitle = sub.milestone_title || (sub.milestone && sub.milestone.title) || `Milestone #${sub.milestone_id || sub.id}`;
    const statusText = sub.status || sub.grading_status || 'Submitted';

    const tdStudent = document.createElement('td');
    tdStudent.className = 'fw-semibold';
    tdStudent.textContent = studentName;

    const tdMs = document.createElement('td');
    tdMs.textContent = milestoneTitle;

    const tdAttempt = document.createElement('td');
    tdAttempt.className = 'small text-secondary';
    tdAttempt.textContent = `Attempt #${sub.attempt_number || 1}`;

    const tdStatus = document.createElement('td');
    const scoreText = sub.score != null ? ` (${sub.score}/${sub.maximum_score || 100})` : '';
    tdStatus.appendChild(createStatusBadge(statusText + scoreText));

    const tdActions = document.createElement('td');
    tdActions.className = 'text-end d-flex justify-content-end gap-2';

    const dlLink = document.createElement('a');
    dlLink.href = `/api/auth/milestone-submissions/${sub.id}/download/`;
    dlLink.className = 'btn btn-sm btn-outline-secondary';
    dlLink.innerHTML = '<i class="bi bi-download"></i> File';
    tdActions.appendChild(dlLink);

    if (isPendingStatus(statusText)) {
      const gradeBtn = document.createElement('button');
      gradeBtn.type = 'button';
      gradeBtn.className = 'btn btn-sm btn-primary';
      gradeBtn.textContent = 'Grade';
      gradeBtn.addEventListener('click', () => {
        document.getElementById('gradeSubmissionId').value = sub.id;
        document.getElementById('gradeSubmissionTitle').textContent = `${studentName} — ${milestoneTitle}`;
        document.getElementById('gradeScoreInput').max = sub.maximum_score || 100;
        document.getElementById('gradeScoreInput').value = sub.score ?? '';
        document.getElementById('gradeFeedbackInput').value = '';
        new bootstrap.Modal(document.getElementById('milestoneGradeModal')).show();
      });
      tdActions.appendChild(gradeBtn);
    }

    tr.append(tdStudent, tdMs, tdAttempt, tdStatus, tdActions);
    tbody.appendChild(tr);
  });
}

// ---------- Active Milestones Table ----------
function renderAdviserMilestonesTable(milestones) {
  const tbody = document.getElementById('adviserMilestonesBody');
  tbody.innerHTML = '';

  if (milestones.length === 0) {
    appendEmptyRow(tbody, 5, 'No milestones created yet. Click "+ New Milestone" to assign one.');
    return;
  }

  milestones.forEach(ms => {
    const tr = document.createElement('tr');
    const statusText = ms.status || 'Open';

    const tdTitle = document.createElement('td');
    tdTitle.className = 'fw-semibold';
    tdTitle.textContent = ms.title || `Milestone #${ms.id}`;

    const tdScope = document.createElement('td');
    tdScope.className = 'small text-secondary';
    tdScope.textContent = ms.student_name || (ms.placement_id ? `Placement #${ms.placement_id}` : 'Assigned Placement');

    const tdDue = document.createElement('td');
    tdDue.className = 'small';
    tdDue.textContent = ms.due_date || '--';

    const tdStatus = document.createElement('td');
    tdStatus.appendChild(createStatusBadge(statusText));

    const tdAction = document.createElement('td');
    tdAction.className = 'text-end';
    if (String(statusText).toLowerCase() === 'open' || String(statusText).toLowerCase() === 'active') {
      const cancelBtn = document.createElement('button');
      cancelBtn.type = 'button';
      cancelBtn.className = 'btn btn-sm btn-outline-danger';
      cancelBtn.textContent = 'Cancel';
      cancelBtn.addEventListener('click', async () => {
        cancelBtn.disabled = true;
        try {
          await apiFetch(`/api/auth/milestones/${ms.id}/cancel/`, { method: 'POST', body: {} });
          showToast('Milestone cancelled.', 'info');
          await loadAllAdviserData();
        } catch (err) {
          showToast(err.message, 'danger');
          cancelBtn.disabled = false;
        }
      });
      tdAction.appendChild(cancelBtn);
    } else {
      const span = document.createElement('span');
      span.className = 'small text-muted';
      span.textContent = '--';
      tdAction.appendChild(span);
    }

    tr.append(tdTitle, tdScope, tdDue, tdStatus, tdAction);
    tbody.appendChild(tr);
  });
}

// ---------- Chart.js Integration ----------
function renderAdviserCharts(payload) {
  adviserCharts.forEach(c => c.destroy());
  adviserCharts = [];

  const charts = (payload && Array.isArray(payload.charts)) ? payload.charts : [];
  if (charts.length === 0) return;

  const grid = document.getElementById('adviserChartsGrid');
  grid.innerHTML = '';
  const palette = ['#2563eb', '#059669', '#d97706', '#dc2626', '#7c3aed'];

  charts.forEach((spec, idx) => {
    const col = document.createElement('div');
    col.className = charts.length > 1 ? 'col-12 col-lg-6' : 'col-12';

    const title = document.createElement('h3');
    title.className = 'h6 fw-semibold mb-2';
    title.textContent = spec.title || `Adviser Chart ${idx + 1}`;

    const wrap = document.createElement('div');
    wrap.style.position = 'relative';
    wrap.style.height = '250px';
    wrap.style.width = '100%';

    const canvas = document.createElement('canvas');
    wrap.appendChild(canvas);
    col.append(title, wrap);
    grid.appendChild(col);

    if (idx === 0) {
      document.getElementById('adviserPrimaryChartTitle').textContent = spec.title || 'Cohort Risk & Release Readiness Analytics';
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
    adviserCharts.push(instance);
  });
}

// ---------- Academic Evaluation & Release Modal ----------
function openAcademicEvalModal(placement, existingEval, readOnly) {
  const studentName = placement.student_name || (placement.student && placement.student.full_name) || `Student #${placement.id}`;
  document.getElementById('acadEvalPlacementId').value = placement.id;
  document.getElementById('acadEvalRecordId').value = existingEval ? existingEval.id : '';
  document.getElementById('acadEvalStudentName').textContent = studentName;
  document.getElementById('acadEvalStatusBadge').textContent = existingEval ? (existingEval.status || 'Draft') : 'New Draft';

  const blockersBox = document.getElementById('acadReleaseBlockersBox');
  const blockersList = document.getElementById('acadReleaseBlockersList');
  blockersList.innerHTML = '';

  const blockers = placement.release_blockers || (existingEval && existingEval.release_blockers) || [];
  if (Array.isArray(blockers) && blockers.length > 0 && !readOnly) {
    blockers.forEach(b => {
      const li = document.createElement('li');
      li.textContent = typeof b === 'string' ? b : (b.message || b.detail || JSON.stringify(b));
      blockersList.appendChild(li);
    });
    blockersBox.classList.remove('d-none');
  } else {
    blockersBox.classList.add('d-none');
  }

  const form = document.getElementById('academicEvalForm');
  form.classList.remove('was-validated');
  document.getElementById('acadReportQualityScore').value = existingEval?.report_quality_score ?? '';
  document.getElementById('acadMilestoneScore').value = existingEval?.milestone_score ?? '';
  document.getElementById('acadFinalGradeInput').value = existingEval?.final_grade ?? '';
  document.getElementById('acadFeedbackInput').value = existingEval?.feedback ?? existingEval?.remarks ?? '';

  form.querySelectorAll('input, textarea').forEach(el => {
    el.disabled = readOnly;
  });
  document.getElementById('saveAcadDraftBtn').classList.toggle('d-none', readOnly);
  document.getElementById('releaseAcadGradeBtn').classList.toggle('d-none', readOnly);

  new bootstrap.Modal(document.getElementById('academicEvalModal')).show();
}

// ---------- Bind All Form & Filter Handlers ----------
function bindAdviserEvents() {
  document.getElementById('refreshAdviserBtn').addEventListener('click', () => {
    loadAllAdviserData();
    showToast('Adviser workspace synchronized.', 'info');
  });

  document.getElementById('adviserSearchInput').addEventListener('input', debounce(renderAdviseesTable, 250));
  document.getElementById('adviserRiskFilter').addEventListener('change', renderAdviseesTable);

  // 1. Weekly Report Review Form
  const reportForm = document.getElementById('weeklyReportReviewForm');
  reportForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const decision = document.getElementById('reportReviewDecision').value;
    const remarksEl = document.getElementById('reportReviewRemarks');

    if (decision === 'revision_requested' && !remarksEl.value.trim()) {
      remarksEl.setCustomValidity('Remarks required for revision');
    } else {
      remarksEl.setCustomValidity('');
    }

    if (!validateForm(reportForm)) return;

    const reportId = document.getElementById('reviewReportId').value;
    const btn = document.getElementById('submitReportReviewBtn');
    btn.disabled = true;
    try {
      await apiFetch(`/api/auth/weekly-reports/${reportId}/review/`, {
        method: 'POST',
        body: {
          decision,
          status: decision,
          remarks: remarksEl.value.trim(),
          feedback: remarksEl.value.trim(),
        },
      });
      bootstrap.Modal.getInstance(document.getElementById('weeklyReportReviewModal')).hide();
      showToast('Weekly report decision recorded!', 'success');
      await loadAllAdviserData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // 2. Create Milestone Form
  const createMsForm = document.getElementById('createMilestoneForm');
  createMsForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm(createMsForm)) return;

    const btn = document.getElementById('submitCreateMilestoneBtn');
    btn.disabled = true;
    try {
      await apiFetch('/api/auth/milestones/', {
        method: 'POST',
        body: {
          placement_id: Number(document.getElementById('milestonePlacementSelect').value),
          title: document.getElementById('milestoneTitleInput').value.trim(),
          due_date: document.getElementById('milestoneDueDateInput').value,
          maximum_score: Number(document.getElementById('milestoneMaxScoreInput').value),
          description: document.getElementById('milestoneDescInput').value.trim(),
        },
      });
      bootstrap.Modal.getInstance(document.getElementById('createMilestoneModal')).hide();
      createMsForm.reset();
      showToast('Milestone created and assigned!', 'success');
      await loadAllAdviserData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // 3. Grade Milestone Submission Form
  const gradeForm = document.getElementById('milestoneGradeForm');
  gradeForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm(gradeForm)) return;

    const subId = document.getElementById('gradeSubmissionId').value;
    const btn = document.getElementById('submitGradeBtn');
    btn.disabled = true;
    try {
      const decision = document.getElementById('gradeDecisionSelect').value;
      await apiFetch(`/api/auth/milestone-submissions/${subId}/grade/`, {
        method: 'POST',
        body: {
          decision,
          status: decision,
          score: Number(document.getElementById('gradeScoreInput').value),
          feedback: document.getElementById('gradeFeedbackInput').value.trim(),
        },
      });
      bootstrap.Modal.getInstance(document.getElementById('milestoneGradeModal')).hide();
      showToast('Milestone submission graded!', 'success');
      await loadAllAdviserData();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      btn.disabled = false;
    }
  });

  // 4. Academic Evaluation Save / Release
  document.getElementById('saveAcadDraftBtn').addEventListener('click', () => {
    acadSubmitMode = 'draft';
  });
  document.getElementById('releaseAcadGradeBtn').addEventListener('click', () => {
    acadSubmitMode = 'release';
  });

  const acadForm = document.getElementById('academicEvalForm');
  acadForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm(acadForm)) return;

    const placementId = document.getElementById('acadEvalPlacementId').value;
    let evalId = document.getElementById('acadEvalRecordId').value;

    const payload = {
      report_quality_score: Number(document.getElementById('acadReportQualityScore').value),
      milestone_score: Number(document.getElementById('acadMilestoneScore').value),
      final_grade: Number(document.getElementById('acadFinalGradeInput').value),
      feedback: document.getElementById('acadFeedbackInput').value.trim(),
      remarks: document.getElementById('acadFeedbackInput').value.trim(),
    };

    const draftBtn = document.getElementById('saveAcadDraftBtn');
    const releaseBtn = document.getElementById('releaseAcadGradeBtn');
    draftBtn.disabled = true;
    releaseBtn.disabled = true;

    try {
      if (!evalId) {
        const createRes = await apiFetch(`/api/auth/placements/${placementId}/academic-evaluations/`, {
          method: 'POST',
          body: payload,
        });
        const created = createRes.result || createRes;
        evalId = created.id;
      } else {
        await apiFetch(`/api/auth/academic-evaluations/${evalId}/`, {
          method: 'PATCH',
          body: payload,
        });
      }

      if (acadSubmitMode === 'release' && evalId) {
        await apiFetch(`/api/auth/academic-evaluations/${evalId}/release/`, {
          method: 'POST',
          body: {},
        });
        showToast('Final academic grade released to student!', 'success');
      } else {
        showToast('Academic evaluation draft saved.', 'success');
      }

      bootstrap.Modal.getInstance(document.getElementById('academicEvalModal')).hide();
      await loadAllAdviserData();
    } catch (err) {
      // Surface release-readiness blockers directly inside the modal if release fails
      const blockersBox = document.getElementById('acadReleaseBlockersBox');
      const blockersList = document.getElementById('acadReleaseBlockersList');
      blockersList.innerHTML = '';
      const li = document.createElement('li');
      li.textContent = err.message;
      blockersList.appendChild(li);
      blockersBox.classList.remove('d-none');
      showToast(err.message, 'danger');
    } finally {
      draftBtn.disabled = false;
      releaseBtn.disabled = false;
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

  if (norm.includes('approv') || norm.includes('releas') || norm.includes('submit') || norm.includes('track')) {
    cls = 'text-bg-success';
  } else if (norm.includes('pend') || norm.includes('draft') || norm.includes('revis')) {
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