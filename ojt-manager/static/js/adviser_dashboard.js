
/**
 * CLOCKINEDU — FACULTY ADVISER DASHBOARD
 * Phase 7 frontend integration.
 *
 * BACKEND AUTHORITY:
 * The Django dashboard service supplies:
 * - Assigned placements
 * - Approved-hour progress
 * - Risk assessments
 * - Weekly report review data
 * - Milestone and submission history
 * - Submitted Mentor workplace evaluations
 * - Academic evaluation records
 * - Grade-release evidence and blockers
 *
 * RESPONSE STRUCTURES:
 * Dashboard:
 *   response.result.summary
 *   response.result.placements[]
 *   response.result.review_queues
 *
 * Collection:
 *   { success: true, count: number, results: [] }
 *
 * GLOSSARY:
 * Placement entry:
 *   One assigned InternshipPlacement and its associated dashboard data.
 *
 * Review queue:
 *   Records selected by the backend that require Adviser action.
 *
 * Latest submission:
 *   The newest attempt for a student/milestone pair. Only this attempt
 *   can be graded.
 *
 * EvaluationCriterion:
 *   An institution-configured evaluation item with an assigned weight
 *   and maximum score.
 *
 * Release evidence:
 *   Server-calculated requirements that must be satisfied before
 *   the final academic grade can be released.
 */

'use strict';


// ============================================================
// 1. GLOBAL STATE
// ============================================================

let adviserPlacements = [];
let adviserReports = [];
let adviserSubmissions = [];
let adviserMilestones = [];
let adviserCharts = [];

let latestPendingSubmissionIds = new Set();

let activeAcademicPlacement = null;
let activeAcademicEvaluation = null;
let activeAcademicCriteria = [];

let academicSubmitMode = 'draft';


// ============================================================
// 2. PAGE INITIALIZATION
// ============================================================

document.addEventListener('DOMContentLoaded', async () => {
    const user = await initSessionUser('faculty_adviser');

    if (!user) return;

    bindAdviserEvents();

    await loadAllAdviserData();
});


// ============================================================
// 3. COMMON API RESPONSE HELPERS
// ============================================================

/**
 * Extract the inner Django result object.
 *
 * Example:
 * { success: true, result: {...} }
 */
function unwrapResult(payload) {
    if (!payload || typeof payload !== 'object') {
        return {};
    }

    return payload.result &&
        typeof payload.result === 'object'
        ? payload.result
        : payload;
}


/**
 * Extract a list from Django's actual collection response:
 *
 * { success: true, count: 3, results: [...] }
 *
 * The previous implementation failed to read "results".
 */
function extractList(payload) {
    const data = unwrapResult(payload);

    if (Array.isArray(data)) return data;
    if (Array.isArray(data.results)) return data.results;
    if (Array.isArray(data.items)) return data.items;

    return [];
}


/**
 * A dashboard placement is nested inside entry.placement.
 */
function getPlacement(entry) {
    return entry?.placement || {};
}


/**
 * Get the actual database primary key of the placement.
 */
function getPlacementId(entry) {
    return Number(getPlacement(entry).id) || null;
}


/**
 * Read the Student's identity from the actual serialized User object.
 */
function getStudentName(source) {
    const placement = source?.placement || source;
    const student = placement?.student || source?.student || {};

    if (typeof student === 'string') {
        return student;
    }

    return (
        student.display_name ||
        student.full_name ||
        student.username ||
        `Student #${placement?.id || source?.placement_id || source?.id || 'Unknown'}`
    );
}


/**
 * Organization is serialized by the backend as a string.
 */
function getOrganizationName(entry) {
    const organization = getPlacement(entry).organization;

    if (typeof organization === 'string') {
        return organization;
    }

    return organization?.name || 'Host Organization';
}


/**
 * Convenient element lookup.
 */
function el(id) {
    return document.getElementById(id);
}


// ============================================================
// 4. LOAD ADVISER DASHBOARD DATA
// ============================================================

/**
 * Load the dashboard and complete report/submission collections.
 *
 * The dashboard endpoint is the authoritative source for placements,
 * risk assessments, evaluation information, and review queues.
 *
 * The individual collection endpoints provide the complete report
 * and submission history for the corresponding tables.
 */
async function loadAllAdviserData() {

    const requests = await Promise.allSettled([
        apiFetch('/api/auth/dashboard/adviser/'),
        apiFetch('/api/auth/dashboard/charts/'),
        apiFetch('/api/auth/weekly-reports/'),
        apiFetch('/api/auth/milestone-submissions/')
    ]);

    const [
        dashboardRequest,
        chartsRequest,
        reportsRequest,
        submissionsRequest
    ] = requests;

    if (dashboardRequest.status !== 'fulfilled') {
        showToast(
            dashboardRequest.reason?.message ||
            'Unable to load the Adviser dashboard.',
            'danger'
        );

        return false;
    }

    const dashboard = unwrapResult(
        dashboardRequest.value
    );

    // Actual dashboard property:
    // result.placements[]
    adviserPlacements = Array.isArray(dashboard.placements)
        ? dashboard.placements
        : [];

    // Backend-selected queues.
    const reportQueue =
        dashboard.review_queues?.weekly_reports?.items || [];

    const gradingQueue =
        dashboard.review_queues?.milestone_submissions?.items || [];

    // Read all weekly reports.
    adviserReports = reportsRequest.status === 'fulfilled'
        ? extractList(reportsRequest.value)
        : reportQueue;

    // Read all milestone submission attempts.
    adviserSubmissions = submissionsRequest.status === 'fulfilled'
        ? extractList(submissionsRequest.value)
        : gradingQueue;

    // Only the latest pending attempts may be graded.
    // This restriction is enforced by the Django service as well.
    latestPendingSubmissionIds = new Set(
        gradingQueue
            .map(item => Number(item.id))
            .filter(Number.isFinite)
    );

    // Milestone details and submission histories are already
    // included in the Adviser dashboard's placement entries.
    adviserMilestones = adviserPlacements.flatMap(entry => {

        const milestones = Array.isArray(entry.milestones)
            ? entry.milestones
            : [];

        return milestones.map(milestone => ({
            ...milestone,

            placement_id:
                milestone.placement_id ?? getPlacementId(entry),

            student:
                milestone.student || getPlacement(entry).student,

            organization:
                getOrganizationName(entry)
        }));
    });

    // Render all sections.
    updateAdviserKPIs(dashboard);

    populatePlacementDropdown(adviserPlacements);

    renderAdviseesTable();

    renderAdviserReportsTable(adviserReports);

    renderAdviserSubmissionsTable(adviserSubmissions);

    renderAdviserMilestonesTable(adviserMilestones);

    // Render chart data.
    if (chartsRequest.status === 'fulfilled') {
        renderAdviserCharts(
            unwrapResult(chartsRequest.value)
        );
    } else {
        console.warn(
            'Adviser chart request failed:',
            chartsRequest.reason
        );
    }

    return true;
}


// ============================================================
// 5. ADVISER KPI SUMMARY
// ============================================================

/**
 * Use the actual aggregate fields from build_faculty_adviser_dashboard().
 *
 * No client-side approximations of the backend summary are needed.
 */
function updateAdviserKPIs(dashboard) {

    const summary = dashboard.summary || {};

    const risk = summary.risk_classifications || {};

    const weekly = summary.weekly_reports || {};

    const milestones = summary.milestones || {};

    const totalAdvisees = Number(
        summary.advised_placements || 0
    );

    const atRisk = (
        Number(risk.at_risk || 0) +
        Number(risk.critical || 0)
    );

    const pendingReports = Number(
        weekly.pending_review || 0
    );

    const pendingSubmissions = Number(
        milestones.latest_pending_grading || 0
    );

    el('kpiTotalAdvisees').textContent =
        totalAdvisees;

    el('kpiAtRiskCount').textContent =
        atRisk;

    el('kpiPendingReports').textContent =
        pendingReports;

    el('kpiPendingSubmissions').textContent =
        pendingSubmissions;

    el('advReportsBadge').textContent =
        pendingReports;

    el('advSubmissionsBadge').textContent =
        pendingSubmissions;
}


// ============================================================
// 6. MILESTONE PLACEMENT DROPDOWN
// ============================================================

/**
 * Populate the milestone creation dropdown from nested placement objects.
 *
 * Correct ID:
 * entry.placement.id
 *
 * Previous frontend incorrectly used:
 * entry.id
 */
function populatePlacementDropdown(entries) {

    const select = el('milestonePlacementSelect');

    select.innerHTML = '';

    const placeholder = document.createElement('option');

    placeholder.value = '';
    placeholder.textContent = 'Select student placement...';

    select.appendChild(placeholder);

    entries.forEach(entry => {

        const placementId = getPlacementId(entry);

        if (!placementId) return;

        const option = document.createElement('option');

        option.value = String(placementId);

        option.textContent =
            `${getStudentName(entry)} (${getOrganizationName(entry)})`;

        select.appendChild(option);
    });
}


// ============================================================
// 7. ADVISEE RISK MONITOR
// ============================================================

/**
 * Render advised placements using the actual backend structure:
 *
 * entry.placement
 * entry.progress
 * entry.risk_assessment
 * entry.submitted_workplace_evaluations
 * entry.academic_evaluation
 * entry.academic_evidence
 */
function renderAdviseesTable() {

    const tbody = el('adviserPlacementsBody');

    const query = el('adviserSearchInput')
        .value.trim().toLowerCase();

    const riskFilter = el('adviserRiskFilter').value;

    tbody.innerHTML = '';

    const filtered = adviserPlacements.filter(entry => {

        const student = getStudentName(entry).toLowerCase();

        const organization =
            getOrganizationName(entry).toLowerCase();

        const risk = entry.risk_assessment || {};

        const classification = String(
            risk.classification || 'unavailable'
        ).toLowerCase();

        const matchesSearch =
            !query ||
            student.includes(query) ||
            organization.includes(query);

        const matchesRisk =
            riskFilter === 'all' ||
            classification === riskFilter;

        return matchesSearch && matchesRisk;
    });

    if (!filtered.length) {
        appendEmptyRow(
            tbody,
            7,
            'No matching advised placements found.'
        );

        return;
    }

    filtered.forEach(entry => {

        const placement = getPlacement(entry);

        const placementId = getPlacementId(entry);

        const progress = entry.progress || {};

        const risk = entry.risk_assessment || {};

        const workplaceEvaluations = Array.isArray(
            entry.submitted_workplace_evaluations
        )
            ? entry.submitted_workplace_evaluations
            : [];

        const academicEvaluation =
            entry.academic_evaluation || null;

        const studentName = getStudentName(entry);

        const organization = getOrganizationName(entry);

        const approved = Number(
            progress.approved_hours || 0
        );

        const required = Number(
            progress.required_hours ??
            placement.required_hours ??
            0
        );

        const percentage = Math.max(
            0,
            Math.min(
                100,
                Number(progress.completion_percentage || 0)
            )
        );

        const row = document.createElement('tr');

        // Student
        const studentCell = document.createElement('td');

        studentCell.className = 'fw-semibold';
        studentCell.textContent = studentName;

        // Organization
        const organizationCell = document.createElement('td');

        organizationCell.className = 'small text-secondary';
        organizationCell.textContent = organization;

        // Progress
        const progressCell = document.createElement('td');

        progressCell.style.minWidth = '165px';

        const label = document.createElement('div');

        label.className = 'small text-secondary mb-1';

        label.textContent =
            `${approved.toFixed(1)} / ${required.toFixed(1)} hrs ` +
            `(${percentage.toFixed(1)}%)`;

        const barWrap = document.createElement('div');

        barWrap.className = 'progress';
        barWrap.style.height = '7px';

        const bar = document.createElement('div');

        bar.className = 'progress-bar bg-primary';
        bar.style.width = `${percentage}%`;

        barWrap.appendChild(bar);

        progressCell.append(label, barWrap);

        // Risk
        const riskCell = document.createElement('td');

        riskCell.appendChild(
            createStatusBadge(
                risk.label ||
                risk.classification ||
                'Unavailable'
            )
        );

        if (risk.reason) {
            const reason = document.createElement('div');

            reason.className = 'small text-muted mt-1';
            reason.textContent = risk.reason;

            riskCell.appendChild(reason);
        }

        // Mentor workplace evaluation
        const mentorCell = document.createElement('td');

        if (workplaceEvaluations.length) {

            const latest = workplaceEvaluations[0];

            const score = latest.workplace_score_percent;

            mentorCell.appendChild(
                createStatusBadge(
                    score != null
                        ? `Submitted · ${score}%`
                        : 'Submitted'
                )
            );

            const viewButton = document.createElement('button');

            viewButton.type = 'button';
            viewButton.className = 'btn btn-sm btn-link px-0 d-block';
            viewButton.textContent = 'View details';

            viewButton.addEventListener('click', () => {
                openMentorEvaluationModal(
                    studentName,
                    workplaceEvaluations
                );
            });

            mentorCell.appendChild(viewButton);

        } else {

            mentorCell.appendChild(
                createStatusBadge('Pending Mentor')
            );
        }

        // Academic grade
        const academicCell = document.createElement('td');

        const released = Boolean(
            academicEvaluation &&
            academicEvaluation.status === 'finalized' &&
            academicEvaluation.release_recorded
        );

        if (released) {

            academicCell.appendChild(
                createStatusBadge(
                    `Released: ${academicEvaluation.final_grade_percent ?? 'Finalized'}`
                )
            );

        } else if (academicEvaluation?.status === 'draft') {

            academicCell.appendChild(
                createStatusBadge('Draft Saved')
            );

        } else if (academicEvaluation?.status === 'finalized') {

            academicCell.appendChild(
                createStatusBadge('Finalized · Verify Release')
            );

        } else {

            academicCell.appendChild(
                createStatusBadge('Not Started')
            );
        }

        // Academic evaluation action
        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const actionButton = document.createElement('button');

        actionButton.type = 'button';

        actionButton.className = released
            ? 'btn btn-sm btn-outline-secondary'
            : 'btn btn-sm btn-primary';

        actionButton.textContent = released
            ? 'View Grade'
            : 'Evaluate / Release';

        actionButton.addEventListener('click', () => {
            openAcademicEvaluation(entry);
        });

        actionCell.appendChild(actionButton);

        row.append(
            studentCell,
            organizationCell,
            progressCell,
            riskCell,
            mentorCell,
            academicCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 8. WEEKLY REPORT REVIEW TABLE
// ============================================================

/**
 * The real WeeklyReport serializer provides:
 * id, placement_id, student, week_start, week_end, status,
 * reviewer_remarks, download_endpoint, review_endpoint.
 *
 * It does not provide week_number or summary.
 */
function renderAdviserReportsTable(reports) {

    const tbody = el('adviserReportsBody');

    tbody.innerHTML = '';

    if (!reports.length) {
        appendEmptyRow(
            tbody,
            5,
            'No weekly PDF reports submitted by advised students yet.'
        );

        return;
    }

    const placementMap = new Map(
        adviserPlacements.map(entry => [
            getPlacementId(entry),
            entry
        ])
    );

    reports.forEach(report => {

        const entry = placementMap.get(
            Number(report.placement_id)
        );

        const studentName = entry
            ? getStudentName(entry)
            : (
                typeof report.student === 'string'
                    ? report.student
                    : getStudentName(report)
            );

        const weekLabel =
            `${formatAdviserDate(report.week_start)} – ` +
            `${formatAdviserDate(report.week_end)}`;

        const status = report.status || 'pending';

        const row = document.createElement('tr');

        const studentCell = document.createElement('td');

        studentCell.className = 'fw-semibold';
        studentCell.textContent = studentName;

        const weekCell = document.createElement('td');

        weekCell.textContent = weekLabel;

        const summaryCell = document.createElement('td');

        summaryCell.className = 'small text-secondary';
        summaryCell.style.maxWidth = '320px';

        summaryCell.textContent =
            report.reviewer_remarks ||
            'Weekly accomplishment PDF';

        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(status)
        );

        const actionCell = document.createElement('td');

        actionCell.className =
            'text-end d-flex justify-content-end gap-2';

        const download = document.createElement('a');

        download.href =
            report.download_endpoint ||
            `/api/auth/weekly-reports/${report.id}/download/`;

        download.className =
            'btn btn-sm btn-outline-secondary';

        download.textContent = 'PDF';

        actionCell.appendChild(download);

        if (status === 'pending') {

            const reviewButton = document.createElement('button');

            reviewButton.type = 'button';
            reviewButton.className = 'btn btn-sm btn-primary';
            reviewButton.textContent = 'Review';

            reviewButton.addEventListener('click', () => {

                el('reviewReportId').value = report.id;

                el('reviewReportTitle').textContent =
                    `${studentName} — ${weekLabel}`;

                el('reviewReportSummary').textContent =
                    'Review the uploaded private PDF before making a decision.';

                el('reportReviewDecision').value = 'approved';

                el('reportReviewRemarks').value = '';

                el('reportReviewRemarks').setCustomValidity('');

                bootstrap.Modal.getOrCreateInstance(
                    el('weeklyReportReviewModal')
                ).show();
            });

            actionCell.appendChild(reviewButton);
        }

        row.append(
            studentCell,
            weekCell,
            summaryCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 9. MILESTONE SUBMISSION GRADING TABLE
// ============================================================

/**
 * Shows all available submission attempts.
 *
 * Only submission IDs included in the backend's latest pending
 * grading queue receive a Grade button.
 */
function renderAdviserSubmissionsTable(submissions) {

    const tbody = el('adviserSubmissionsBody');

    tbody.innerHTML = '';

    if (!submissions.length) {
        appendEmptyRow(
            tbody,
            5,
            'No milestone submissions have been received yet.'
        );

        return;
    }

    submissions.forEach(submission => {

        const studentName =
            typeof submission.student === 'string'
                ? submission.student
                : (
                    submission.student?.display_name ||
                    submission.student?.username ||
                    `Student #${submission.id}`
                );

        const milestoneTitle =
            submission.milestone_title ||
            submission.milestone?.title ||
            `Milestone #${submission.milestone_id}`;

        const status = submission.status || 'pending';

        const scoreText = submission.score != null
            ? ` (${submission.score}/${submission.maximum_score ?? '--'})`
            : '';

        const row = document.createElement('tr');

        const studentCell = document.createElement('td');

        studentCell.className = 'fw-semibold';
        studentCell.textContent = studentName;

        const milestoneCell = document.createElement('td');

        milestoneCell.textContent = milestoneTitle;

        const attemptCell = document.createElement('td');

        attemptCell.className = 'small text-secondary';
        attemptCell.textContent =
            `Attempt #${submission.attempt_number || 1}`;

        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(`${status}${scoreText}`)
        );

        if (submission.feedback) {
            const feedback = document.createElement('div');

            feedback.className = 'small text-muted mt-1';
            feedback.textContent = submission.feedback;

            statusCell.appendChild(feedback);
        }

        const actionCell = document.createElement('td');

        actionCell.className =
            'text-end d-flex justify-content-end gap-2';

        if (submission.download_endpoint || submission.has_document) {

            const download = document.createElement('a');

            download.href =
                submission.download_endpoint ||
                `/api/auth/milestone-submissions/${submission.id}/download/`;

            download.className =
                'btn btn-sm btn-outline-secondary';

            download.textContent = 'File';

            actionCell.appendChild(download);
        }

        if (
            status === 'pending' &&
            latestPendingSubmissionIds.has(Number(submission.id))
        ) {

            const gradeButton = document.createElement('button');

            gradeButton.type = 'button';
            gradeButton.className = 'btn btn-sm btn-primary';
            gradeButton.textContent = 'Grade';

            gradeButton.addEventListener('click', () => {
                openMilestoneGradeModal(
                    submission,
                    studentName,
                    milestoneTitle
                );
            });

            actionCell.appendChild(gradeButton);
        }

        if (!actionCell.childElementCount) {
            const none = document.createElement('span');

            none.className = 'small text-muted';
            none.textContent = '--';

            actionCell.appendChild(none);
        }

        row.append(
            studentCell,
            milestoneCell,
            attemptCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 10. MILESTONE MANAGEMENT TABLE
// ============================================================

/**
 * The dashboard service supplies milestones with:
 * id, placement_id, student, title, description, due_date,
 * status, submission_attempt_count, latest_submission,
 * submission_history.
 */
function renderAdviserMilestonesTable(milestones) {

    const tbody = el('adviserMilestonesBody');

    tbody.innerHTML = '';

    if (!milestones.length) {
        appendEmptyRow(
            tbody,
            5,
            'No milestones created yet. Use “New Milestone” to assign one.'
        );

        return;
    }

    milestones.forEach(milestone => {

        const latest = milestone.latest_submission || null;

        const student = typeof milestone.student === 'string'
            ? milestone.student
            : (
                milestone.student?.display_name ||
                milestone.student?.username ||
                'Assigned Student'
            );

        const row = document.createElement('tr');

        const titleCell = document.createElement('td');

        titleCell.className = 'fw-semibold';
        titleCell.textContent =
            milestone.title || `Milestone #${milestone.id}`;

        const scopeCell = document.createElement('td');

        scopeCell.className = 'small text-secondary';
        scopeCell.textContent =
            `${student} · ${milestone.organization || `Placement #${milestone.placement_id}`}`;

        const dueCell = document.createElement('td');

        dueCell.className = 'small';
        dueCell.textContent = formatAdviserDate(milestone.due_date);

        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(milestone.status || 'open')
        );

        if (latest) {
            const latestInfo = document.createElement('div');

            latestInfo.className = 'small text-muted mt-1';

            latestInfo.textContent =
                `Latest attempt ${latest.attempt_number}: ${latest.status}`;

            statusCell.appendChild(latestInfo);
        }

        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        if (milestone.status === 'open') {

            const cancelButton = document.createElement('button');

            cancelButton.type = 'button';
            cancelButton.className = 'btn btn-sm btn-outline-danger';
            cancelButton.textContent = 'Cancel';

            cancelButton.addEventListener('click', async () => {

                if (!window.confirm(`Cancel milestone "${milestone.title}"?`)) {
                    return;
                }

                cancelButton.disabled = true;

                try {
                    await apiFetch(
                        `/api/auth/milestones/${milestone.id}/cancel/`,
                        {
                            method: 'POST',
                            body: {}
                        }
                    );

                    showToast('Milestone cancelled.', 'info');

                    await loadAllAdviserData();

                } catch (error) {

                    showToast(
                        error.message || 'Unable to cancel milestone.',
                        'danger'
                    );

                    cancelButton.disabled = false;
                }
            });

            actionCell.appendChild(cancelButton);

        } else {

            const note = document.createElement('span');

            note.className = 'small text-muted';
            note.textContent = '--';

            actionCell.appendChild(note);
        }

        row.append(
            titleCell,
            scopeCell,
            dueCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 11. CHART.JS
// ============================================================

function renderAdviserCharts(payload) {

    adviserCharts.forEach(chart => chart.destroy());

    adviserCharts = [];

    const charts = Array.isArray(payload?.charts)
        ? payload.charts
        : [];

    if (!charts.length) return;

    const grid = el('adviserChartsGrid');

    grid.innerHTML = '';

    const palette = [
        '#2563eb',
        '#059669',
        '#d97706',
        '#dc2626',
        '#7c3aed'
    ];

    charts.forEach((spec, index) => {

        const column = document.createElement('div');

        column.className =
            charts.length > 1
                ? 'col-12 col-lg-6'
                : 'col-12';

        const title = document.createElement('h3');

        title.className = 'h6 fw-semibold mb-2';

        title.textContent =
            spec.title || `Adviser Chart ${index + 1}`;

        const wrapper = document.createElement('div');

        wrapper.style.position = 'relative';
        wrapper.style.height = '250px';
        wrapper.style.width = '100%';

        const canvas = document.createElement('canvas');

        wrapper.appendChild(canvas);

        column.append(title, wrapper);

        grid.appendChild(column);

        if (index === 0) {
            el('adviserPrimaryChartTitle').textContent =
                spec.title || 'Cohort Risk & Release Readiness Analytics';
        }

        const datasets = (
            spec.data?.datasets || []
        ).map((dataset, datasetIndex) => ({
            ...dataset,

            backgroundColor:
                dataset.backgroundColor ||
                (
                    spec.type === 'doughnut' ||
                    spec.type === 'pie'
                        ? palette
                        : 'rgba(37, 99, 235, 0.2)'
                ),

            borderColor:
                dataset.borderColor ||
                palette[datasetIndex % palette.length],

            borderWidth: 2
        }));

        const instance = new Chart(
            canvas.getContext('2d'),
            {
                type: spec.type || 'bar',

                data: {
                    labels: spec.data?.labels || [],
                    datasets
                },

                options: {
                    responsive: true,
                    maintainAspectRatio: false,

                    plugins: {
                        legend: {
                            position: 'bottom'
                        }
                    }
                }
            }
        );

        adviserCharts.push(instance);
    });
}


// ============================================================
// 12. VIEW SUBMITTED MENTOR WORKPLACE EVALUATIONS
// ============================================================

/**
 * Uses only submitted/finalized evaluations supplied by the Adviser
 * dashboard service. Private Mentor drafts are not exposed.
 */
function openMentorEvaluationModal(studentName, evaluations) {

    const title = el('mentorEvaluationStudentName');

    const container = el('mentorEvaluationDetails');

    title.textContent = studentName;

    container.innerHTML = '';

    evaluations.forEach((evaluation, index) => {

        const section = document.createElement('section');

        section.className = 'border rounded p-3 mb-3';

        const heading = document.createElement('h4');

        heading.className = 'h6 fw-bold';

        heading.textContent =
            `Workplace Evaluation ${index + 1} · ` +
            `${evaluation.period_start || '--'} to ${evaluation.period_end || '--'}`;

        const score = document.createElement('p');

        score.className = 'small mb-2';

        score.textContent =
            evaluation.workplace_score_percent != null
                ? `Workplace score: ${evaluation.workplace_score_percent}%`
                : `Status: ${evaluation.status}`;

        const comments = document.createElement('p');

        comments.className = 'small text-secondary';

        comments.textContent =
            evaluation.comments || 'No overall comments supplied.';

        section.append(heading, score, comments);

        (evaluation.criteria || []).forEach(criterion => {

            const item = document.createElement('div');

            item.className = 'small border-top pt-2 mt-2';

            const line = document.createElement('strong');

            line.textContent =
                `${criterion.name} · ${criterion.score ?? 'Not scored'}/` +
                `${criterion.maximum_score} · Weight ${criterion.weight}%`;

            const remarks = document.createElement('div');

            remarks.className = 'text-secondary';

            remarks.textContent =
                criterion.remarks ||
                criterion.description ||
                '';

            item.append(line, remarks);

            section.appendChild(item);
        });

        container.appendChild(section);
    });

    bootstrap.Modal.getOrCreateInstance(
        el('mentorEvaluationModal')
    ).show();
}


// ============================================================
// 13. ACADEMIC EVALUATION — CREATE OR OPEN DRAFT
// ============================================================

/**
 * If a draft exists, retrieve its detailed rubric.
 * Otherwise create a draft using the placement's setup endpoint.
 *
 * The creation endpoint requires an empty body.
 * Active Faculty Adviser criteria must already be configured.
 */
async function openAcademicEvaluation(placementEntry) {

    const placementId = getPlacementId(placementEntry);

    if (!placementId) {
        showToast(
            'The selected placement has no valid database ID.',
            'danger'
        );

        return;
    }

    const existing = placementEntry.academic_evaluation || null;

    const setupEndpoint =
        placementEntry.academic_evaluation_setup_endpoint ||
        `/api/auth/placements/${placementId}/academic-evaluations/`;

    const button = document.activeElement instanceof HTMLButtonElement
        ? document.activeElement
        : null;

    if (button) button.disabled = true;

    try {

        let evaluation;

        if (existing?.id) {

            const endpoint =
                existing.detail_endpoint ||
                `/api/auth/academic-evaluations/${existing.id}/`;

            evaluation = unwrapResult(
                await apiFetch(endpoint)
            );

        } else {

            // Do not send final_grade or any score fields here.
            const response = await apiFetch(
                setupEndpoint,
                {
                    method: 'POST',
                    body: {}
                }
            );

            evaluation = unwrapResult(response);
        }

        if (!evaluation?.id || !Array.isArray(evaluation.criteria)) {
            throw new Error(
                'The academic evaluation response is missing its ID or configured criteria.'
            );
        }

        activeAcademicPlacement = placementEntry;
        activeAcademicEvaluation = evaluation;
        activeAcademicCriteria = evaluation.criteria;

        el('acadEvalPlacementId').value =
            String(placementId);

        el('acadEvalRecordId').value =
            String(evaluation.id);

        el('acadEvalStudentName').textContent =
            getStudentName(placementEntry);

        el('acadEvalStatusBadge').textContent =
            evaluation.status || 'draft';

        const isReleased =
            evaluation.status === 'finalized' &&
            Boolean(evaluation.released_at);

        const readOnly =
            evaluation.status !== 'draft';

        renderAcademicCriteria(
            evaluation.criteria,
            readOnly
        );

        el('acadFeedbackInput').value =
            evaluation.comments || '';

        el('acadCalculatedGrade').textContent =
            evaluation.final_grade_percent != null
                ? `Backend-calculated final grade: ${evaluation.final_grade_percent}%`
                : 'The backend calculates the final grade when it is released.';

        const evidence =
            evaluation.evidence ||
            placementEntry.academic_evidence ||
            {};

        renderAcademicReleaseBlockers(
            evidence,
            isReleased
        );

        el('saveAcadDraftBtn').classList.toggle(
            'd-none',
            readOnly
        );

        el('releaseAcadGradeBtn').classList.toggle(
            'd-none',
            readOnly
        );

        el('releaseAcadGradeBtn').disabled =
            !evidence.ready_for_release;

        if (!evaluation.criteria.some(item => item.is_active)) {
            showToast(
                'No active Faculty Adviser academic criteria are configured. Configure the institution-approved academic rubric in Django Admin first.',
                'warning'
            );
        }

        academicSubmitMode = 'draft';

        el('academicEvalForm').classList.remove('was-validated');

        bootstrap.Modal.getOrCreateInstance(
            el('academicEvalModal')
        ).show();

    } catch (error) {

        showToast(
            error.message || 'Unable to open the academic evaluation.',
            'danger'
        );

    } finally {

        if (button) button.disabled = false;
    }
}


// ============================================================
// 14. DYNAMIC ACADEMIC RUBRIC RENDERING
// ============================================================

/**
 * Creates one score and remarks input for every criterion returned by
 * the Faculty Adviser evaluation serializer.
 *
 * No hard-coded categories, weights, or maximum scores are created.
 */
function renderAcademicCriteria(criteria, readOnly) {

    const container = el('academicCriteriaContainer');

    container.innerHTML = '';

    if (!criteria.length) {

        const message = document.createElement('div');

        message.className = 'col-12 alert alert-warning small mb-0';

        message.textContent =
            'No academic rubric criteria were returned. Configure the active Faculty Adviser rubric in Django Admin.';

        container.appendChild(message);

        return;
    }

    criteria.forEach(criterion => {

        const column = document.createElement('div');

        column.className = 'col-12';

        const card = document.createElement('div');

        card.className = 'border rounded p-3';

        const header = document.createElement('div');

        header.className =
            'd-flex justify-content-between align-items-start gap-2 mb-2';

        const label = document.createElement('label');

        label.className = 'form-label fw-semibold mb-0';

        label.htmlFor =
            `academicCriterionScore_${criterion.id}`;

        label.textContent = criterion.name;

        const meta = document.createElement('span');

        meta.className = 'badge text-bg-light border';

        meta.textContent =
            `Weight ${criterion.weight}% · Maximum ${criterion.maximum_score}`;

        header.append(label, meta);

        const description = document.createElement('p');

        description.className = 'small text-secondary mb-2';

        description.textContent =
            criterion.description || 'No criterion description provided.';

        const fields = document.createElement('div');

        fields.className = 'row g-2';

        // Score
        const scoreColumn = document.createElement('div');

        scoreColumn.className = 'col-12 col-md-4';

        const score = document.createElement('input');

        score.type = 'number';
        score.className = 'form-control';

        score.id = `academicCriterionScore_${criterion.id}`;

        score.min = '0';
        score.max = String(criterion.maximum_score);
        score.step = '0.01';

        score.placeholder =
            `0 – ${criterion.maximum_score}`;

        score.value = criterion.score ?? '';

        score.disabled =
            readOnly || !criterion.is_active;

        score.dataset.criterionId =
            String(criterion.id);

        scoreColumn.appendChild(score);

        // Criterion-specific remarks
        const remarksColumn = document.createElement('div');

        remarksColumn.className = 'col-12 col-md-8';

        const remarks = document.createElement('input');

        remarks.type = 'text';
        remarks.className = 'form-control';

        remarks.id =
            `academicCriterionRemarks_${criterion.id}`;

        remarks.placeholder =
            'Criterion remarks (optional)';

        remarks.value = criterion.remarks || '';

        remarks.disabled =
            readOnly || !criterion.is_active;

        remarksColumn.appendChild(remarks);

        fields.append(
            scoreColumn,
            remarksColumn
        );

        card.append(
            header,
            description,
            fields
        );

        if (!criterion.is_active) {

            const note = document.createElement('div');

            note.className = 'small text-muted mt-2';

            note.textContent =
                'Inactive historical criterion. Displayed for reference only.';

            card.appendChild(note);
        }

        column.appendChild(card);

        container.appendChild(column);
    });
}


// ============================================================
// 15. ACADEMIC RELEASE BLOCKERS
// ============================================================

function renderAcademicReleaseBlockers(evidence, alreadyReleased) {

    const box = el('acadReleaseBlockersBox');

    const list = el('acadReleaseBlockersList');

    list.innerHTML = '';

    const blockers = Array.isArray(evidence.release_blockers)
        ? evidence.release_blockers
        : [];

    if (alreadyReleased) {

        const item = document.createElement('li');

        item.textContent =
            'This academic grade has already been finalized and released.';

        list.appendChild(item);

        box.classList.remove('d-none', 'alert-warning');

        box.classList.add('alert-success');

        return;
    }

    box.classList.remove('alert-success');

    box.classList.add('alert-warning');

    if (!blockers.length) {
        box.classList.add('d-none');
        return;
    }

    blockers.forEach(blocker => {

        const item = document.createElement('li');

        item.textContent = String(blocker);

        list.appendChild(item);
    });

    box.classList.remove('d-none');
}


// ============================================================
// 16. COLLECT ACADEMIC CRITERION SCORES
// ============================================================

/**
 * Collect only active criteria.
 *
 * During draft saving, partially completed scores are allowed.
 * During final release, every active criterion must have a score.
 */
function collectAcademicScores(requireAll) {

    const scores = [];

    const missing = [];

    for (const criterion of activeAcademicCriteria) {

        if (!criterion.is_active) continue;

        const scoreInput = el(
            `academicCriterionScore_${criterion.id}`
        );

        const remarksInput = el(
            `academicCriterionRemarks_${criterion.id}`
        );

        const raw = scoreInput.value.trim();

        const maximum = Number(
            criterion.maximum_score
        );

        scoreInput.setCustomValidity('');

        if (!raw) {

            if (requireAll) {
                missing.push(criterion.name);
            }

            continue;
        }

        const value = Number(raw);

        if (
            !Number.isFinite(value) ||
            value < 0 ||
            value > maximum
        ) {

            scoreInput.setCustomValidity(
                `Enter a score between 0 and ${maximum}.`
            );

            scoreInput.reportValidity();

            throw new Error(
                `Invalid score for ${criterion.name}.`
            );
        }

        scores.push({
            criterion_id: Number(criterion.id),
            score: raw,
            remarks: remarksInput.value.trim()
        });
    }

    if (missing.length) {
        throw new Error(
            `Complete every active academic criterion before release. Missing: ${missing.join(', ')}.`
        );
    }

    return scores;
}


// ============================================================
// 17. MILESTONE GRADING MODAL
// ============================================================

function openMilestoneGradeModal(
    submission,
    studentName,
    milestoneTitle
) {

    el('gradeSubmissionId').value =
        submission.id;

    el('gradeSubmissionTitle').textContent =
        `${studentName} — ${milestoneTitle} · Attempt ${submission.attempt_number || 1}`;

    el('gradeDecisionSelect').value = 'approved';

    el('gradeScoreInput').value =
        submission.score ?? '';

    el('gradeMaximumScoreInput').value =
        submission.maximum_score ?? '';

    el('gradeFeedbackInput').value = '';

    el('gradeScoreInput').setCustomValidity('');

    el('gradeMaximumScoreInput').setCustomValidity('');

    el('milestoneGradeForm').classList.remove(
        'was-validated'
    );

    bootstrap.Modal.getOrCreateInstance(
        el('milestoneGradeModal')
    ).show();
}


// ============================================================
// 18. EVENT BINDINGS
// ============================================================

function bindAdviserEvents() {

    // Refresh
    el('refreshAdviserBtn').addEventListener(
        'click',
        async () => {

            const loaded = await loadAllAdviserData();

            if (loaded) {
                showToast(
                    'Adviser workspace refreshed.',
                    'success'
                );
            }
        }
    );

    // Search and risk filters
    el('adviserSearchInput').addEventListener(
        'input',
        debounce(renderAdviseesTable, 250)
    );

    el('adviserRiskFilter').addEventListener(
        'change',
        renderAdviseesTable
    );


    // --------------------------------------------------------
    // A. WEEKLY REPORT REVIEW
    // --------------------------------------------------------

    el('weeklyReportReviewForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = el('weeklyReportReviewForm');

            const decision =
                el('reportReviewDecision').value;

            const remarksInput =
                el('reportReviewRemarks');

            const reportId = Number(
                el('reviewReportId').value
            );

            remarksInput.setCustomValidity('');

            if (
                ['revision_requested', 'rejected'].includes(decision) &&
                !remarksInput.value.trim()
            ) {
                remarksInput.setCustomValidity(
                    'Remarks are required for revision requests or rejection.'
                );
            }

            if (!validateForm(form)) return;

            const button = el('submitReportReviewBtn');

            button.disabled = true;

            try {

                // Django accepts exactly decision and remarks here.
                await apiFetch(
                    `/api/auth/weekly-reports/${reportId}/review/`,
                    {
                        method: 'POST',

                        body: {
                            decision,
                            remarks: remarksInput.value.trim()
                        }
                    }
                );

                bootstrap.Modal.getInstance(
                    el('weeklyReportReviewModal')
                )?.hide();

                showToast(
                    'Weekly report review saved.',
                    'success'
                );

                await loadAllAdviserData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to review weekly report.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // B. CREATE MILESTONE
    // --------------------------------------------------------

    el('createMilestoneForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = el('createMilestoneForm');

            if (!validateForm(form)) return;

            const placementId = Number(
                el('milestonePlacementSelect').value
            );

            if (!placementId) {
                showToast(
                    'Select an advised placement.',
                    'danger'
                );
                return;
            }

            const button = el('submitCreateMilestoneBtn');

            button.disabled = true;

            try {

                // Backend accepts only:
                // placement_id, title, description, due_date.
                // maximum_score is NOT a Milestone field.
                await apiFetch(
                    '/api/auth/milestones/',
                    {
                        method: 'POST',

                        body: {
                            placement_id: placementId,
                            title: el('milestoneTitleInput').value.trim(),
                            description: el('milestoneDescInput').value.trim(),
                            due_date: el('milestoneDueDateInput').value || null
                        }
                    }
                );

                bootstrap.Modal.getInstance(
                    el('createMilestoneModal')
                )?.hide();

                form.reset();

                form.classList.remove('was-validated');

                showToast(
                    'Milestone created and assigned.',
                    'success'
                );

                await loadAllAdviserData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to create milestone.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // C. GRADE MILESTONE SUBMISSION
    // --------------------------------------------------------

    el('milestoneGradeForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = el('milestoneGradeForm');

            if (!validateForm(form)) return;

            const submissionId = Number(
                el('gradeSubmissionId').value
            );

            const decision =
                el('gradeDecisionSelect').value;

            const feedback =
                el('gradeFeedbackInput').value.trim();

            const scoreText =
                el('gradeScoreInput').value.trim();

            const maximumText =
                el('gradeMaximumScoreInput').value.trim();

            if (
                ['revision_requested', 'rejected'].includes(decision) &&
                !feedback
            ) {
                showToast(
                    'Feedback is required when requesting a revision or rejecting a submission.',
                    'danger'
                );

                el('gradeFeedbackInput').focus();

                return;
            }

            if (Boolean(scoreText) !== Boolean(maximumText)) {
                showToast(
                    'Enter both Score and Maximum Score, or leave both blank.',
                    'danger'
                );
                return;
            }

            // The backend allows both score fields to be omitted.
            // If a score is supplied, both fields are required.
            const payload = {
                decision,
                feedback
            };

            if (scoreText && maximumText) {

                const score = Number(scoreText);

                const maximumScore = Number(maximumText);

                if (
                    !Number.isFinite(score) ||
                    !Number.isFinite(maximumScore) ||
                    maximumScore <= 0 ||
                    score < 0 ||
                    score > maximumScore
                ) {
                    showToast(
                        'Score must be between zero and the Maximum Score.',
                        'danger'
                    );
                    return;
                }

                payload.score = scoreText;

                payload.maximum_score = maximumText;
            }

            const button = el('submitGradeBtn');

            button.disabled = true;

            try {

                // IMPORTANT:
                // Do not send "status". Django accepts "decision".
                await apiFetch(
                    `/api/auth/milestone-submissions/${submissionId}/grade/`,
                    {
                        method: 'POST',
                        body: payload
                    }
                );

                bootstrap.Modal.getInstance(
                    el('milestoneGradeModal')
                )?.hide();

                form.reset();

                form.classList.remove('was-validated');

                showToast(
                    'Milestone submission graded successfully.',
                    'success'
                );

                await loadAllAdviserData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to grade milestone submission.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // D. ACADEMIC EVALUATION SAVE / RELEASE MODE
    // --------------------------------------------------------

    el('saveAcadDraftBtn').addEventListener(
        'click',
        () => {
            academicSubmitMode = 'draft';
        }
    );

    el('releaseAcadGradeBtn').addEventListener(
        'click',
        () => {
            academicSubmitMode = 'release';
        }
    );

    el('academicEvalForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = el('academicEvalForm');

            if (!validateForm(form)) return;

            const evaluationId = Number(
                el('acadEvalRecordId').value
            );

            if (!evaluationId) {
                showToast(
                    'No academic evaluation draft is selected.',
                    'danger'
                );
                return;
            }

            const comments = el('acadFeedbackInput')
                .value.trim();

            const releasing = academicSubmitMode === 'release';

            if (releasing && !comments) {
                showToast(
                    'Overall academic feedback is required before grade release.',
                    'danger'
                );

                el('acadFeedbackInput').focus();

                return;
            }

            let scores;

            try {
                scores = collectAcademicScores(releasing);
            } catch (error) {
                showToast(error.message, 'danger');
                return;
            }

            if (!comments && scores.length === 0) {
                showToast(
                    'Provide academic comments or at least one criterion score before saving.',
                    'danger'
                );
                return;
            }

            const draftButton = el('saveAcadDraftBtn');

            const releaseButton = el('releaseAcadGradeBtn');

            draftButton.disabled = true;

            releaseButton.disabled = true;

            try {

                // Django only accepts "comments" and "scores".
                // It calculates the weighted final grade itself.
                await apiFetch(
                    `/api/auth/academic-evaluations/${evaluationId}/`,
                    {
                        method: 'PATCH',

                        body: {
                            comments,
                            scores
                        }
                    }
                );

                if (releasing) {

                    // Release endpoint takes an empty body.
                    // Django checks all evidence and computes the final grade.
                    const released = await apiFetch(
                        `/api/auth/academic-evaluations/${evaluationId}/release/`,
                        {
                            method: 'POST',
                            body: {}
                        }
                    );

                    const result = unwrapResult(released);

                    showToast(
                        `Final academic grade released: ${result.final_grade_percent}%`,
                        'success'
                    );

                } else {

                    showToast(
                        'Academic evaluation draft saved.',
                        'success'
                    );
                }

                bootstrap.Modal.getInstance(
                    el('academicEvalModal')
                )?.hide();

                await loadAllAdviserData();

            } catch (error) {

                // Keep the modal open so the Adviser can see blockers.
                const box = el('acadReleaseBlockersBox');

                const list = el('acadReleaseBlockersList');

                list.innerHTML = '';

                const item = document.createElement('li');

                item.textContent = error.message ||
                    'The academic evaluation request could not be completed.';

                list.appendChild(item);

                box.classList.remove('d-none', 'alert-success');

                box.classList.add('alert-warning');

                showToast(
                    error.message || 'Unable to save or release academic evaluation.',
                    'danger'
                );

            } finally {

                draftButton.disabled = false;

                releaseButton.disabled = !(
                    activeAcademicEvaluation?.evidence?.ready_for_release
                );
            }
        }
    );
}


// ============================================================
// 19. DISPLAY HELPERS
// ============================================================

/**
 * Safe status badge creation.
 */
function createStatusBadge(statusText) {

    const badge = document.createElement('span');

    const normalized = String(
        statusText || ''
    ).toLowerCase();

    let colorClass = 'text-bg-secondary';

    if (
        normalized.includes('approv') ||
        normalized.includes('releas') ||
        normalized.includes('finalized') ||
        normalized.includes('completed') ||
        normalized.includes('on track') ||
        normalized.includes('submitted')
    ) {

        colorClass = 'text-bg-success';

    } else if (
        normalized.includes('pend') ||
        normalized.includes('draft') ||
        normalized.includes('revision') ||
        normalized.includes('awaiting') ||
        normalized.includes('not configured')
    ) {

        colorClass = 'text-bg-warning';

    } else if (
        normalized.includes('reject') ||
        normalized.includes('critical') ||
        normalized.includes('at risk') ||
        normalized.includes('behind')
    ) {

        colorClass = 'text-bg-danger';
    }

    badge.className =
        `badge rounded-pill ${colorClass}`;

    badge.textContent = String(statusText || 'Unknown')
        .replace(/_/g, ' ')
        .replace(/\b\w/g, character => character.toUpperCase());

    return badge;
}


/**
 * Insert a table empty-state row.
 */
function appendEmptyRow(tbody, colSpan, message) {

    const row = document.createElement('tr');

    const cell = document.createElement('td');

    cell.colSpan = colSpan;

    cell.className =
        'text-center text-muted py-4';

    cell.textContent = message;

    row.appendChild(cell);

    tbody.appendChild(row);
}


/**
 * Format a date-only string without shifting it through UTC.
 */
function formatAdviserDate(value) {

    if (!value) return '--';

    const match = String(value).match(
        /^(\d{4})-(\d{2})-(\d{2})/
    );

    if (match) {

        const date = new Date(
            Number(match[1]),
            Number(match[2]) - 1,
            Number(match[3])
        );

        return date.toLocaleDateString();
    }

    const date = new Date(value);

    return Number.isNaN(date.getTime())
        ? String(value)
        : date.toLocaleDateString();
}
