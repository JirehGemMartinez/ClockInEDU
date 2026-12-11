
/**
 * CLOCKINEDU — INDUSTRY MENTOR DASHBOARD
 *
 * Phase 7 frontend integration.
 *
 * CONNECTED BACKEND COMPONENTS:
 * - Mentor dashboard service
 * - Placement API
 * - Attendance review API
 * - Daily-log review API
 * - Workplace evaluation API
 *
 * IMPORTANT RESPONSE STRUCTURE:
 *
 * dashboard.placements[] contains:
 *   placement
 *   progress
 *   risk_assessment
 *   attendance_summary
 *   daily_log_summary
 *   workplace_evaluation_summary
 *   workplace_evaluations
 *
 * The placement ID is:
 *   placementEntry.placement.id
 *
 * GLOSSARY:
 *
 * Placement entry:
 *   A Mentor-assigned internship and its associated dashboard data.
 *
 * Evaluation criterion:
 *   One institution-configured item in the workplace evaluation rubric.
 *
 * Evaluation draft:
 *   An editable workplace evaluation created by the assigned Mentor.
 *
 * EvaluationScore:
 *   The score saved against one configured criterion.
 *
 * creation_available:
 *   Backend-provided flag indicating whether a workplace evaluation
 *   can currently be created for a placement.
 */

let mentorPlacements = [];
let mentorEvaluations = [];
let mentorCharts = [];

let activeEvaluationId = null;
let activeEvaluationPlacementId = null;
let activeEvaluationCriteria = [];
let activeEvalSubmitMode = 'draft';


// ============================================================
// 1. PAGE INITIALIZATION
// ============================================================

document.addEventListener('DOMContentLoaded', async () => {
    const user = await initSessionUser('industry_mentor');

    if (!user) return;

    await loadAllMentorData();

    bindMentorEvents();
});


// ============================================================
// 2. API RESPONSE HELPERS
// ============================================================

/**
 * Unwraps the standard Django JSON response.
 *
 * Example:
 * { success: true, result: {...} }
 */
function unwrapMentorResult(payload) {
    if (!payload || typeof payload !== 'object') {
        return {};
    }

    return payload.result &&
        typeof payload.result === 'object'
        ? payload.result
        : payload;
}


/**
 * Extracts records from a Django collection response.
 *
 * Actual backend format:
 * { success: true, count: 1, results: [...] }
 */
function extractMentorList(payload) {
    const data = unwrapMentorResult(payload);

    if (Array.isArray(data)) return data;

    if (Array.isArray(data.results)) {
        return data.results;
    }

    if (Array.isArray(data.items)) {
        return data.items;
    }

    return [];
}


/**
 * Retrieves the normalized placement object from a dashboard entry.
 */
function getMentorPlacement(entry) {
    return entry?.placement || entry || {};
}


/**
 * Retrieves the Student's display name.
 *
 * The Mentor dashboard serializer provides:
 * student.id
 * student.username
 * student.display_name
 */
function getMentorStudentName(entry) {
    const placement = getMentorPlacement(entry);
    const student = placement.student || {};

    return (
        student.display_name ||
        student.full_name ||
        student.username ||
        `Trainee #${placement.id ?? 'Unknown'}`
    );
}


/**
 * Finds an HTML element by its ID.
 */
function mentorElement(id) {
    return document.getElementById(id);
}


// ============================================================
// 3. LOAD ALL MENTOR DATA
// ============================================================

/**
 * Loads the complete Mentor dashboard.
 *
 * The dashboard endpoint is authoritative for:
 * - Assigned placements.
 * - Student identity.
 * - Progress.
 * - Risk classification.
 * - Review queues.
 * - Evaluation configuration availability.
 *
 * The separate evaluation endpoint supplies full evaluation
 * details, including configured criteria and saved scores.
 */
async function loadAllMentorData() {

    const requests = await Promise.allSettled([
        apiFetch('/api/auth/dashboard/mentor/'),
        apiFetch('/api/auth/dashboard/charts/'),
        apiFetch('/api/auth/workplace-evaluations/')
    ]);

    const [
        dashboardRequest,
        chartRequest,
        evaluationRequest
    ] = requests;

    if (dashboardRequest.status !== 'fulfilled') {

        showToast(
            dashboardRequest.reason?.message ||
            'Unable to load the Mentor dashboard.',
            'danger'
        );

        return false;
    }

    const dashboard = unwrapMentorResult(
        dashboardRequest.value
    );

    // IMPORTANT:
    // The actual dashboard returns placement entries, not plain
    // InternshipPlacement objects.
    mentorPlacements = Array.isArray(dashboard.placements)
        ? dashboard.placements
        : [];

    // The evaluation list endpoint returns a "results" array.
    // These serialized evaluations contain their configured criteria
    // and previously saved scores.
    if (evaluationRequest.status === 'fulfilled') {

        mentorEvaluations = extractMentorList(
            evaluationRequest.value
        );

    } else {

        // Fallback to the dashboard's placement-level evaluation data.
        mentorEvaluations = mentorPlacements.flatMap(
            entry => entry.workplace_evaluations || []
        );

        console.warn(
            'Full workplace evaluation list unavailable:',
            evaluationRequest.reason
        );
    }

    // The dashboard explicitly supplies actionable review queues.
    const attendanceQueue =
        dashboard.review_queues?.attendance?.items || [];

    const dailyLogQueue =
        dashboard.review_queues?.daily_logs?.items || [];

    updateMentorKPIs(dashboard);

    renderAttendanceQueue(attendanceQueue);

    renderLogsQueue(dailyLogQueue);

    renderAssignedTraineesTable();

    if (chartRequest.status === 'fulfilled') {

        renderMentorCharts(
            unwrapMentorResult(chartRequest.value)
        );

    } else {

        console.warn(
            'Mentor chart request failed:',
            chartRequest.reason
        );
    }

    return true;
}


// ============================================================
// 4. KPI SUMMARY CARDS
// ============================================================

/**
 * Populates the Mentor summary cards using backend aggregates.
 *
 * Do not independently recalculate attendance approval totals.
 * The dashboard service already applies the relevant business rules.
 */
function updateMentorKPIs(dashboard) {

    const summary = dashboard.summary || {};

    const attendance = summary.attendance || {};
    const dailyLogs = summary.daily_logs || {};
    const evaluations = summary.workplace_evaluations || {};

    const assigned = Number(
        summary.assigned_placements || 0
    );

    const pendingAttendance = Number(
        attendance.pending_reviewable || 0
    );

    const pendingLogs = Number(
        dailyLogs.pending_reviewable || 0
    );

    const submittedEvaluations = Number(
        evaluations.submitted || 0
    );

    mentorElement('kpiAssignedTrainees').textContent =
        assigned;

    mentorElement('kpiPendingAttendance').textContent =
        pendingAttendance;

    mentorElement('kpiPendingLogs').textContent =
        pendingLogs;

    mentorElement('tabAttendanceBadge').textContent =
        pendingAttendance;

    mentorElement('tabLogsBadge').textContent =
        pendingLogs;

    mentorElement('kpiEvaluationsCount').textContent =
        submittedEvaluations;

    mentorElement('kpiEvaluationsSubtext').textContent =
        `${submittedEvaluations} of ${assigned} submitted`;
}


// ============================================================
// 5. ATTENDANCE REVIEW QUEUE
// ============================================================

/**
 * Renders the backend's actionable attendance review records.
 *
 * Backend fields:
 * id
 * placement_id
 * student.display_name
 * work_date
 * clock_in
 * clock_out
 * rendered_hours
 * status
 * review_endpoint
 *
 * The dashboard service only includes completed attendance
 * sessions that are pending Mentor review.
 */
function renderAttendanceQueue(records) {

    const tbody = mentorElement('mentorAttendanceBody');

    tbody.innerHTML = '';

    if (!records.length) {

        appendEmptyRow(
            tbody,
            6,
            'No attendance shifts are currently awaiting review.'
        );

        return;
    }

    records.forEach(item => {

        const row = document.createElement('tr');

        const traineeName = getMentorStudentName({
            placement: {
                id: item.placement_id,
                student: item.student
            }
        });

        // STUDENT
        const studentCell = document.createElement('td');

        studentCell.className = 'fw-semibold';
        studentCell.textContent = traineeName;

        // DATE
        const dateCell = document.createElement('td');

        dateCell.textContent = formatMentorDate(
            item.work_date
        );

        // TIME
        const timeCell = document.createElement('td');

        timeCell.className = 'small text-secondary';

        timeCell.textContent =
            `${formatMentorTime(item.clock_in)} – ` +
            `${formatMentorTime(item.clock_out)}`;

        // HOURS
        const hoursCell = document.createElement('td');

        hoursCell.textContent =
            `${Number(item.rendered_hours || 0).toFixed(2)} hrs`;

        // STATUS
        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(item.status || 'pending')
        );

        // ACTION
        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const reviewButton = document.createElement('button');

        reviewButton.type = 'button';
        reviewButton.className = 'btn btn-sm btn-primary';
        reviewButton.textContent = 'Review';

        reviewButton.addEventListener('click', () => {

            openReviewModal(
                'attendance',
                item.id,
                traineeName,
                `${formatMentorDate(item.work_date)} ` +
                `(${formatMentorTime(item.clock_in)} – ` +
                `${formatMentorTime(item.clock_out)})`
            );
        });

        actionCell.appendChild(reviewButton);

        row.append(
            studentCell,
            dateCell,
            timeCell,
            hoursCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 6. DAILY LOG REVIEW QUEUE
// ============================================================

/**
 * Renders actionable DailyLog records.
 *
 * Backend fields:
 * id
 * placement_id
 * attendance_id
 * student.display_name
 * organization
 * work_date
 * task_description
 * rendered_hours
 * status
 * review_endpoint
 */
function renderLogsQueue(records) {

    const tbody = mentorElement('mentorLogsBody');

    tbody.innerHTML = '';

    if (!records.length) {

        appendEmptyRow(
            tbody,
            5,
            'No daily task logs are currently awaiting review.'
        );

        return;
    }

    records.forEach(log => {

        const row = document.createElement('tr');

        const traineeName = getMentorStudentName({
            placement: {
                id: log.placement_id,
                student: log.student
            }
        });

        // STUDENT
        const studentCell = document.createElement('td');

        studentCell.className = 'fw-semibold';
        studentCell.textContent = traineeName;

        // DATE
        const dateCell = document.createElement('td');

        dateCell.className = 'small text-secondary';

        dateCell.textContent = formatMentorDate(
            log.work_date
        );

        // TASK
        const taskCell = document.createElement('td');

        taskCell.className = 'small';
        taskCell.style.maxWidth = '380px';

        taskCell.textContent =
            log.task_description || 'No description provided.';

        // STATUS
        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(log.status || 'pending')
        );

        // ACTION
        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const reviewButton = document.createElement('button');

        reviewButton.type = 'button';
        reviewButton.className = 'btn btn-sm btn-primary';
        reviewButton.textContent = 'Review Log';

        reviewButton.addEventListener('click', () => {

            openReviewModal(
                'daily-log',
                log.id,
                traineeName,
                log.task_description || 'No description provided.'
            );
        });

        actionCell.appendChild(reviewButton);

        row.append(
            studentCell,
            dateCell,
            taskCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 7. ASSIGNED TRAINEES AND EVALUATION TABLE
// ============================================================

/**
 * Renders the Mentor's assigned placement entries.
 *
 * CRITICAL FIX:
 *
 * Previous frontend:
 *   pl.id
 *
 * Actual backend:
 *   pl.placement.id
 *
 * The backend also provides progress and evaluation configuration
 * in separate properties of the same placement entry.
 */
function renderAssignedTraineesTable() {

    const tbody = mentorElement('mentorPlacementsBody');

    const query = mentorElement(
        'mentorTraineeSearch'
    ).value.trim().toLowerCase();

    const riskFilter = mentorElement(
        'mentorRiskFilter'
    ).value;

    tbody.innerHTML = '';

    const filtered = mentorPlacements.filter(entry => {

        const placement = getMentorPlacement(entry);

        const name = getMentorStudentName(entry).toLowerCase();

        const risk = String(
            entry.risk_assessment?.classification || 'unclassified'
        ).toLowerCase();

        const matchesSearch =
            !query || name.includes(query);

        const matchesRisk =
            riskFilter === 'all' ||
            risk.includes(riskFilter);

        return matchesSearch && matchesRisk;
    });

    if (!filtered.length) {

        appendEmptyRow(
            tbody,
            5,
            'No matching student placements found.'
        );

        return;
    }

    filtered.forEach(entry => {

        const placement = getMentorPlacement(entry);

        // Correct database-generated placement primary key.
        const placementId = Number(placement.id);

        const traineeName = getMentorStudentName(entry);

        const progress = entry.progress || {};

        const risk = entry.risk_assessment || {};

        const evaluationSummary =
            entry.workplace_evaluation_summary || {};

        const existingEval = mentorEvaluations.find(
            evaluation =>
                Number(evaluation.placement_id) === placementId
        );

        const evaluationStatus =
            existingEval?.status || 'Not Started';

        const approved = Number(
            progress.approved_hours || 0
        );

        const required = Number(
            progress.required_hours ??
            placement.required_hours ??
            0
        );

        const percentage = required > 0
            ? Math.min(100, (approved / required) * 100)
            : 0;

        const row = document.createElement('tr');

        // ----------------------------------------------------
        // STUDENT
        // ----------------------------------------------------

        const nameCell = document.createElement('td');

        nameCell.className = 'fw-semibold';
        nameCell.textContent = traineeName;

        // ----------------------------------------------------
        // APPROVED HOURS PROGRESS
        // ----------------------------------------------------

        const progressCell = document.createElement('td');

        progressCell.style.minWidth = '180px';

        const progressLabel = document.createElement('div');

        progressLabel.className =
            'small text-secondary mb-1';

        progressLabel.textContent =
            `${approved.toFixed(1)} / ${required.toFixed(1)} hrs ` +
            `(${percentage.toFixed(1)}%)`;

        const progressWrap = document.createElement('div');

        progressWrap.className = 'progress';
        progressWrap.style.height = '7px';

        const progressBar = document.createElement('div');

        progressBar.className = 'progress-bar bg-primary';
        progressBar.style.width = `${percentage}%`;

        progressWrap.appendChild(progressBar);

        progressCell.append(
            progressLabel,
            progressWrap
        );

        // ----------------------------------------------------
        // RISK CLASSIFICATION
        // ----------------------------------------------------

        const riskCell = document.createElement('td');

        const riskLabel =
            risk.label ||
            risk.classification_label ||
            risk.classification ||
            'Unclassified';

        riskCell.appendChild(
            createStatusBadge(riskLabel)
        );

        // ----------------------------------------------------
        // EVALUATION STATUS
        // ----------------------------------------------------

        const evaluationStatusCell =
            document.createElement('td');

        evaluationStatusCell.appendChild(
            createStatusBadge(evaluationStatus)
        );

        // ----------------------------------------------------
        // EVALUATION ACTION
        // ----------------------------------------------------

        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const actionButton = document.createElement('button');

        actionButton.type = 'button';
        actionButton.className = 'btn btn-sm btn-primary';

        const isReadOnly =
            Boolean(existingEval) &&
            existingEval.status !== 'draft';

        if (existingEval) {

            actionButton.textContent = isReadOnly
                ? 'View Submitted'
                : 'Continue Draft';

            actionButton.className = isReadOnly
                ? 'btn btn-sm btn-outline-secondary'
                : 'btn btn-sm btn-primary';

            actionButton.addEventListener('click', () => {

                openWorkplaceEvalModal(
                    entry,
                    existingEval,
                    isReadOnly
                );
            });

        } else if (evaluationSummary.creation_available) {

            actionButton.textContent = 'Evaluate Trainee';

            actionButton.addEventListener('click', () => {

                openWorkplaceEvalModal(
                    entry,
                    null,
                    false
                );
            });

        } else {

            actionButton.textContent = 'Rubric Not Configured';

            actionButton.disabled = true;

            actionButton.title =
                'An active institution-approved Industry Mentor rubric ' +
                'must be configured in Django Admin before evaluation.';
        }

        actionCell.appendChild(actionButton);

        row.append(
            nameCell,
            progressCell,
            riskCell,
            evaluationStatusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 8. CHART.JS INTEGRATION
// ============================================================

/**
 * Renders the backend's Chart.js-compatible datasets.
 */
function renderMentorCharts(payload) {

    mentorCharts.forEach(chart => chart.destroy());

    mentorCharts = [];

    const charts = Array.isArray(payload?.charts)
        ? payload.charts
        : [];

    if (!charts.length) return;

    const grid = mentorElement('mentorChartsGrid');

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
            spec.title || `Mentor Chart ${index + 1}`;

        const wrapper = document.createElement('div');

        wrapper.style.position = 'relative';
        wrapper.style.height = '250px';
        wrapper.style.width = '100%';

        const canvas = document.createElement('canvas');

        wrapper.appendChild(canvas);

        column.append(title, wrapper);

        grid.appendChild(column);

        if (index === 0) {

            mentorElement('mentorPrimaryChartTitle').textContent =
                spec.title || 'Trainee Hours & Risk Overview';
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

        const chart = new Chart(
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

        mentorCharts.push(chart);
    });
}


// ============================================================
// 9. ATTENDANCE AND DAILY LOG REVIEW MODAL
// ============================================================

/**
 * Opens the shared Mentor review modal.
 */
function openReviewModal(
    recordType,
    recordId,
    title,
    summary
) {

    mentorElement('reviewRecordType').value =
        recordType;

    mentorElement('reviewRecordId').value =
        recordId;

    mentorElement('mentorReviewModalLabel').textContent =
        recordType === 'attendance'
            ? 'Verify Attendance Shift'
            : 'Review Daily Task Log';

    mentorElement('reviewRecordSummaryTitle').textContent =
        title;

    mentorElement('reviewRecordSummaryBody').textContent =
        summary;

    mentorElement('reviewDecisionSelect').value =
        'approved';

    mentorElement('reviewRemarksInput').value = '';

    mentorElement('reviewRemarksInput').setCustomValidity('');

    bootstrap.Modal.getOrCreateInstance(
        mentorElement('mentorReviewModal')
    ).show();
}


// ============================================================
// 10. OPEN WORKPLACE EVALUATION
// ============================================================

/**
 * Opens an existing evaluation or creates a new draft.
 *
 * IMPORTANT:
 * The backend requires an active, configured Industry Mentor rubric.
 *
 * When an evaluation is created, the response includes:
 * - Evaluation ID.
 * - Configured criteria.
 * - Criterion weights.
 * - Maximum scores.
 * - Previously saved criterion scores.
 *
 * No hard-coded institutional criteria are generated here.
 */
async function openWorkplaceEvalModal(
    placementEntry,
    existingEval,
    readOnly
) {

    const placement = getMentorPlacement(placementEntry);

    const placementId = Number(placement.id);

    if (!Number.isInteger(placementId) || placementId <= 0) {

        showToast(
            'The assigned placement ID is missing or invalid.',
            'danger'
        );

        return;
    }

    const evaluationSummary =
        placementEntry.workplace_evaluation_summary || {};

    const traineeName =
        getMentorStudentName(placementEntry);

    const actionButton = document.querySelector(
        '#mentorPlacementsBody button:focus'
    );

    if (actionButton) actionButton.disabled = true;

    try {

        let evaluation;

        // ----------------------------------------------------
        // EXISTING EVALUATION
        // ----------------------------------------------------

        if (existingEval) {

            const detailEndpoint =
                existingEval.detail_endpoint ||
                `/api/auth/workplace-evaluations/${existingEval.id}/`;

            const response = await apiFetch(
                detailEndpoint
            );

            evaluation = unwrapMentorResult(response);

        }

        // ----------------------------------------------------
        // NEW EVALUATION DRAFT
        // ----------------------------------------------------

        else {

            if (!evaluationSummary.creation_available) {

                throw new Error(
                    'No active Industry Mentor evaluation rubric is configured. ' +
                    'Ask the System Administrator to configure the official workplace rubric first.'
                );
            }

            const creationEndpoint =
                evaluationSummary.creation_endpoint ||
                `/api/auth/placements/${placementId}/workplace-evaluations/`;

            const response = await apiFetch(
                creationEndpoint,
                {
                    method: 'POST',
                    body: {}
                }
            );

            evaluation = unwrapMentorResult(response);
        }

        if (!evaluation?.id) {

            throw new Error(
                'The backend did not return a valid workplace evaluation.'
            );
        }

        if (!Array.isArray(evaluation.criteria)) {

            throw new Error(
                'The backend did not return the configured evaluation criteria.'
            );
        }

        if (!evaluation.criteria.length) {

            throw new Error(
                'This evaluation has no configured criteria. ' +
                'The official Mentor rubric must be checked by the System Administrator.'
            );
        }

        activeEvaluationId = evaluation.id;

        activeEvaluationPlacementId = placementId;

        activeEvaluationCriteria = evaluation.criteria;

        // Populate hidden placement/evaluation IDs.
        mentorElement('evalPlacementId').value =
            placementId;

        mentorElement('evalRecordId').value =
            evaluation.id;

        // Populate Student display name.
        mentorElement('evalTraineeName').textContent =
            traineeName;

        // Render real institution-configured criteria.
        renderEvaluationCriteria(
            evaluation.criteria,
            readOnly
        );

        mentorElement('evalOverallFeedback').value =
            evaluation.comments || '';

        const form = mentorElement('workplaceEvalForm');

        form.classList.remove('was-validated');

        const finalReadOnly =
            readOnly || evaluation.status !== 'draft';

        form.querySelectorAll(
            'input, textarea'
        ).forEach(element => {

            if (
                element.id !== 'evalPlacementId' &&
                element.id !== 'evalRecordId'
            ) {
                element.disabled = finalReadOnly;
            }
        });

        mentorElement('saveEvalDraftBtn').classList.toggle(
            'd-none',
            finalReadOnly
        );

        mentorElement('submitEvalFinalBtn').classList.toggle(
            'd-none',
            finalReadOnly
        );

        activeEvalSubmitMode = 'draft';

        bootstrap.Modal.getOrCreateInstance(
            mentorElement('workplaceEvalModal')
        ).show();

    } catch (error) {

        showToast(
            error.message ||
            'Unable to open the workplace evaluation.',
            'danger'
        );

        // If the backend draft creation failed, refresh the dashboard.
        await loadAllMentorData();

    } finally {

        if (actionButton) {
            actionButton.disabled = false;
        }
    }
}


// ============================================================
// 11. DYNAMIC EVALUATION CRITERIA
// ============================================================

/**
 * Generates the score fields from the actual backend EvaluationCriterion
 * records.
 *
 * Each criterion contains:
 * id
 * name
 * description
 * weight
 * maximum_score
 * score
 * remarks
 */
function renderEvaluationCriteria(criteria, readOnly = false) {

    const container = mentorElement(
        'evalCriteriaContainer'
    );

    container.innerHTML = '';

    criteria.forEach(criterion => {

        const column = document.createElement('div');

        column.className = 'col-12 col-sm-6';

        const wrapper = document.createElement('div');

        wrapper.className = 'mb-2';

        // Criterion label.
        const label = document.createElement('label');

        label.className = 'form-label fw-semibold';

        label.textContent =
            `${criterion.name} (0–${criterion.maximum_score})`;

        // Criterion weight and description.
        const help = document.createElement('div');

        help.className = 'form-text mb-2';

        help.textContent =
            `${criterion.description || 'Workplace evaluation criterion.'} ` +
            `Weight: ${criterion.weight}%`;

        // Numeric score.
        const input = document.createElement('input');

        input.type = 'number';

        input.className = 'form-control';

        input.id = `evalCriterionScore_${criterion.id}`;

        input.dataset.criterionId = criterion.id;

        input.min = '0';

        input.max = String(criterion.maximum_score);

        input.step = '0.01';

        input.value = criterion.score ?? '';

        input.placeholder =
            `Enter score (maximum ${criterion.maximum_score})`;

        input.disabled = readOnly;

        label.htmlFor = input.id;

        // Optional individual criterion remarks.
        const remarksLabel = document.createElement('label');

        remarksLabel.className =
            'form-label small text-secondary mt-2';

        remarksLabel.htmlFor =
            `evalCriterionRemarks_${criterion.id}`;

        remarksLabel.textContent =
            'Criterion Remarks (Optional)';

        const remarks = document.createElement('textarea');

        remarks.className = 'form-control form-control-sm';

        remarks.id =
            `evalCriterionRemarks_${criterion.id}`;

        remarks.dataset.criterionId = criterion.id;

        remarks.rows = 2;

        remarks.value = criterion.remarks || '';

        remarks.disabled = readOnly;

        wrapper.append(
            label,
            help,
            input,
            remarksLabel,
            remarks
        );

        column.appendChild(wrapper);

        container.appendChild(column);
    });
}


// ============================================================
// 12. BIND MENTOR EVENTS
// ============================================================

function bindMentorEvents() {

    // --------------------------------------------------------
    // REFRESH
    // --------------------------------------------------------

    mentorElement('refreshMentorBtn').addEventListener(
        'click',
        async () => {

            const loaded = await loadAllMentorData();

            if (loaded) {
                showToast(
                    'Mentor data refreshed.',
                    'success'
                );
            }
        }
    );


    // --------------------------------------------------------
    // SEARCH AND FILTER
    // --------------------------------------------------------

    mentorElement('mentorTraineeSearch').addEventListener(
        'input',
        debounce(renderAssignedTraineesTable, 250)
    );

    mentorElement('mentorRiskFilter').addEventListener(
        'change',
        renderAssignedTraineesTable
    );


    // --------------------------------------------------------
    // EVALUATION SUBMISSION MODE
    // --------------------------------------------------------

    mentorElement('saveEvalDraftBtn').addEventListener(
        'click',
        () => {
            activeEvalSubmitMode = 'draft';
        }
    );

    mentorElement('submitEvalFinalBtn').addEventListener(
        'click',
        () => {
            activeEvalSubmitMode = 'submit';
        }
    );


    // --------------------------------------------------------
    // ATTENDANCE AND DAILY LOG REVIEW
    // --------------------------------------------------------

    mentorElement('mentorReviewForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = mentorElement('mentorReviewForm');

            const decision = mentorElement(
                'reviewDecisionSelect'
            ).value;

            const remarksInput = mentorElement(
                'reviewRemarksInput'
            );

            // Rejection requires reviewer remarks.
            remarksInput.setCustomValidity(
                decision === 'rejected' &&
                !remarksInput.value.trim()
                    ? 'Remarks are required when rejecting a record.'
                    : ''
            );

            if (!validateForm(form)) return;

            const recordType = mentorElement(
                'reviewRecordType'
            ).value;

            const recordId = Number(
                mentorElement('reviewRecordId').value
            );

            const endpoint = recordType === 'attendance'
                ? `/api/auth/attendance/${recordId}/review/`
                : `/api/auth/daily-logs/${recordId}/review/`;

            const button = mentorElement(
                'submitMentorReviewBtn'
            );

            button.disabled = true;

            try {

                // Exact backend fields:
                // decision
                // remarks
                await apiFetch(
                    endpoint,
                    {
                        method: 'POST',

                        body: {
                            decision,
                            remarks: remarksInput.value.trim()
                        }
                    }
                );

                bootstrap.Modal.getInstance(
                    mentorElement('mentorReviewModal')
                )?.hide();

                showToast(
                    'Review decision saved successfully.',
                    'success'
                );

                await loadAllMentorData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to save the review decision.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // SAVE DRAFT OR SUBMIT WORKPLACE EVALUATION
    // --------------------------------------------------------

    mentorElement('workplaceEvalForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const evaluationId = Number(activeEvaluationId);

            if (!evaluationId) {

                showToast(
                    'No valid workplace evaluation draft is selected.',
                    'danger'
                );

                return;
            }

            const comments = mentorElement(
                'evalOverallFeedback'
            ).value.trim();

            const scores = [];

            const missingCriteria = [];

            activeEvaluationCriteria.forEach(criterion => {

                const scoreInput = mentorElement(
                    `evalCriterionScore_${criterion.id}`
                );

                const remarksInput = mentorElement(
                    `evalCriterionRemarks_${criterion.id}`
                );

                const rawScore = scoreInput.value.trim();

                if (!rawScore) {

                    if (activeEvalSubmitMode === 'submit') {
                        missingCriteria.push(criterion.name);
                    }

                    return;
                }

                const score = Number(rawScore);

                if (
                    !Number.isFinite(score) ||
                    score < 0 ||
                    score > Number(criterion.maximum_score)
                ) {

                    scoreInput.setCustomValidity(
                        `Enter a score between 0 and ${criterion.maximum_score}.`
                    );

                    scoreInput.reportValidity();

                    return;
                }

                scoreInput.setCustomValidity('');

                scores.push({
                    criterion_id: Number(criterion.id),
                    score: rawScore,
                    remarks: remarksInput.value.trim()
                });
            });

            // Final submission requires all active criteria.
            if (activeEvalSubmitMode === 'submit') {

                if (!comments) {

                    showToast(
                        'Overall evaluation comments are required before submission.',
                        'danger'
                    );

                    mentorElement(
                        'evalOverallFeedback'
                    ).focus();

                    return;
                }

                if (missingCriteria.length) {

                    showToast(
                        'Complete every evaluation criterion before submitting: ' +
                        missingCriteria.join(', '),
                        'danger'
                    );

                    return;
                }
            }

            const draftButton = mentorElement(
                'saveEvalDraftBtn'
            );

            const submitButton = mentorElement(
                'submitEvalFinalBtn'
            );

            draftButton.disabled = true;
            submitButton.disabled = true;

            try {

                // ------------------------------------------------
                // A. SAVE EVALUATION DRAFT
                // ------------------------------------------------

                // Exact backend update fields:
                // comments
                // scores: [{ criterion_id, score, remarks }]
                await apiFetch(
                    `/api/auth/workplace-evaluations/${evaluationId}/`,
                    {
                        method: 'PATCH',

                        body: {
                            comments,
                            scores
                        }
                    }
                );

                // ------------------------------------------------
                // B. SUBMIT FINAL EVALUATION
                // ------------------------------------------------

                if (activeEvalSubmitMode === 'submit') {

                    await apiFetch(
                        `/api/auth/workplace-evaluations/${evaluationId}/submit/`,
                        {
                            method: 'POST',
                            body: {}
                        }
                    );

                    showToast(
                        'Workplace evaluation submitted to the Faculty Adviser.',
                        'success'
                    );

                } else {

                    showToast(
                        'Workplace evaluation draft saved.',
                        'success'
                    );
                }

                bootstrap.Modal.getInstance(
                    mentorElement('workplaceEvalModal')
                )?.hide();

                await loadAllMentorData();

            } catch (error) {

                showToast(
                    error.message ||
                    'Unable to save the workplace evaluation.',
                    'danger'
                );

            } finally {

                draftButton.disabled = false;
                submitButton.disabled = false;
            }
        }
    );
}


// ============================================================
// 13. STATUS AND DISPLAY HELPERS
// ============================================================

/**
 * Returns true only for records awaiting a Mentor decision.
 */
function isPendingStatus(status) {

    return String(status || '').toLowerCase() === 'pending';
}


/**
 * Creates a Bootstrap status badge safely.
 */
function createStatusBadge(statusText) {

    const badge = document.createElement('span');

    const normalized = String(
        statusText || ''
    ).toLowerCase();

    let colorClass = 'text-bg-secondary';

    if (
        normalized.includes('approv') ||
        normalized.includes('submit') ||
        normalized.includes('track') ||
        normalized.includes('complet')
    ) {

        colorClass = 'text-bg-success';

    } else if (
        normalized.includes('pend') ||
        normalized.includes('draft') ||
        normalized.includes('revision')
    ) {

        colorClass = 'text-bg-warning';

    } else if (
        normalized.includes('reject') ||
        normalized.includes('risk') ||
        normalized.includes('behind') ||
        normalized.includes('cancel')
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
 * Creates a full-width empty table message.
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
 * Formats an ISO datetime using the browser's local time.
 */
function formatMentorTime(value) {

    if (!value) return '--';

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleTimeString(
        [],
        {
            hour: '2-digit',
            minute: '2-digit'
        }
    );
}


/**
 * Formats YYYY-MM-DD as a local date without UTC day shifting.
 */
function formatMentorDate(value) {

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
