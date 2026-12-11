
/**
 * CLOCKINEDU — SYSTEM ADMINISTRATOR DASHBOARD
 * Phase 7.5 / 7.6 Frontend Integration
 *
 * BACKEND CONNECTIONS:
 *
 * GET /api/auth/dashboard/admin/
 *     Returns platform account, organization, placement,
 *     configuration metadata and audit summaries.
 *
 * GET /api/auth/dashboard/charts/
 *     Returns platform-wide Chart.js-compatible datasets.
 *
 * ACTUAL ADMIN DASHBOARD RESPONSE:
 *
 * result.generated_at
 * result.administrator
 * result.summary.accounts
 * result.summary.organizations
 * result.summary.placements
 * result.summary.system_settings
 * result.summary.audit_activity
 * result.management
 *
 * GLOSSARY:
 *
 * Response envelope:
 *     Outer JSON response returned by the Django API.
 *
 * Summary:
 *     Server-calculated aggregate counts for platform oversight.
 *
 * Role counts:
 *     Number of Django user profiles assigned to each OJT role.
 *
 * Placement status counts:
 *     Number of internship placements grouped by their declared status.
 *
 * Configuration metadata:
 *     Non-secret information about SystemSetting records.
 *
 * Audit metadata:
 *     Safe event summaries without raw AuditLog.details.
 *
 * IMPORTANT:
 *     This dashboard is READ-ONLY.
 *     Administrative account, organization and configuration management
 *     remains in Django Admin.
 */

'use strict';


// ============================================================
// 1. GLOBAL CHART STATE
// ============================================================

let adminCharts = [];


// ============================================================
// 2. PAGE INITIALIZATION
// ============================================================

document.addEventListener('DOMContentLoaded', async () => {

    // Verify the authenticated account has the System Administrator role.
    const user = await initSessionUser('system_admin');

    if (!user) return;

    // Load platform information.
    await loadAdminDashboard();

    // Connect the Refresh button.
    const refreshButton = document.getElementById(
        'refreshAdminBtn'
    );

    refreshButton.addEventListener('click', async () => {

        refreshButton.disabled = true;

        try {

            const loaded = await loadAdminDashboard();

            if (loaded) {
                showToast(
                    'Platform metrics refreshed.',
                    'success'
                );
            }

        } finally {

            refreshButton.disabled = false;
        }
    });
});


// ============================================================
// 3. COMMON RESPONSE HELPERS
// ============================================================

/**
 * Extract the inner result from the Django JSON response.
 *
 * Example:
 *
 * {
 *     success: true,
 *     result: {
 *         summary: {}
 *     }
 * }
 *
 * Returns the inner result object.
 */
function unwrapAdminResponse(payload) {

    if (!payload || typeof payload !== 'object') {
        return {};
    }

    if (
        payload.result &&
        typeof payload.result === 'object'
    ) {
        return payload.result;
    }

    return payload;
}


/**
 * Converts a response value to a safe numeric count.
 */
function adminCount(value) {

    const number = Number(value);

    return Number.isFinite(number)
        ? number
        : 0;
}


/**
 * Formats snake_case and similar identifiers for display.
 */
function formatLabel(value) {

    return String(value || '')
        .replace(/_/g, ' ')
        .replace(/\b\w/g, character => character.toUpperCase());
}


/**
 * Formats date-time values using the browser's local timezone.
 */
function formatDateTime(value) {

    if (!value) return '--';

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString();
}


/**
 * Retrieves an HTML element by ID.
 */
function adminElement(id) {

    const element = document.getElementById(id);

    if (!element) {
        console.warn(`Admin dashboard element not found: ${id}`);
    }

    return element;
}


// ============================================================
// 4. LOAD SYSTEM ADMINISTRATOR DASHBOARD
// ============================================================

/**
 * Loads two independent backend endpoints:
 *
 * 1. Admin dashboard summary.
 * 2. Role-aware platform chart data.
 *
 * Promise.allSettled allows the summary to render even when
 * a chart request fails, and vice versa.
 */
async function loadAdminDashboard() {

    const requests = await Promise.allSettled([

        apiFetch('/api/auth/dashboard/admin/'),

        apiFetch('/api/auth/dashboard/charts/')

    ]);

    const [
        dashboardRequest,
        chartsRequest
    ] = requests;


    // --------------------------------------------------------
    // A. ADMIN DASHBOARD SUMMARY
    // --------------------------------------------------------

    if (dashboardRequest.status !== 'fulfilled') {

        const message =
            dashboardRequest.reason?.message ||
            'Unable to retrieve the System Administrator dashboard.';

        showToast(message, 'danger');

        console.error(
            'Admin dashboard request failed:',
            dashboardRequest.reason
        );

        return false;
    }

    const dashboard = unwrapAdminResponse(
        dashboardRequest.value
    );

    if (!dashboard.summary) {

        showToast(
            'The Admin API did not return the expected summary structure.',
            'danger'
        );

        console.error(
            'Unexpected Admin dashboard response:',
            dashboard
        );

        return false;
    }

    // Render the correct nested summary structure.
    renderAdminSummary(dashboard);


    // --------------------------------------------------------
    // B. CHART DATA
    // --------------------------------------------------------

    if (chartsRequest.status === 'fulfilled') {

        const chartPayload = unwrapAdminResponse(
            chartsRequest.value
        );

        renderAdminCharts(chartPayload);

    } else {

        console.error(
            'Admin chart request failed:',
            chartsRequest.reason
        );

        showToast(
            'Platform summaries loaded, but chart data could not be retrieved.',
            'warning'
        );
    }

    return true;
}


// ============================================================
// 5. RENDER ADMIN SUMMARY
// ============================================================

/**
 * Reads the actual Django build_system_admin_dashboard() structure.
 *
 * Correct data path:
 *
 * dashboard.summary.accounts
 * dashboard.summary.organizations
 * dashboard.summary.placements
 * dashboard.summary.system_settings
 * dashboard.summary.audit_activity
 *
 * The previous frontend incorrectly searched for these directly
 * under dashboard, resulting in zero-valued KPI cards.
 */
function renderAdminSummary(dashboard) {

    const summary = dashboard.summary || {};

    // Actual Django backend summary properties.
    const accounts = summary.accounts || {};

    const organizations = summary.organizations || {};

    const placements = summary.placements || {};

    const settings = summary.system_settings || {};

    const audit = summary.audit_activity || {};


    // --------------------------------------------------------
    // A. LAST UPDATED TIMESTAMP
    // --------------------------------------------------------

    const generatedAt = dashboard.generated_at;

    if (generatedAt) {

        const timestamp = new Date(generatedAt);

        adminElement('adminGeneratedAt').textContent =
            Number.isNaN(timestamp.getTime())
                ? `Updated: ${generatedAt}`
                : `Updated: ${timestamp.toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit'
                })}`;
    }


    // --------------------------------------------------------
    // B. KPI CARDS
    // --------------------------------------------------------

    const totalAccounts = adminCount(
        accounts.total
    );

    const totalOrganizations = adminCount(
        organizations.total
    );

    const totalPlacements = adminCount(
        placements.total
    );

    const totalAuditEvents = adminCount(
        audit.total
    );

    adminElement('kpiAdminUsers').textContent =
        totalAccounts.toLocaleString();

    adminElement('kpiAdminOrgs').textContent =
        totalOrganizations.toLocaleString();

    adminElement('kpiAdminPlacements').textContent =
        totalPlacements.toLocaleString();

    adminElement('kpiAdminAudits').textContent =
        totalAuditEvents.toLocaleString();


    // Accounts card subtitle.
    const activeAccounts = adminCount(
        accounts.active
    );

    const inactiveAccounts = adminCount(
        accounts.inactive
    );

    const noProfile = adminCount(
        accounts.without_ojt_profile
    );

    adminElement('kpiAdminUsersSub').textContent =
        `${activeAccounts} active · ${inactiveAccounts} inactive`;


    // Organization card subtitle is informational only.
    const activeOrganizations = adminCount(
        organizations.active
    );

    const inactiveOrganizations = adminCount(
        organizations.inactive
    );

    const orgSubtitle = adminElement(
        'kpiAdminOrgs'
    ).parentElement.querySelector('.small.text-muted');

    if (orgSubtitle) {
        orgSubtitle.textContent =
            `${activeOrganizations} active · ${inactiveOrganizations} inactive`;
    }


    // Placement card subtitle.
    const placementStatuses =
        placements.status_counts || {};

    const activePlacements = adminCount(
        placementStatuses.active
    );

    const completedPlacements = adminCount(
        placementStatuses.completed
    );

    adminElement('kpiAdminPlacementsSub').textContent =
        `${activePlacements} active · ${completedPlacements} completed`;


    // --------------------------------------------------------
    // C. PLATFORM BREAKDOWN TABLE
    // --------------------------------------------------------

    renderAdminBreakdown({
        accounts,
        organizations,
        placements,
        noProfile
    });


    // --------------------------------------------------------
    // D. CONFIGURATION AND AUDIT METADATA
    // --------------------------------------------------------

    renderAdminMetadata({
        settings,
        audit
    });
}


// ============================================================
// 6. ROLE AND PLATFORM BREAKDOWN TABLE
// ============================================================

/**
 * Renders:
 *
 * User Role:
 *     student
 *     industry_mentor
 *     faculty_adviser
 *     system_admin
 *
 * Organization:
 *     active
 *     inactive
 *
 * Placement:
 *     pending
 *     active
 *     completed
 *     terminated
 *     (and any other status declared by the Django model)
 *
 * Actual backend names:
 *     accounts.role_counts
 *     organizations.active / organizations.inactive
 *     placements.status_counts
 */
function renderAdminBreakdown(data) {

    const tbody = adminElement(
        'adminBreakdownBody'
    );

    tbody.innerHTML = '';

    const rows = [];


    // --------------------------------------------------------
    // A. USER ROLE COUNTS
    // --------------------------------------------------------

    const roleCounts = data.accounts.role_counts || {};

    Object.entries(roleCounts).forEach(([role, count]) => {

        rows.push({

            category: 'User Role',

            label: formatLabel(role),

            count: adminCount(count)
        });
    });


    // Accounts without UserProfile.
    rows.push({

        category: 'User Role',

        label: 'No OJT Profile',

        count: data.noProfile
    });


    // --------------------------------------------------------
    // B. ORGANIZATION ACTIVITY
    // --------------------------------------------------------

    rows.push({

        category: 'Organization',

        label: 'Active',

        count: adminCount(data.organizations.active)
    });

    rows.push({

        category: 'Organization',

        label: 'Inactive',

        count: adminCount(data.organizations.inactive)
    });


    // --------------------------------------------------------
    // C. PLACEMENT STATUSES
    // --------------------------------------------------------

    const placementCounts =
        data.placements.status_counts || {};

    Object.entries(placementCounts).forEach(([status, count]) => {

        rows.push({

            category: 'Placement',

            label: formatLabel(status),

            count: adminCount(count)
        });
    });


    // --------------------------------------------------------
    // D. RENDER
    // --------------------------------------------------------

    if (!rows.length) {

        appendAdminEmptyRow(
            tbody,
            3,
            'No role, organization, or placement breakdown counts returned.'
        );

        return;
    }

    rows.forEach(item => {

        const row = document.createElement('tr');

        const categoryCell = document.createElement('td');

        categoryCell.className =
            'small text-secondary';

        categoryCell.textContent = item.category;

        const labelCell = document.createElement('td');

        labelCell.className = 'fw-semibold';

        labelCell.textContent = item.label;

        const countCell = document.createElement('td');

        countCell.className =
            'text-end fw-bold';

        countCell.textContent =
            item.count.toLocaleString();

        row.append(
            categoryCell,
            labelCell,
            countCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 7. SYSTEM CONFIGURATION AND AUDIT METADATA TABLE
// ============================================================

/**
 * Displays privacy-safe SystemSetting and AuditLog metadata.
 *
 * IMPORTANT:
 * The Django service intentionally does not expose raw setting values
 * or AuditLog.details. This function respects that boundary.
 *
 * Actual backend setting structure:
 *
 * settings.total
 * settings.recently_updated[]
 * settings.items_truncated
 *
 * Actual backend audit structure:
 *
 * audit.total
 * audit.last_seven_days
 * audit.top_actions_last_seven_days[]
 * audit.recent_events[]
 * audit.items_truncated
 */
function renderAdminMetadata({ settings, audit }) {

    const tbody = adminElement(
        'adminMetadataBody'
    );

    tbody.innerHTML = '';

    const rows = [];


    // --------------------------------------------------------
    // A. SYSTEM SETTING SUMMARY
    // --------------------------------------------------------

    rows.push({

        key: 'Total System Settings',

        value: adminCount(settings.total).toLocaleString()
    });


    const recentSettings =
        Array.isArray(settings.recently_updated)
            ? settings.recently_updated
            : [];


    // --------------------------------------------------------
    // B. INDIVIDUAL SETTING METADATA
    // --------------------------------------------------------

    recentSettings.forEach(setting => {

        const updater =
            setting.updated_by?.display_name ||
            setting.updated_by?.username ||
            'Unknown';

        const valueStatus = setting.value_present
            ? 'Value present · redacted'
            : 'No value';

        const description = setting.description
            ? ` · ${setting.description}`
            : '';

        rows.push({

            key: `Setting: ${setting.key}`,

            value:
                `${valueStatus} · Type: ${setting.value_type}` +
                ` · Updated by: ${updater}` +
                ` · ${formatDateTime(setting.updated_at)}` +
                description
        });
    });


    if (settings.items_truncated) {

        rows.push({

            key: 'System Settings',

            value: 'Additional setting records omitted from this summary.'
        });
    }


    // --------------------------------------------------------
    // C. AUDIT EVENT SUMMARY
    // --------------------------------------------------------

    rows.push({

        key: 'Total Audit Events',

        value: adminCount(audit.total).toLocaleString()
    });

    rows.push({

        key: 'Audit Events · Last Seven Days',

        value: adminCount(audit.last_seven_days).toLocaleString()
    });


    // --------------------------------------------------------
    // D. FREQUENT AUDIT ACTIONS
    // --------------------------------------------------------

    const topActions = Array.isArray(
        audit.top_actions_last_seven_days
    )
        ? audit.top_actions_last_seven_days
        : [];

    topActions.forEach(item => {

        rows.push({

            key: `Audit Action: ${formatLabel(item.action)}`,

            value: `${adminCount(item.total).toLocaleString()} events in the last seven days`
        });
    });


    // --------------------------------------------------------
    // E. RECENT AUDIT EVENTS
    // --------------------------------------------------------

    const recentEvents = Array.isArray(
        audit.recent_events
    )
        ? audit.recent_events
        : [];

    recentEvents.forEach(event => {

        const actor =
            event.actor?.display_name ||
            event.actor?.username ||
            'System';

        const eventDescription = [
            formatLabel(event.action),
            event.entity,
            event.object_id
                ? `Object #${event.object_id}`
                : null,
            `Actor: ${actor}`,
            formatDateTime(event.created_at)
        ].filter(Boolean).join(' · ');

        rows.push({

            key: 'Recent Audit Event',

            value: eventDescription
        });
    });


    if (audit.items_truncated) {

        rows.push({

            key: 'Audit History',

            value: 'Additional audit records omitted from this dashboard summary.'
        });
    }


    // --------------------------------------------------------
    // F. RENDER
    // --------------------------------------------------------

    if (!rows.length) {

        appendAdminEmptyRow(
            tbody,
            2,
            'No configuration or audit metadata returned.'
        );

        return;
    }

    rows.forEach(item => {

        const row = document.createElement('tr');

        const keyCell = document.createElement('td');

        keyCell.className = 'fw-semibold small';

        keyCell.textContent = item.key;

        const valueCell = document.createElement('td');

        valueCell.className =
            'small text-secondary';

        valueCell.textContent = item.value;

        row.append(
            keyCell,
            valueCell
        );

        tbody.appendChild(row);
    });
}


// ============================================================
// 8. PLATFORM CHARTS
// ============================================================

/**
 * Renders the backend's Chart.js-compatible platform charts.
 *
 * Chart endpoint:
 * GET /api/auth/dashboard/charts/
 *
 * Actual chart object:
 * id, title, type, description, unit, source, data
 *
 * The Chart.js data is generated by Django.
 * The browser handles presentation only.
 */
function renderAdminCharts(payload) {

    // Destroy old Chart.js instances before redrawing.
    adminCharts.forEach(chart => chart.destroy());

    adminCharts = [];

    const charts = Array.isArray(payload?.charts)
        ? payload.charts
        : [];

    if (!charts.length) {

        const grid = adminElement('adminChartsGrid');

        grid.innerHTML = '';

        const message = document.createElement('div');

        message.className =
            'col-12 text-center text-muted py-4';

        message.textContent =
            'No platform chart data is currently available.';

        grid.appendChild(message);

        return;
    }

    const grid = adminElement('adminChartsGrid');

    grid.innerHTML = '';

    const palette = [
        '#2563eb',
        '#059669',
        '#d97706',
        '#7c3aed',
        '#0891b2'
    ];

    charts.forEach((spec, index) => {

        // ----------------------------------------------------
        // CHART LAYOUT
        // ----------------------------------------------------

        const column = document.createElement('div');

        column.className =
            charts.length > 1
                ? 'col-12 col-lg-6'
                : 'col-12';

        const title = document.createElement('h4');

        title.className =
            'h6 fw-semibold mb-2';

        title.textContent =
            spec.title || `Platform Chart ${index + 1}`;

        const wrapper = document.createElement('div');

        wrapper.style.position = 'relative';

        wrapper.style.height = '250px';

        wrapper.style.width = '100%';

        const canvas = document.createElement('canvas');

        wrapper.appendChild(canvas);

        column.append(
            title,
            wrapper
        );

        grid.appendChild(column);


        // ----------------------------------------------------
        // PRIMARY CHART TITLE
        // ----------------------------------------------------

        if (index === 0) {

            adminElement('adminPrimaryChartTitle').textContent =
                spec.title || 'Platform-Wide OJT Analytics';
        }


        // ----------------------------------------------------
        // CHART DATASETS
        // ----------------------------------------------------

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


        // ----------------------------------------------------
        // CHART INSTANCE
        // ----------------------------------------------------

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
                        },

                        tooltip: {
                            callbacks: {
                                label(context) {

                                    const datasetLabel =
                                        context.dataset.label || '';

                                    const value =
                                        context.parsed.y ??
                                        context.parsed ??
                                        context.raw;

                                    return datasetLabel
                                        ? `${datasetLabel}: ${value}`
                                        : String(value);
                                }
                            }
                        }
                    }
                }
            }
        );

        adminCharts.push(chart);
    });
}


// ============================================================
// 9. EMPTY TABLE HELPER
// ============================================================

/**
 * Adds a safe table empty-state message.
 */
function appendAdminEmptyRow(
    tbody,
    colSpan,
    message
) {

    const row = document.createElement('tr');

    const cell = document.createElement('td');

    cell.colSpan = colSpan;

    cell.className =
        'text-center text-muted py-4';

    cell.textContent = message;

    row.appendChild(cell);

    tbody.appendChild(row);
}
