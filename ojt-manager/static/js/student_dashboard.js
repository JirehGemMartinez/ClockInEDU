
/**
 * CLOCKINEDU — STUDENT DASHBOARD FRONTEND
 *
 * PURPOSE:
 * Connect the Student Trainee dashboard to the existing Django APIs.
 *
 * BACKEND RESPONSE CONTRACT:
 * Dashboard:
 *   { success: true, result: { summary, placements } }
 *
 * List endpoints:
 *   { success: true, count, results: [...] }
 *
 * Write operations:
 *   Clock In:        placement_id
 *   Daily Log:       attendance_id, task_description
 *   Weekly Report:   placement_id, week_start, week_end, pdf_file
 *   Milestone:       submission_notes and/or document
 *
 * GLOSSARY:
 *
 * Response envelope:
 *   The outer JSON object returned by a Django view.
 *
 * Placement entry:
 *   One placement and its associated progress, reports and milestones.
 *
 * FormData:
 *   Browser object used for multipart form submissions and file uploads.
 *
 * Progress service:
 *   Django service responsible for calculating authoritative OJT hours.
 */

let activeAttendanceId = null;
let activePlacementId = null;
let activePlacementEntry = null;
let chartInstances = [];

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const API_ROOT = '/api/auth';


// ============================================================
// 1. PAGE INITIALIZATION
// ============================================================

/**
 * Initializes the Student dashboard after verifying the logged-in role.
 */
document.addEventListener('DOMContentLoaded', async () => {
    const user = await initSessionUser('student');

    if (!user) return;

    await loadAllStudentData();
    bindStudentActions();
});


// ============================================================
// 2. RESPONSE HELPERS
// ============================================================

/**
 * Extracts the inner result from the standard Django response envelope.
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
 * Extracts records from Django's actual list response:
 *
 * {
 *   "success": true,
 *   "count": 12,
 *   "results": [...]
 * }
 */
function extractList(payload) {
    const data = unwrapResult(payload);

    if (Array.isArray(data)) return data;
    if (Array.isArray(data.results)) return data.results;
    if (Array.isArray(data.items)) return data.items;

    return [];
}


/**
 * Selects the active placement from dashboard.placements.
 */
function getActivePlacementEntry(dashboard) {
    const placements = Array.isArray(dashboard?.placements)
        ? dashboard.placements
        : [];

    return placements.find(
        entry => entry?.placement?.status === 'active'
    ) || placements[0] || null;
}


/**
 * Retrieves an HTML element by its ID.
 */
function getElement(id) {
    return document.getElementById(id);
}


/**
 * Filters a collection to the currently selected placement.
 */
function filterForActivePlacement(records) {
    if (!activePlacementId) return [];

    return records.filter(record =>
        Number(record.placement_id) === activePlacementId
    );
}


// ============================================================
// 3. LOAD STUDENT DASHBOARD DATA
// ============================================================

/**
 * Retrieves the Student dashboard, charts and individual records.
 *
 * Requests run concurrently using Promise.allSettled().
 *
 * One failed secondary request will not prevent the other
 * successfully retrieved dashboard sections from rendering.
 */
async function loadAllStudentData() {

    const requests = await Promise.allSettled([
        apiFetch(`${API_ROOT}/dashboard/student/`),
        apiFetch(`${API_ROOT}/dashboard/charts/`),
        apiFetch(`${API_ROOT}/attendance/`),
        apiFetch(`${API_ROOT}/daily-logs/`),
        apiFetch(`${API_ROOT}/weekly-reports/`),
        apiFetch(`${API_ROOT}/milestones/`)
    ]);

    const [
        dashboardResult,
        chartResult,
        attendanceResult,
        dailyLogResult,
        weeklyReportResult,
        milestoneResult
    ] = requests;

    // Dashboard response is the primary source of placement information.
    if (dashboardResult.status !== 'fulfilled') {
        showToast(
            dashboardResult.reason?.message ||
            'Unable to load the Student dashboard.',
            'danger'
        );

        return false;
    }

    const dashboard = unwrapResult(dashboardResult.value);

    activePlacementEntry = getActivePlacementEntry(dashboard);

    activePlacementId =
        Number(activePlacementEntry?.placement?.id) || null;

    // Extract the individual collections.
    const attendance = attendanceResult.status === 'fulfilled'
        ? extractList(attendanceResult.value)
        : [];

    const dailyLogs = dailyLogResult.status === 'fulfilled'
        ? extractList(dailyLogResult.value)
        : [];

    const weeklyReports = weeklyReportResult.status === 'fulfilled'
        ? extractList(weeklyReportResult.value)
        : [];

    const attendanceRecords = filterForActivePlacement(attendance);
    const dailyLogRecords = filterForActivePlacement(dailyLogs);
    const weeklyReportRecords = filterForActivePlacement(weeklyReports);

    // Milestone submission history is included in the complete
    // Student dashboard aggregation, not the plain milestone list.
    const dashboardMilestones = Array.isArray(
        activePlacementEntry?.milestones
    )
        ? activePlacementEntry.milestones
        : [];

    const milestoneRecords = dashboardMilestones.length
        ? dashboardMilestones
        : filterForActivePlacement(
            milestoneResult.status === 'fulfilled'
                ? extractList(milestoneResult.value)
                : []
        );

    // The dashboard also supplies the five most recent weekly reports.
    const reportRecords = weeklyReportRecords.length
        ? weeklyReportRecords
        : (activePlacementEntry?.recent_weekly_reports || []);

    // Render each dashboard section.
    renderPlacementAndKPIs(
        dashboard,
        activePlacementEntry
    );

    syncClockButtons(attendanceRecords);

    renderLogsAndAttendanceTable(
        attendanceRecords,
        dailyLogRecords
    );

    renderWeeklyReportsTable(reportRecords);

    renderMilestonesTable(milestoneRecords);

    // Chart API already supplies Chart.js-compatible datasets.
    if (chartResult.status === 'fulfilled') {
        renderStudentCharts(
            unwrapResult(chartResult.value)
        );
    } else {
        console.error(
            'Chart request failed:',
            chartResult.reason
        );
    }

    // Record secondary endpoint failures for debugging.
    const failures = [
        ['Attendance', attendanceResult],
        ['Daily Logs', dailyLogResult],
        ['Weekly Reports', weeklyReportResult],
        ['Milestones', milestoneResult]
    ].filter(([, result]) => result.status === 'rejected');

    if (failures.length) {
        console.warn(
            'Some Student dashboard requests failed:',
            failures
        );
    }

    return true;
}


// ============================================================
// 4. PLACEMENT AND KPI CARDS
// ============================================================

/**
 * Reads the actual Phase 7 dashboard structure:
 *
 * dashboard.summary
 * dashboard.placements[0].placement
 * dashboard.placements[0].progress
 *
 * It does not independently calculate OJT hours.
 */
function renderPlacementAndKPIs(dashboard, placementEntry) {

    const placement = placementEntry?.placement || {};

    const progress =
        placementEntry?.progress ||
        dashboard?.summary?.hours ||
        {};

    // --------------------------------------------------------
    // PLACEMENT BANNER
    // --------------------------------------------------------

    const companyElement = getElement('placementCompanyName');
    const statusElement = getElement('placementStatusBadge');
    const scheduleElement = getElement('placementScheduleText');
    const supervisorElement = getElement('placementSupervisorInfo');

    if (!placementEntry) {

        companyElement.textContent = 'No Active OJT Placement';
        statusElement.textContent = 'No placement';
        scheduleElement.textContent = '';

        supervisorElement.textContent =
            'Please contact your System Administrator about your placement assignment.';

    } else {

        // Backend field: placement.organization
        companyElement.textContent =
            placement.organization || 'Active OJT Placement';

        statusElement.textContent =
            formatLabel(placement.status || 'active');

        scheduleElement.textContent = placement.start_date
            ? `${formatDate(placement.start_date)} to ${formatDate(placement.end_date)}`
            : '';

        // Backend fields are serialized User objects.
        const mentor =
            placement.industry_mentor?.display_name ||
            placement.industry_mentor?.username ||
            'Assigned Mentor';

        const adviser =
            placement.faculty_adviser?.display_name ||
            placement.faculty_adviser?.username ||
            'Assigned Adviser';

        supervisorElement.textContent =
            `Industry Mentor: ${mentor} · Faculty Adviser: ${adviser}`;
    }

    // --------------------------------------------------------
    // HOURS AND PROGRESS
    // --------------------------------------------------------

    const approved = Number(
        progress.approved_hours ?? progress.approved ?? 0
    );

    const pending = Number(
        progress.pending_hours ?? progress.pending ?? 0
    );

    const required = Number(
        progress.required_hours ??
        progress.required ??
        placement.required_hours ??
        0
    );

    const remaining = Number(
        progress.remaining_hours ??
        progress.remaining ??
        Math.max(0, required - approved)
    );

    const percentage = Number(
        progress.completion_percentage ?? 0
    );

    const safePercentage = Number.isFinite(percentage)
        ? Math.max(0, Math.min(100, percentage))
        : 0;

    getElement('kpiApprovedHours').textContent =
        approved.toFixed(1);

    getElement('kpiRequiredHours').textContent =
        `of ${required.toFixed(1)} required hours`;

    getElement('kpiPendingHours').textContent =
        pending.toFixed(1);

    getElement('kpiRemainingHours').textContent =
        remaining.toFixed(1);

    // Risk classification remains unclassified unless valid
    // institution-approved configuration exists.
    getElement('kpiRiskStatus').textContent =
        'Unclassified';

    // Only grades returned by the backend as released are displayed.
    const releasedEvaluations = Array.isArray(
        placementEntry?.released_academic_evaluations
    )
        ? placementEntry.released_academic_evaluations
        : [];

    const latestGrade = releasedEvaluations[0] || null;

    const gradeText = latestGrade?.final_grade_percent != null
        ? `Final Grade: ${latestGrade.final_grade_percent}%`
        : 'Final Grade: Pending Release';

    getElement('kpiGradeStatus').textContent = gradeText;

    // Progress bar.
    getElement('progressPercentLabel').textContent =
        `${safePercentage.toFixed(1)}%`;

    getElement('hoursProgressBar').style.width =
        `${safePercentage}%`;

    getElement('hoursProgressBarContainer').setAttribute(
        'aria-valuenow',
        safePercentage.toFixed(1)
    );

    // Prevent Clock In without an active placement.
    getElement('clockInBtn').disabled = !activePlacementId;
}


// ============================================================
// 5. CLOCK-IN / CLOCK-OUT DISPLAY
// ============================================================

/**
 * Finds an attendance session that has clocked in but not clocked out.
 */
function syncClockButtons(attendance) {

    const openShift = attendance.find(
        record => record.clock_in && !record.clock_out
    ) || null;

    const clockInButton = getElement('clockInBtn');
    const clockOutButton = getElement('clockOutBtn');
    const shiftLabel = getElement('activeShiftLabel');

    if (openShift) {

        activeAttendanceId = openShift.id;

        clockInButton.classList.add('d-none');
        clockOutButton.classList.remove('d-none');

        shiftLabel.textContent =
            `Clocked in since ${formatTime(openShift.clock_in)}`;

        shiftLabel.className =
            'fw-semibold small text-success';

    } else {

        activeAttendanceId = null;

        clockOutButton.classList.add('d-none');
        clockInButton.classList.remove('d-none');

        clockInButton.disabled = !activePlacementId;

        shiftLabel.textContent = 'Not clocked in';

        shiftLabel.className =
            'fw-semibold small text-secondary';
    }
}


// ============================================================
// 6. ATTENDANCE AND DAILY LOG TABLE
// ============================================================

/**
 * Joins Attendance and DailyLog by work_date.
 *
 * IMPORTANT:
 * The actual DailyLog serializer provides work_date.
 * It does not expose attendance_id.
 */
function renderLogsAndAttendanceTable(attendance, dailyLogs) {

    const tbody = getElement('dailyLogsTableBody');
    const attendanceSelect = getElement('logAttendanceSelect');

    tbody.innerHTML = '';
    attendanceSelect.innerHTML = '';

    const placeholder = document.createElement('option');

    placeholder.value = '';
    placeholder.textContent =
        'Select a completed attendance shift...';

    attendanceSelect.appendChild(placeholder);

    // Create a lookup table using the shared work_date field.
    const logsByDate = new Map();

    dailyLogs.forEach(log => {
        if (log.work_date) {
            logsByDate.set(log.work_date, log);
        }
    });

    // Add completed attendance shifts without a daily log
    // to the daily-log submission dropdown.
    attendance.forEach(record => {

        const hasLog = logsByDate.has(record.work_date);

        if (record.clock_out && !hasLog) {

            const option = document.createElement('option');

            option.value = record.id;

            option.textContent =
                `${formatDate(record.work_date)} ` +
                `(${formatTime(record.clock_in)} – ${formatTime(record.clock_out)})`;

            attendanceSelect.appendChild(option);
        }
    });

    // Join attendance and daily logs.
    const rows = attendance.map(record => ({
        attendance: record,
        log: logsByDate.get(record.work_date) || null
    }));

    // Preserve daily logs that do not have a matching attendance row.
    const attendanceDates = new Set(
        attendance.map(record => record.work_date)
    );

    dailyLogs.forEach(log => {

        if (!attendanceDates.has(log.work_date)) {
            rows.push({
                attendance: null,
                log
            });
        }
    });

    rows.sort((a, b) => {

        const dateA =
            a.attendance?.work_date || a.log?.work_date || '';

        const dateB =
            b.attendance?.work_date || b.log?.work_date || '';

        return dateB.localeCompare(dateA);
    });

    if (!rows.length) {
        appendEmptyRow(
            tbody,
            5,
            'No attendance or daily log entries recorded yet.'
        );

        return;
    }

    rows.forEach(({ attendance: record, log }) => {

        const row = document.createElement('tr');

        const workDate =
            record?.work_date || log?.work_date;

        // DATE
        const dateCell = document.createElement('td');

        dateCell.className = 'fw-semibold';
        dateCell.textContent = formatDate(workDate);

        // TIME IN / OUT
        const timeCell = document.createElement('td');

        timeCell.className = 'small text-secondary';

        timeCell.textContent = record?.clock_in
            ? `${formatTime(record.clock_in)} – ${
                record.clock_out
                    ? formatTime(record.clock_out)
                    : 'In Progress'
            }`
            : 'No attendance record';

        // HOURS
        const hoursCell = document.createElement('td');

        const hours = record?.rendered_hours;

        hoursCell.textContent = hours != null
            ? `${Number(hours).toFixed(2)} hrs`
            : '--';

        // TASK SUMMARY
        const taskCell = document.createElement('td');

        taskCell.className = 'small';
        taskCell.style.maxWidth = '340px';

        taskCell.textContent =
            log?.task_description || 'No daily log submitted yet';

        // STATUS
        const statusCell = document.createElement('td');

        const statusContainer = document.createElement('div');

        statusContainer.className =
            'd-flex flex-column align-items-start gap-1';

        if (record) {
            statusContainer.appendChild(
                createStatusBadge(`Attendance: ${record.status}`)
            );
        }

        if (log) {
            statusContainer.appendChild(
                createStatusBadge(`Daily Log: ${log.status}`)
            );
        } else {
            statusContainer.appendChild(
                createStatusBadge('Daily Log: Not Submitted')
            );
        }

        statusCell.appendChild(statusContainer);

        row.append(
            dateCell,
            timeCell,
            hoursCell,
            taskCell,
            statusCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 7. WEEKLY REPORT TABLE
// ============================================================

/**
 * Uses the actual WeeklyReport serializer fields:
 *
 * id
 * week_start
 * week_end
 * uploaded_at
 * status
 * reviewer_remarks
 * download_endpoint
 */
function renderWeeklyReportsTable(reports) {

    const tbody = getElement('weeklyReportsTableBody');

    tbody.innerHTML = '';

    if (!reports.length) {
        appendEmptyRow(
            tbody,
            4,
            'No weekly PDF reports uploaded yet.'
        );

        return;
    }

    reports.forEach(report => {

        const row = document.createElement('tr');

        // REPORTING WEEK
        const weekCell = document.createElement('td');

        weekCell.className = 'fw-semibold';

        weekCell.textContent =
            `${formatDate(report.week_start)} – ${formatDate(report.week_end)}`;

        // SUBMISSION DATE
        const submittedCell = document.createElement('td');

        submittedCell.className = 'small text-secondary';
        submittedCell.textContent = formatDate(report.uploaded_at);

        // STATUS
        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(report.status || 'submitted')
        );

        if (report.reviewer_remarks) {

            const remarks = document.createElement('div');

            remarks.className = 'small text-muted mt-1';
            remarks.textContent = report.reviewer_remarks;

            statusCell.appendChild(remarks);
        }

        // PROTECTED DOWNLOAD
        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const download = document.createElement('a');

        download.href =
            report.download_endpoint ||
            `${API_ROOT}/weekly-reports/${report.id}/download/`;

        download.className = 'btn btn-sm btn-outline-primary';
        download.textContent = 'PDF';

        download.setAttribute(
            'aria-label',
            `Download weekly report ${report.id}`
        );

        actionCell.appendChild(download);

        row.append(
            weekCell,
            submittedCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 8. MILESTONE TABLE
// ============================================================

/**
 * Uses the complete Student dashboard milestone data.
 *
 * The plain GET /milestones/ endpoint does not include submission
 * history. The dashboard service supplies:
 *
 * latest_submission
 * submission_attempt_count
 * submission_history
 */
function renderMilestonesTable(milestones) {

    const tbody = getElement('milestonesTableBody');

    tbody.innerHTML = '';

    if (!milestones.length) {
        appendEmptyRow(
            tbody,
            4,
            'No milestones assigned yet.'
        );

        return;
    }

    milestones.forEach(milestone => {

        const row = document.createElement('tr');

        const latest =
            milestone.latest_submission || null;

        // MILESTONE TITLE
        const titleCell = document.createElement('td');

        titleCell.className = 'fw-semibold';

        titleCell.textContent =
            milestone.title || `Milestone #${milestone.id}`;

        // DUE DATE
        const dueCell = document.createElement('td');

        dueCell.className = 'small text-secondary';
        dueCell.textContent = formatDate(milestone.due_date);

        // STATUS / SCORE
        const statusCell = document.createElement('td');

        statusCell.appendChild(
            createStatusBadge(`Milestone: ${milestone.status || 'open'}`)
        );

        if (latest) {

            statusCell.appendChild(
                createStatusBadge(`Submission: ${latest.status}`)
            );

            if (latest.score !== null && latest.score !== undefined) {

                const score = document.createElement('div');

                score.className = 'small text-muted mt-1';

                score.textContent =
                    `Score: ${latest.score}/${latest.maximum_score ?? 100}`;

                statusCell.appendChild(score);
            }

            const attempt = document.createElement('div');

            attempt.className = 'small text-muted';

            attempt.textContent =
                `Attempt ${latest.attempt_number} of ${milestone.submission_attempt_count}`;

            statusCell.appendChild(attempt);

            if (latest.feedback) {

                const feedback = document.createElement('div');

                feedback.className = 'small text-muted mt-1';
                feedback.textContent = latest.feedback;

                statusCell.appendChild(feedback);
            }
        }

        // SUBMISSION ACTION
        const actionCell = document.createElement('td');

        actionCell.className = 'text-end';

        const canSubmit =
            milestone.status === 'open' &&
            (
                !latest ||
                latest.status === 'revision_requested'
            );

        if (canSubmit) {

            const button = document.createElement('button');

            button.type = 'button';
            button.className = 'btn btn-sm btn-primary';

            button.textContent = latest ? 'Resubmit' : 'Submit';

            button.addEventListener(
                'click',
                () => openMilestoneModal(milestone)
            );

            actionCell.appendChild(button);

        } else {

            const closed = document.createElement('span');

            closed.className = 'small text-muted';

            closed.textContent =
                milestone.status === 'completed'
                    ? 'Completed'
                    : (
                        latest?.status === 'pending'
                            ? 'Awaiting review'
                            : 'Not available'
                    );

            actionCell.appendChild(closed);
        }

        row.append(
            titleCell,
            dueCell,
            statusCell,
            actionCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 9. CHART.JS INTEGRATION
// ============================================================

/**
 * Renders chart data returned by:
 * GET /api/auth/dashboard/charts/
 *
 * Django provides the chart type, labels and numeric values.
 * The frontend handles visual presentation only.
 */
function renderStudentCharts(payload) {

    chartInstances.forEach(chart => chart.destroy());

    chartInstances = [];

    const charts = Array.isArray(payload?.charts)
        ? payload.charts
        : [];

    if (!charts.length) return;

    const grid = getElement('chartsGrid');

    grid.innerHTML = '';

    const palette = [
        '#2563eb',
        '#059669',
        '#d97706',
        '#7c3aed',
        '#0891b2'
    ];

    charts.forEach((chartSpec, index) => {

        const column = document.createElement('div');

        column.className =
            charts.length > 1
                ? 'col-12 col-lg-6'
                : 'col-12';

        const title = document.createElement('h4');

        title.className = 'h6 fw-semibold mb-2';

        title.textContent =
            chartSpec.title || `Analytics Chart ${index + 1}`;

        const wrapper = document.createElement('div');

        wrapper.style.position = 'relative';
        wrapper.style.height = '260px';
        wrapper.style.width = '100%';

        const canvas = document.createElement('canvas');

        wrapper.appendChild(canvas);

        column.append(title, wrapper);

        grid.appendChild(column);

        if (index === 0) {

            getElement('primaryChartTitle').textContent =
                chartSpec.title || 'Rendered Hours & Activity Trend';
        }

        const datasets = (
            chartSpec.data?.datasets || []
        ).map((dataset, datasetIndex) => ({

            ...dataset,

            backgroundColor: dataset.backgroundColor ||
                (
                    chartSpec.type === 'doughnut' ||
                    chartSpec.type === 'pie'
                        ? palette
                        : 'rgba(37, 99, 235, 0.16)'
                ),

            borderColor:
                dataset.borderColor ||
                palette[datasetIndex % palette.length],

            borderWidth: 2,
            tension: 0.3,
            fill: chartSpec.type === 'line'
        }));

        const chart = new Chart(
            canvas.getContext('2d'),
            {
                type: chartSpec.type || 'bar',

                data: {
                    labels: chartSpec.data?.labels || [],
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

        chartInstances.push(chart);
    });
}


// ============================================================
// 10. BUTTONS AND FORM SUBMISSIONS
// ============================================================

/**
 * Connects the Student interface to the actual Django POST endpoints.
 */
function bindStudentActions() {

    // --------------------------------------------------------
    // REFRESH DASHBOARD
    // --------------------------------------------------------

    getElement('refreshDashboardBtn').addEventListener(
        'click',
        async () => {

            const loaded = await loadAllStudentData();

            if (loaded) {
                showToast('Dashboard data refreshed.', 'success');
            }
        }
    );


    // --------------------------------------------------------
    // CLOCK IN
    // --------------------------------------------------------

    /**
     * Backend requires:
     * { placement_id: number }
     *
     * The previous frontend sent an empty JSON body.
     */
    getElement('clockInBtn').addEventListener(
        'click',
        async () => {

            if (!activePlacementId) {

                showToast(
                    'No active internship placement is available.',
                    'danger'
                );

                return;
            }

            const button = getElement('clockInBtn');

            button.disabled = true;

            try {

                await apiFetch(
                    `${API_ROOT}/attendance/clock-in/`,
                    {
                        method: 'POST',

                        body: {
                            placement_id: activePlacementId
                        }
                    }
                );

                showToast(
                    'Clocked in successfully!',
                    'success'
                );

                await loadAllStudentData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to clock in.',
                    'danger'
                );

            } finally {

                button.disabled = !activePlacementId;
            }
        }
    );


    // --------------------------------------------------------
    // CLOCK OUT
    // --------------------------------------------------------

    /**
     * Attendance ID is supplied through the URL.
     */
    getElement('clockOutBtn').addEventListener(
        'click',
        async () => {

            if (!activeAttendanceId) return;

            const button = getElement('clockOutBtn');

            button.disabled = true;

            try {

                await apiFetch(
                    `${API_ROOT}/attendance/${activeAttendanceId}/clock-out/`,
                    {
                        method: 'POST',
                        body: {}
                    }
                );

                showToast(
                    'Clocked out successfully. Shift recorded.',
                    'success'
                );

                await loadAllStudentData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to clock out.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // DAILY LOG SUBMISSION
    // --------------------------------------------------------

    /**
     * Actual backend fields:
     * attendance_id
     * task_description
     *
     * Learnings/blockers are appended to task_description because
     * the DailyLog API has one activity-description field.
     */
    getElement('dailyLogForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = getElement('dailyLogForm');

            if (!validateForm(form)) return;

            const attendanceId = Number(
                getElement('logAttendanceSelect').value
            );

            const tasks = getElement('logTasksInput').value.trim();

            const learnings = getElement('logLearningsInput').value.trim();

            const taskDescription = learnings
                ? `${tasks}\n\nKey learnings / blockers:\n${learnings}`
                : tasks;

            const button = getElement('submitDailyLogBtn');

            button.disabled = true;

            try {

                await apiFetch(
                    `${API_ROOT}/daily-logs/`,
                    {
                        method: 'POST',

                        body: {
                            attendance_id: attendanceId,
                            task_description: taskDescription
                        }
                    }
                );

                bootstrap.Modal.getInstance(
                    getElement('dailyLogModal')
                )?.hide();

                form.reset();
                form.classList.remove('was-validated');

                showToast(
                    'Daily task log submitted!',
                    'success'
                );

                await loadAllStudentData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to submit daily log.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // WEEKLY PDF REPORT SUBMISSION
    // --------------------------------------------------------

    /**
     * Actual backend multipart fields:
     * placement_id
     * week_start
     * week_end
     * pdf_file
     *
     * week_end is calculated as six calendar days after week_start.
     */
    getElement('weeklyReportForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = getElement('weeklyReportForm');

            if (!validateForm(form)) return;

            if (!activePlacementId) {

                showToast(
                    'No active internship placement is available.',
                    'danger'
                );

                return;
            }

            const startDate = getElement('reportWeekStart').value;

            const file = getElement('reportPdfFile').files[0];

            if (
                !file ||
                !file.name.toLowerCase().endsWith('.pdf') ||
                file.size > MAX_FILE_BYTES
            ) {

                getElement('reportPdfFile').setCustomValidity(
                    'Choose a PDF file no larger than 10 MB.'
                );

                form.classList.add('was-validated');

                getElement('reportPdfFile').reportValidity();

                return;
            }

            getElement('reportPdfFile').setCustomValidity('');

            if (!startDate) {

                showToast(
                    'Select the reporting week start date.',
                    'danger'
                );

                return;
            }

            const endDate = addDaysToIsoDate(startDate, 6);

            const formData = new FormData();

            formData.append(
                'placement_id',
                String(activePlacementId)
            );

            formData.append('week_start', startDate);
            formData.append('week_end', endDate);

            formData.append(
                'pdf_file',
                file,
                file.name
            );

            const button = getElement('submitWeeklyReportBtn');

            button.disabled = true;

            try {

                await apiFetch(
                    `${API_ROOT}/weekly-reports/`,
                    {
                        method: 'POST',
                        body: formData
                    }
                );

                bootstrap.Modal.getInstance(
                    getElement('weeklyReportModal')
                )?.hide();

                form.reset();
                form.classList.remove('was-validated');

                showToast(
                    'Weekly PDF report uploaded!',
                    'success'
                );

                await loadAllStudentData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to upload weekly report.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );


    // --------------------------------------------------------
    // MILESTONE SUBMISSION
    // --------------------------------------------------------

    /**
     * Actual backend URL:
     * /api/auth/milestones/<milestone_id>/submissions/
     *
     * Actual multipart fields:
     * submission_notes (optional)
     * document (optional)
     *
     * Student must provide notes, a document, or both.
     * The milestone ID belongs in the URL, not in the POST body.
     */
    getElement('milestoneSubmitForm').addEventListener(
        'submit',
        async event => {

            event.preventDefault();

            const form = getElement('milestoneSubmitForm');

            if (!validateForm(form)) return;

            const milestoneId = Number(
                getElement('submissionMilestoneId').value
            );

            const notes = getElement('submissionNotes').value.trim();

            const file =
                getElement('submissionFile').files[0] || null;

            if (!milestoneId) {

                showToast(
                    'The selected milestone is invalid.',
                    'danger'
                );

                return;
            }

            if (!notes && !file) {

                showToast(
                    'Provide submission notes, a document, or both.',
                    'danger'
                );

                return;
            }

            if (file && file.size > MAX_FILE_BYTES) {

                getElement('submissionFile').setCustomValidity(
                    'The file must not exceed 10 MB.'
                );

                form.classList.add('was-validated');

                getElement('submissionFile').reportValidity();

                return;
            }

            getElement('submissionFile').setCustomValidity('');

            const formData = new FormData();

            if (notes) {
                formData.append('submission_notes', notes);
            }

            if (file) {
                formData.append('document', file, file.name);
            }

            const button = getElement('submitMilestoneBtn');

            button.disabled = true;

            try {

                await apiFetch(
                    `${API_ROOT}/milestones/${milestoneId}/submissions/`,
                    {
                        method: 'POST',
                        body: formData
                    }
                );

                bootstrap.Modal.getInstance(
                    getElement('milestoneSubmitModal')
                )?.hide();

                form.reset();
                form.classList.remove('was-validated');

                showToast(
                    'Milestone deliverable submitted!',
                    'success'
                );

                await loadAllStudentData();

            } catch (error) {

                showToast(
                    error.message || 'Unable to submit milestone.',
                    'danger'
                );

            } finally {

                button.disabled = false;
            }
        }
    );
}


// ============================================================
// 11. MILESTONE MODAL
// ============================================================

/**
 * Opens the milestone submission modal for the selected milestone.
 */
function openMilestoneModal(milestone) {

    const form = getElement('milestoneSubmitForm');

    form.reset();
    form.classList.remove('was-validated');

    getElement('submissionMilestoneId').value = milestone.id;

    getElement('submissionMilestoneTitle').textContent =
        milestone.title || `Milestone #${milestone.id}`;

    bootstrap.Modal.getOrCreateInstance(
        getElement('milestoneSubmitModal')
    ).show();
}


// ============================================================
// 12. FORMATTING AND DISPLAY HELPERS
// ============================================================

/**
 * Creates a status badge using textContent for safe rendering.
 */
function createStatusBadge(statusText) {

    const badge = document.createElement('span');

    const normalized = String(statusText || '').toLowerCase();

    let colorClass = 'text-bg-secondary';

    if (
        normalized.includes('approv') ||
        normalized.includes('complet')
    ) {

        colorClass = 'text-bg-success';

    } else if (
        normalized.includes('pend') ||
        normalized.includes('revision') ||
        normalized.includes('submit')
    ) {

        colorClass = 'text-bg-warning';

    } else if (
        normalized.includes('reject') ||
        normalized.includes('cancel')
    ) {

        colorClass = 'text-bg-danger';
    }

    badge.className = `badge rounded-pill ${colorClass}`;
    badge.textContent = formatLabel(statusText);

    return badge;
}


/**
 * Inserts an empty-state message into a table.
 */
function appendEmptyRow(tbody, colSpan, message) {

    const row = document.createElement('tr');
    const cell = document.createElement('td');

    cell.colSpan = colSpan;
    cell.className = 'text-center text-muted py-4';
    cell.textContent = message;

    row.appendChild(cell);
    tbody.appendChild(row);
}


/**
 * Converts snake_case values into readable labels.
 */
function formatLabel(value) {

    return String(value || '')
        .replace(/_/g, ' ')
        .replace(/\b\w/g, character => character.toUpperCase());
}


/**
 * Formats an ISO datetime into the browser's local time.
 */
function formatTime(value) {

    if (!value) return '--';

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit'
    });
}


/**
 * Formats YYYY-MM-DD without converting the date through UTC.
 */
function formatDate(value) {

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


/**
 * Adds calendar days to a YYYY-MM-DD date.
 */
function addDaysToIsoDate(value, days) {

    const [year, month, day] = value.split('-').map(Number);

    const date = new Date(year, month - 1, day);

    date.setDate(date.getDate() + days);

    const yyyy = date.getFullYear();
    const mm = String(date.getMonth() + 1).padStart(2, '0');
    const dd = String(date.getDate()).padStart(2, '0');

    return `${yyyy}-${mm}-${dd}`;
}
