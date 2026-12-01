"use strict";

/* ============================================================
   PROJECT RISK ADVISOR
   COMPLETE UPDATED FRONTEND JAVASCRIPT
   File: static/script.js
============================================================ */


/* ============================================================
   1. GLOBAL VARIABLES
============================================================ */

let dashboardData = {};
let analysisData = {};
let uploadedFiles = [];

let riskChartInstance = null;
let healthChartInstance = null;
let analyticsRiskChartInstance = null;
let analyticsProgressChartInstance = null;

let isUploading = false;
let isAnalyzing = false;

const API = {
    upload: "/upload",
    analyze: "/api/analyze",
    dashboard: "/api/dashboard",
    health: "/api/health",
    progress: "/api/progress",
    forecast: "/api/forecast",
    analytics: "/api/analytics",
    documentation: "/api/documentation",
    risks: "/api/risks",
    riskRegister: "/api/risk-register",
    blockers: "/api/blockers",
    actionItems: "/api/action-items",
    userStories: "/api/user-stories",
    ragChat: "/api/rag-chat",
    ask: "/ask",
    activity: "/api/activity",
    reset: "/api/session/reset",
    exportPdf: "/api/export/pdf",
    exportExcel: "/api/export/excel",
    systemTest: "/api/system-test",
    status: "/api/status"
};


/* ============================================================
   2. DOM HELPERS
============================================================ */

function getElement(id) {
    return document.getElementById(id);
}


function setText(id, value) {
    const element = getElement(id);

    if (element) {
        element.textContent =
            value === null || value === undefined || value === ""
                ? "--"
                : String(value);
    }
}


function setHTML(id, value) {
    const element = getElement(id);

    if (element) {
        element.innerHTML = value;
    }
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => {
        const entities = {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        };

        return entities[character];
    });
}


function getArray(value) {
    return Array.isArray(value) ? value : [];
}


function getObject(value) {
    return value && typeof value === "object" && !Array.isArray(value)
        ? value
        : {};
}


function firstAvailable(...values) {
    for (const value of values) {
        if (value !== undefined && value !== null) {
            return value;
        }
    }

    return null;
}


function showMessage(id, message, type = "info") {
    const element = getElement(id);

    if (!element) return;

    element.textContent = message;
    element.className = `status-message ${type}`;
}


function showEmptyMessage(id, message) {
    const element = getElement(id);

    if (!element) return;

    element.innerHTML = `
        <p class="empty-state">${escapeHTML(message)}</p>
    `;
}


async function fetchJSON(url, options = {}) {
    const response = await fetch(url, options);

    let data = {};

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        throw new Error(
            data.error ||
            data.message ||
            `Request failed: ${response.status}`
        );
    }

    return data;
}


/* ============================================================
   3. SIDEBAR NAVIGATION
============================================================ */

function initializeNavigation() {

    const navLinks = document.querySelectorAll("[data-page]");

    const sections = document.querySelectorAll(".page-section");

    const heading = getElement("headerHeading");

    navLinks.forEach(link => {

        link.addEventListener("click", event => {

            event.preventDefault();

            const pageId = link.dataset.page;

            if (!pageId) return;

            sections.forEach(section => {
                section.classList.remove("active");
            });

            navLinks.forEach(nav => {
                nav.classList.remove("active");
            });

            const selectedPage = getElement(pageId);

            if (selectedPage) {
                selectedPage.classList.add("active");
            }

            link.classList.add("active");

            if (heading) {
                heading.textContent =
                    link.querySelector("span")?.textContent || "Dashboard";
            }

            if (window.innerWidth <= 900) {
                getElement("sidebar")?.classList.remove("open");
            }

            loadPageData(pageId);
        });

    });

    const sidebarToggle = getElement("sidebarToggle");

    if (sidebarToggle) {

        sidebarToggle.addEventListener("click", () => {

            getElement("sidebar")?.classList.toggle("open");

        });

    }

}


async function loadPageData(pageId) {

    switch (pageId) {

        case "dashboard":
            await loadDashboard();
            break;

        case "analytics":
            await loadAnalytics();
            break;

        case "scope":
            await loadScope();
            break;

        case "risks":
            await loadRisks();
            break;

        case "riskRegister":
            await loadRiskRegister();
            break;

        case "blockers":
            await loadBlockers();
            break;

        case "actions":
            await loadActionItems();
            break;

        case "forecast":
            await loadForecast();
            break;

        case "userStories":
            await loadUserStories();
            break;

        case "documentation":
            await loadDocumentation();
            break;

        case "systemTesting":
            break;

    }

}


/* ============================================================
   4. DATE AND HEADER
============================================================ */

function initializeHeader() {

    const dateElement = getElement("currentDate");

    if (dateElement) {

        dateElement.textContent =
            new Date().toLocaleDateString("en-IN", {
                day: "2-digit",
                month: "short",
                year: "numeric"
            });

    }

}


/* ============================================================
   5. FILE SELECTION
============================================================ */

function initializeFileSelection() {

    const fileInput = getElement("fileInput");

    if (!fileInput) return;

    fileInput.addEventListener("change", () => {

        const files = Array.from(fileInput.files || []);

        const selectedContainer = getElement("selectedFiles");

        if (!selectedContainer) return;

        if (files.length === 0) {

            selectedContainer.innerHTML = "";

            return;

        }

        selectedContainer.innerHTML = files.map(file => {

            return `
                <div class="selected-file">
                    <i class="fas fa-file"></i>
                    <span>${escapeHTML(file.name)}</span>
                    <small>${formatFileSize(file.size)}</small>
                </div>
            `;

        }).join("");

    });

}


function formatFileSize(bytes) {

    if (!bytes) return "0 KB";

    const kb = bytes / 1024;

    if (kb < 1024) {
        return `${kb.toFixed(1)} KB`;
    }

    return `${(kb / 1024).toFixed(2)} MB`;

}

/* ============================================================
   CLEAR PREVIOUS ANALYSIS RESULTS
============================================================ */

function clearPreviousResults() {

    dashboardData = {};
    analysisData = {};
    uploadedFiles = [];

    const defaults = {
        healthScore: "--",
        healthStatus: "No Analysis Available",
        analysisStatus: "Waiting for Analysis",
        riskCount: "0",
        blockerCount: "0",
        actionCount: "0",
        projectName: "Not Available",
        sessionIdInfo: "Not Available",
        documentCount: "0",
        lastUpdated: "Not Available",
        progressPercentage: "0%",
        progressStatus: "Upload documents to analyze project progress.",
        analyticsHealthScore: "--",
        analyticsRiskCount: "0",
        analyticsBlockerCount: "0",
        analyticsActionCount: "0",
        scopeProjectName: "Project Name Not Available",
        scopeCompleteness: "0%",
        scopeGoalCount: "0",
        scopeRequirementCount: "0",
        scopeMilestoneCount: "0",
        forecastStatus: "Not Available",
        forecastCompletion: "--",
        completedActions: "0",
        pendingActionCount: "0",
        forecastHighRisks: "0",
        forecastMediumRisks: "0",
        forecastBlockers: "0",
        documentationRiskCount: "0",
        documentationBlockerCount: "0",
        documentationActionCount: "0"
    };

    Object.entries(defaults).forEach(([id, value]) => {
        setText(id, value);
    });

    const progressBar = getElement("progressBar");

    if (progressBar) {
        progressBar.style.width = "0%";
    }

    const listIds = [
        "dashboardInScope",
        "dashboardOutOfScope",
        "dashboardDeliverables",
        "scopeInScope",
        "scopeOutOfScope",
        "scopeDeliverables",
        "scopeGoals",
        "scopeRequirements",
        "scopeMilestones",
        "documentationInScope",
        "documentationOutOfScope",
        "documentationDeliverables",
        "forecastRecommendations"
    ];

    listIds.forEach(id => {
        showEmptyMessage(id, "No data available.");
    });

    const tableIds = [
        "riskTableBody",
        "riskRegisterBody",
        "blockerTableBody",
        "actionTableBody",
        "forecastTableBody"
    ];

    tableIds.forEach(id => {

        const element = getElement(id);

        if (element) {
            element.innerHTML = `
                <tr>
                    <td colspan="5">No data available.</td>
                </tr>
            `;
        }

    });

    setHTML("documentationSummary", "<p>No analysis available.</p>");
    setHTML("forecastPrediction", "<p>No forecast available.</p>");

    showEmptyMessage("recentActivity", "No recent activity available.");
    showEmptyMessage("userStoriesList", "No saved user stories available.");

    setText("uploadedDocumentCount", "0");

    setHTML("uploadedFiles", `
        <div class="empty-state">
            <i class="fas fa-folder-open"></i>
            <p>No documents uploaded yet.</p>
        </div>
    `);

    setHTML("userStoryOutput", "No user story generated yet.");
    setHTML("acceptanceCriteria", "No acceptance criteria available.");

    const chatMessages = getElement("chatMessages");

    if (chatMessages) {
        chatMessages.innerHTML = `
            <div class="chat-message assistant">
                <div class="message-content">
                    Upload your new project documents and ask questions.
                </div>
            </div>
        `;
    }

    [
        riskChartInstance,
        healthChartInstance,
        analyticsRiskChartInstance,
        analyticsProgressChartInstance
    ].forEach(chart => {
        if (chart) {
            chart.destroy();
        }
    });

    riskChartInstance = null;
    healthChartInstance = null;
    analyticsRiskChartInstance = null;
    analyticsProgressChartInstance = null;
}

/* ============================================================
   6. DOCUMENT UPLOAD
============================================================ */

function initializeUpload() {

    const uploadForm = getElement("uploadForm");

    if (!uploadForm) return;

    uploadForm.addEventListener("submit", async event => {

        event.preventDefault();

        if (isUploading) return;

        const fileInput = getElement("fileInput");

        const files = Array.from(fileInput?.files || []);

        if (files.length === 0) {

            showMessage(
                "uploadStatus",
                "Please select at least one document.",
                "error"
            );

            return;

        }

        if (files.length > 10) {

            showMessage(
                "uploadStatus",
                "Maximum 10 documents can be uploaded at once.",
                "error"
            );

            return;

        }

        const formData = new FormData();

        files.forEach(file => {
            formData.append("files", file);
        });

        isUploading = true;

        showMessage(
            "uploadStatus",
            "Uploading documents...",
            "info"
        );

        const submitButton =
            uploadForm.querySelector('button[type="submit"]');

        if (submitButton) {
            submitButton.disabled = true;
        }

        try {

            const data = await fetchJSON(API.upload, {
                method: "POST",
                body: formData
            });

            const uploaded = getArray(
                firstAvailable(
                    data.uploaded_files,
                    data.files,
                    data.uploaded,
                    []
                )
            );

            uploadedFiles = uploaded;

            showMessage(
                "uploadStatus",
                data.message || "Documents uploaded successfully.",
                "success"
                );

            fileInput.value = "";

            setHTML("selectedFiles", "");

            // Clear all previous frontend analysis and results
clearPreviousResults();

// Load only the newly uploaded documents
await loadUploadedFiles();

// Refresh dashboard with the latest backend data
await loadDashboard();

         } 
         catch (error) {

            showMessage(
                "uploadStatus",
                error.message,
                "error"
            );

        } finally {

            isUploading = false;

            if (submitButton) {
                submitButton.disabled = false;
            }

        }

    });

}


/* ============================================================
   7. UPLOADED FILE LIST
============================================================ */

async function loadUploadedFiles() {

    const container = getElement("uploadedFiles");

    if (!container) return;

    try {

        const data = await fetchJSON("/api/documents");

        uploadedFiles = getArray(
            firstAvailable(
                data.documents,
                data.files,
                []
            )
        );

        renderUploadedFiles();

    } catch {

        renderUploadedFiles();

    }

}


function renderUploadedFiles() {

    const container = getElement("uploadedFiles");

    if (!container) return;

    setText("uploadedDocumentCount", uploadedFiles.length);

    if (uploadedFiles.length === 0) {

        showEmptyMessage(
            "uploadedFiles",
            "No documents uploaded yet."
        );

        return;

    }

    container.innerHTML = uploadedFiles.map((file, index) => {

        const filename =
            typeof file === "string"
                ? file
                : firstAvailable(file.filename, file.name, "Document");

        return `
            <div class="uploaded-file-item">

                <div>
                    <i class="fas fa-file-alt"></i>
                    <span>${escapeHTML(filename)}</span>
                </div>

                <button
                    type="button"
                    class="delete-file-button"
                    data-filename="${escapeHTML(filename)}"
                    title="Delete document">

                    <i class="fas fa-trash"></i>

                </button>

            </div>
        `;

    }).join("");

    container.querySelectorAll(".delete-file-button").forEach(button => {

        button.addEventListener("click", async () => {

            const filename = button.dataset.filename;

            if (!confirm(`Delete ${filename}?`)) return;

            await deleteUploadedFile(filename);

        });

    });

}


async function deleteUploadedFile(filename) {

    try {

        await fetchJSON(
            `/api/documents/${encodeURIComponent(filename)}`,
            {
                method: "DELETE"
            }
        );

        showMessage(
            "uploadStatus",
            "Document deleted successfully.",
            "success"
        );

        await loadUploadedFiles();

        await loadDashboard();

    } catch (error) {

        showMessage(
            "uploadStatus",
            error.message,
            "error"
        );

    }

}


/* ============================================================
   8. PROJECT ANALYSIS
============================================================ */

function initializeAnalysis() {

    const analyzeButton = getElement("analyzeButton");

    if (!analyzeButton) return;

    analyzeButton.addEventListener("click", analyzeProject);

}


async function analyzeProject() {

    if (isAnalyzing) return;

    isAnalyzing = true;

    const button = getElement("analyzeButton");

    if (button) {

        button.disabled = true;

        button.innerHTML = `
            <i class="fas fa-spinner fa-spin"></i>
            Analyzing Project...
        `;

    }

    showMessage(
        "uploadStatus",
        "Project analysis is running...",
        "info"
    );

    try {

        const data = await fetchJSON(API.analyze, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({})
        });

        analysisData = getObject(
            firstAvailable(
                data.analysis,
                data.data,
                data
            )
        );

        showMessage(
            "uploadStatus",
            data.message || "Project analysis completed successfully.",
            "success"
        );
        
        await refreshAllData();

    } catch (error) {

        showMessage(
            "uploadStatus",
            error.message,
            "error"
        );

    } finally {

        isAnalyzing = false;

        if (button) {

            button.disabled = false;

            button.innerHTML = `
                <i class="fas fa-brain"></i>
                Analyze Project
            `;

        }

    }

}


/* ============================================================
   9. REFRESH ALL DATA
============================================================ */

async function refreshAllData() {

    await Promise.allSettled([

        loadDashboard(),

        loadAnalytics(),

        loadScope(),

        loadRisks(),

        loadRiskRegister(),

        loadBlockers(),

        loadActionItems(),

        loadForecast(),

        loadUserStories(),

        loadDocumentation(),

        loadUploadedFiles()

    ]);

}


/* ============================================================
   10. DASHBOARD
============================================================ */

async function loadDashboard() {

    try {

        const data = await fetchJSON(API.dashboard);

        dashboardData = getObject(
            firstAvailable(
                data.dashboard,
                data.data,
                data
            )
        );

        renderDashboard(dashboardData);

    } catch (error) {

        console.error("Dashboard loading error:", error);

    }

}


function renderDashboard(data) {

    const health = getObject(data.health);

    const hasAnalysis = Boolean(
        firstAvailable(
            data.has_analysis,
            data.analysis_available,
            data.analyzed,
            false
        )
    );

    const score = firstAvailable(
        data.health_score,
        health.score,
        data.score
    );

    if (!hasAnalysis) {

        setText("healthScore", "--");

        setText("healthStatus", "No Analysis Available");

        setText("analysisStatus", "Waiting for Analysis");

    } else {

        setText("healthScore", `${score ?? "--"}%`);

        setText(
            "healthStatus",
            firstAvailable(
                data.health_status,
                health.status,
                "Not Available"
            )
        );

        setText("analysisStatus", "Analysis Completed");

    }

    setText(
        "riskCount",
        firstAvailable(data.risk_count, getArray(data.risks).length, 0)
    );

    setText(
        "blockerCount",
        firstAvailable(data.blocker_count, getArray(data.blockers).length, 0)
    );

    setText(
        "actionCount",
        firstAvailable(data.action_count, getArray(data.action_items).length, 0)
    );

    setText(
        "projectName",
        firstAvailable(data.project_name, "Not Available")
    );

    setText(
        "sessionIdInfo",
        firstAvailable(data.session_id, "Not Available")
    );

    setText(
        "documentCount",
        firstAvailable(
            data.document_count,
            getArray(data.documents).length,
            0
        )
    );

    setText(
        "lastUpdated",
        firstAvailable(data.last_updated, data.updated_at, "Not Available")
    );

    const progress = Number(
        firstAvailable(
            data.progress,
            data.progress_percentage,
            0
        )
    );

    setText("progressPercentage", `${progress}%`);

    const progressBar = getElement("progressBar");

    if (progressBar) {

        progressBar.style.width =
            `${Math.max(0, Math.min(100, progress))}%`;

    }

    setText(
        "progressStatus",
        firstAvailable(
            data.progress_status,
            "Project progress information."
        )
    );

    renderList(
        "dashboardInScope",
        firstAvailable(data.in_scope, data.scope?.in_scope, [])
    );

    renderList(
        "dashboardOutOfScope",
        firstAvailable(data.out_of_scope, data.scope?.out_of_scope, [])
    );

    renderList(
        "dashboardDeliverables",
        firstAvailable(data.deliverables, data.scope?.deliverables, [])
    );

    renderActivity(
        firstAvailable(data.recent_activity, data.activity, [])
    );

    renderDashboardCharts(data);

}


/* ============================================================
   11. LIST RENDERING
============================================================ */

function renderList(id, items) {

    const container = getElement(id);

    if (!container) return;

    items = getArray(items);

    if (items.length === 0) {

        container.innerHTML = "<li>No data available.</li>";

        return;

    }

    container.innerHTML = items.map(item => {

        const value =
            typeof item === "object"
                ? firstAvailable(
                    item.description,
                    item.name,
                    item.title,
                    JSON.stringify(item)
                )
                : item;

        return `<li>${escapeHTML(value)}</li>`;

    }).join("");

}


function renderActivity(items) {

    const container = getElement("recentActivity");

    if (!container) return;

    items = getArray(items);

    if (items.length === 0) {

        showEmptyMessage(
            "recentActivity",
            "No recent activity available."
        );

        return;

    }

    container.innerHTML = items.map(item => {

        const message =
            typeof item === "string"
                ? item
                : firstAvailable(
                    item.message,
                    item.action,
                    item.description,
                    "Activity recorded"
                );

        const timestamp =
            typeof item === "object"
                ? firstAvailable(item.timestamp, item.date, "")
                : "";

        return `
            <div class="activity-item">

                <p>${escapeHTML(message)}</p>

                <small>${escapeHTML(timestamp)}</small>

            </div>
        `;

    }).join("");

}


/* ============================================================
   12. DASHBOARD CHARTS
============================================================ */

function renderDashboardCharts(data) {

    const risks = getArray(
        firstAvailable(data.risks, data.risk_analysis, [])
    );

    const riskCounts = {
        High: 0,
        Medium: 0,
        Low: 0
    };

    risks.forEach(risk => {

        const severity = String(
            firstAvailable(
                risk.severity,
                risk.priority,
                "Low"
            )
        ).toLowerCase();

        if (severity.includes("high") || severity.includes("critical")) {
            riskCounts.High++;
        } else if (severity.includes("medium") || severity.includes("moderate")) {
            riskCounts.Medium++;
        } else {
            riskCounts.Low++;
        }

    });

    const riskCanvas = getElement("riskChart");

    if (riskCanvas && typeof Chart !== "undefined") {

        if (riskChartInstance) {
            riskChartInstance.destroy();
        }

        riskChartInstance = new Chart(riskCanvas, {

            type: "doughnut",

            data: {

                labels: ["High", "Medium", "Low"],

                datasets: [{
                    data: [
                        riskCounts.High,
                        riskCounts.Medium,
                        riskCounts.Low
                    ]
                }]

            },

            options: {
                responsive: true,
                maintainAspectRatio: false
            }

        });

    }

    const healthCanvas = getElement("healthChart");

    if (healthCanvas && typeof Chart !== "undefined") {

        if (healthChartInstance) {
            healthChartInstance.destroy();
        }

        const score = Number(
            firstAvailable(
                data.health_score,
                data.health?.score,
                0
            )
        );

        healthChartInstance = new Chart(healthCanvas, {

            type: "doughnut",

            data: {

                labels: ["Health Score", "Remaining"],

                datasets: [{
                    data: [
                        Math.max(0, Math.min(100, score)),
                        100 - Math.max(0, Math.min(100, score))
                    ]
                }]

            },

            options: {
                responsive: true,
                maintainAspectRatio: false
            }

        });

    }

}


/* ============================================================
   13. PROJECT SCOPE
============================================================ */

async function loadScope() {

    try {

        const data = await fetchJSON(API.documentation);

        const scope = getObject(
            firstAvailable(
                data.scope,
                data.project_scope,
                data
            )
        );

        renderScope(scope);

    } catch (error) {

        console.error("Scope loading error:", error);

    }

}


function renderScope(scope) {

    setText(
        "scopeProjectName",
        firstAvailable(scope.project_name, "Project Name Not Available")
    );

    setText(
        "scopeCompleteness",
        `${firstAvailable(scope.completeness, scope.scope_completeness, 0)}%`
    );

    const inScope = getArray(
        firstAvailable(scope.in_scope, scope.inScope, [])
    );

    const outScope = getArray(
        firstAvailable(scope.out_of_scope, scope.outOfScope, [])
    );

    const deliverables = getArray(scope.deliverables);

    const goals = getArray(scope.goals);

    const requirements = getArray(scope.requirements);

    const milestones = getArray(scope.milestones);

    setText("scopeGoalCount", goals.length);

    setText("scopeRequirementCount", requirements.length);

    setText("scopeMilestoneCount", milestones.length);

    renderList("scopeInScope", inScope);

    renderList("scopeOutOfScope", outScope);

    renderList("scopeDeliverables", deliverables);

    renderList("scopeGoals", goals);

    renderList("scopeRequirements", requirements);

    renderList("scopeMilestones", milestones);

}


/* ============================================================
   14. RISK ANALYSIS
============================================================ */

async function loadRisks() {

    try {

        const data = await fetchJSON(API.risks);

        const risks = getArray(
            firstAvailable(
                data.risks,
                data.items,
                data
            )
        );

        renderRiskTable(risks);

    } catch {

        renderRiskTable(
            getArray(dashboardData.risks)
        );

    }

}


function renderRiskTable(risks) {

    const tbody = getElement("riskTableBody");

    if (!tbody) return;

    if (!risks.length) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5">No risks available.</td>
            </tr>
        `;

        return;

    }

    tbody.innerHTML = risks.map((risk, index) => {

        return `
            <tr>

                <td>${index + 1}</td>

                <td>
                    ${escapeHTML(
                        firstAvailable(
                            risk.description,
                            risk.risk,
                            risk.title,
                            "Not Available"
                        )
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.category, "General")
                    )}
                </td>

                <td>
                    <span class="status-badge">
                        ${escapeHTML(
                            firstAvailable(risk.severity, "Low")
                        )}
                    </span>
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(
                            risk.mitigation,
                            risk.recommendation,
                            "Review required"
                        )
                    )}
                </td>

            </tr>
        `;

    }).join("");

}


/* ============================================================
   15. RISK REGISTER
============================================================ */

async function loadRiskRegister() {

    try {

        const data = await fetchJSON(API.riskRegister);

        const risks = getArray(
            firstAvailable(data.risks, data.items, data)
        );

        renderRiskRegister(risks);

    } catch (error) {

        console.error("Risk register error:", error);

    }

}


function renderRiskRegister(risks) {

    const tbody = getElement("riskRegisterBody");

    if (!tbody) return;

    if (!risks.length) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5">No risk register data available.</td>
            </tr>
        `;

        return;

    }

    tbody.innerHTML = risks.map((risk, index) => {

        return `
            <tr>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.id, `RISK-${index + 1}`)
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.description, risk.risk, "")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.severity, "Low")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.owner, "Unassigned")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(risk.status, "Open")
                    )}
                </td>

            </tr>
        `;

    }).join("");

}


/* ============================================================
   16. BLOCKERS
============================================================ */

async function loadBlockers() {

    try {

        const data = await fetchJSON(API.blockers);

        const blockers = getArray(
            firstAvailable(data.blockers, data.items, data)
        );

        renderBlockers(blockers);

    } catch (error) {

        console.error("Blocker loading error:", error);

    }

}


function renderBlockers(blockers) {

    const tbody = getElement("blockerTableBody");

    if (!tbody) return;

    if (!blockers.length) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5">No blockers available.</td>
            </tr>
        `;

        return;

    }

    tbody.innerHTML = blockers.map((blocker, index) => {

        return `
            <tr>

                <td>${index + 1}</td>

                <td>
                    ${escapeHTML(
                        firstAvailable(
                            blocker.description,
                            blocker.blocker,
                            blocker.title,
                            ""
                        )
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(blocker.impact, "Not Available")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(
                            blocker.priority,
                            blocker.severity,
                            "Medium"
                        )
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(blocker.status, "Open")
                    )}
                </td>

            </tr>
        `;

    }).join("");

}


/* ============================================================
   17. ACTION ITEMS
============================================================ */

async function loadActionItems() {

    try {

        const data = await fetchJSON(API.actionItems);

        const actions = getArray(
            firstAvailable(data.action_items, data.actions, data.items, data)
        );

        renderActionItems(actions);

    } catch (error) {

        console.error("Action items loading error:", error);

    }

}


function renderActionItems(actions) {

    const tbody = getElement("actionTableBody");

    if (!tbody) return;

    if (!actions.length) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5">No action items available.</td>
            </tr>
        `;

        return;

    }

    tbody.innerHTML = actions.map((action, index) => {

        return `
            <tr>

                <td>${index + 1}</td>

                <td>
                    ${escapeHTML(
                        firstAvailable(
                            action.description,
                            action.action,
                            action.title,
                            ""
                        )
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(action.priority, "Medium")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(action.owner, "Unassigned")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(action.status, "Pending")
                    )}
                </td>

            </tr>
        `;

    }).join("");

}


/* ============================================================
   18. DELIVERY FORECAST
============================================================ */

async function loadForecast() {

    try {

        const data = await fetchJSON(API.forecast);

        const forecast = getObject(
            firstAvailable(data.forecast, data)
        );

        renderForecast(forecast);

    } catch (error) {

        console.error("Forecast loading error:", error);

    }

}


function renderForecast(forecast) {

    setText(
        "forecastStatus",
        firstAvailable(forecast.status, "Not Available")
    );

    setText(
        "forecastCompletion",
        firstAvailable(
            forecast.expected_completion,
            forecast.completion_date,
            "--"
        )
    );

    setText(
        "completedActions",
        firstAvailable(forecast.completed_actions, 0)
    );

    setText(
        "pendingActionCount",
        firstAvailable(forecast.pending_actions, 0)
    );

    setHTML(
        "forecastPrediction",
        `<p>${escapeHTML(
            firstAvailable(
                forecast.prediction,
                forecast.summary,
                "No forecast prediction available."
            )
        )}</p>`
    );

    setText(
        "forecastHighRisks",
        firstAvailable(forecast.high_risks, 0)
    );

    setText(
        "forecastMediumRisks",
        firstAvailable(forecast.medium_risks, 0)
    );

    setText(
        "forecastBlockers",
        firstAvailable(forecast.blocker_count, 0)
    );

    renderList(
        "forecastRecommendations",
        forecast.recommendations
    );

    const milestones = getArray(forecast.milestones);

    const tbody = getElement("forecastTableBody");

    if (!tbody) return;

    if (!milestones.length) {

        tbody.innerHTML = `
            <tr>
                <td colspan="3">No forecast details available.</td>
            </tr>
        `;

        return;

    }

    tbody.innerHTML = milestones.map(item => {

        return `
            <tr>

                <td>
                    ${escapeHTML(
                        firstAvailable(item.name, item.milestone, "Milestone")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(item.expected_date, item.date, "--")
                    )}
                </td>

                <td>
                    ${escapeHTML(
                        firstAvailable(item.status, "Pending")
                    )}
                </td>

            </tr>
        `;

    }).join("");

}


/* ============================================================
   19. ANALYTICS
============================================================ */

async function loadAnalytics() {

    try {

        const data = await fetchJSON(API.analytics);

        const analytics = getObject(
            firstAvailable(data.analytics, data)
        );

        renderAnalytics(analytics);

    } catch (error) {

        console.error("Analytics loading error:", error);

    }

}


function renderAnalytics(data) {

    setText(
        "analyticsHealthScore",
        firstAvailable(data.health_score, "--")
    );

    setText(
        "analyticsRiskCount",
        firstAvailable(data.risk_count, getArray(data.risks).length, 0)
    );

    setText(
        "analyticsBlockerCount",
        firstAvailable(data.blocker_count, getArray(data.blockers).length, 0)
    );

    setText(
        "analyticsActionCount",
        firstAvailable(
            data.action_count,
            getArray(data.action_items).length,
            0
        )
    );

    renderAnalyticsCharts(data);

}


function renderAnalyticsCharts(data) {

    if (typeof Chart === "undefined") return;

    const riskCanvas = getElement("analyticsRiskChart");

    if (riskCanvas) {

        const risks = getArray(data.risks);

        const counts = {
            High: 0,
            Medium: 0,
            Low: 0
        };

        risks.forEach(risk => {

            const severity = String(risk.severity || "Low").toLowerCase();

            if (severity.includes("high") || severity.includes("critical")) {
                counts.High++;
            } else if (severity.includes("medium")) {
                counts.Medium++;
            } else {
                counts.Low++;
            }

        });

        if (analyticsRiskChartInstance) {
            analyticsRiskChartInstance.destroy();
        }

        analyticsRiskChartInstance = new Chart(riskCanvas, {

            type: "bar",

            data: {

                labels: ["High", "Medium", "Low"],

                datasets: [{
                    label: "Risk Count",
                    data: [counts.High, counts.Medium, counts.Low]
                }]

            },

            options: {
                responsive: true,
                maintainAspectRatio: false
            }

        });

    }

    const progressCanvas = getElement("analyticsProgressChart");

    if (progressCanvas) {

        if (analyticsProgressChartInstance) {
            analyticsProgressChartInstance.destroy();
        }

        analyticsProgressChartInstance = new Chart(progressCanvas, {

            type: "line",

            data: {

                labels: ["Project Progress"],

                datasets: [{
                    label: "Progress %",
                    data: [
                        Number(
                            firstAvailable(
                                data.progress,
                                data.progress_percentage,
                                0
                            )
                        )
                    ]
                }]

            },

            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        min: 0,
                        max: 100
                    }
                }
            }

        });

    }

}


/* ============================================================
   20. DOCUMENTATION
============================================================ */

async function loadDocumentation() {

    try {

        const data = await fetchJSON(API.documentation);

        const documentation = getObject(
            firstAvailable(data.documentation, data)
        );

        setHTML(
            "documentationSummary",
            `<p>${escapeHTML(
                firstAvailable(
                    documentation.summary,
                    documentation.project_summary,
                    "No project summary available."
                )
            )}</p>`
        );

        renderList(
            "documentationInScope",
            firstAvailable(
                documentation.in_scope,
                documentation.scope?.in_scope,
                []
            )
        );

        renderList(
            "documentationOutOfScope",
            firstAvailable(
                documentation.out_of_scope,
                documentation.scope?.out_of_scope,
                []
            )
        );

        renderList(
            "documentationDeliverables",
            documentation.deliverables
        );

        setText(
            "documentationRiskCount",
            firstAvailable(documentation.risk_count, 0)
        );

        setText(
            "documentationBlockerCount",
            firstAvailable(documentation.blocker_count, 0)
        );

        setText(
            "documentationActionCount",
            firstAvailable(documentation.action_count, 0)
        );

    } catch (error) {

        console.error("Documentation loading error:", error);

    }

}


/* ============================================================
   21. USER STORY GENERATOR
============================================================ */

function initializeUserStoryGenerator() {

    const form = getElement("userStoryForm");

    if (!form) return;

    form.addEventListener("submit", async event => {

        event.preventDefault();

        const requirement =
            getElement("requirementInput")?.value.trim();

        if (!requirement) {

            showMessage(
                "storyStatus",
                "Please enter a project requirement.",
                "error"
            );

            return;

        }

        const button = getElement("generateStoryButton");

        if (button) {
            button.disabled = true;
            button.textContent = "Generating...";
        }

        try {

            const data = await fetchJSON(API.userStories, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    requirement: requirement
                })

            });

            const story = getObject(
                firstAvailable(data.user_story, data.story, data)
            );

            setHTML(
                "userStoryOutput",
                `<p>${escapeHTML(
                    firstAvailable(
                        story.user_story,
                        story.story,
                        story.description,
                        "No user story returned."
                    )
                )}</p>`
            );

            renderList(
                "acceptanceCriteria",
                firstAvailable(
                    story.acceptance_criteria,
                    story.acceptanceCriteria,
                    []
                )
            );

            showMessage(
                "storyStatus",
                data.message || "User story generated successfully.",
                "success"
            );

            await loadUserStories();

        } catch (error) {

            showMessage(
                "storyStatus",
                error.message,
                "error"
            );

        } finally {

            if (button) {
                button.disabled = false;
                button.innerHTML = `
                    <i class="fas fa-magic"></i>
                    Generate User Story
                `;
            }

        }

    });

}


async function loadUserStories() {

    try {

        const data = await fetchJSON(API.userStories);

        const stories = getArray(
            firstAvailable(data.user_stories, data.stories, data)
        );

        const container = getElement("userStoriesList");

        if (!container) return;

        if (!stories.length) {

            showEmptyMessage(
                "userStoriesList",
                "No saved user stories available."
            );

            return;

        }

        container.innerHTML = stories.map((story, index) => {

            return `
                <div class="user-story-card">

                    <h4>User Story ${index + 1}</h4>

                    <p>
                        ${escapeHTML(
                            firstAvailable(
                                story.user_story,
                                story.story,
                                story.description,
                                ""
                            )
                        )}
                    </p>

                </div>
            `;

        }).join("");

    } catch (error) {

        console.error("User stories loading error:", error);

    }

}


/* ============================================================
   22. AI ASSISTANT
============================================================ */

function initializeChat() {

    const chatForm = getElement("chatForm");

    if (!chatForm) return;

    chatForm.addEventListener("submit", async event => {

        event.preventDefault();

        const input = getElement("questionInput");

        const question = input?.value.trim();

        if (!question) return;

        input.value = "";

        addChatMessage(question, "user");

        await sendChatQuestion(question);

    });


    document.querySelectorAll(".suggestion-button").forEach(button => {

        button.addEventListener("click", async () => {

            const question = button.dataset.question;

            if (!question) return;

            addChatMessage(question, "user");

            await sendChatQuestion(question);

        });

    });

}


function addChatMessage(message, sender) {

    const container = getElement("chatMessages");

    if (!container) return;

    const messageElement = document.createElement("div");

    messageElement.className = `chat-message ${sender}`;

    const content = document.createElement("div");

    content.className = "message-content";

    content.textContent = message;

    messageElement.appendChild(content);

    container.appendChild(messageElement);

    container.scrollTop = container.scrollHeight;

}


async function sendChatQuestion(question) {

    showMessage(
        "chatStatus",
        "Assistant is processing your question...",
        "info"
    );

    try {

        let data;

        try {

            data = await fetchJSON(API.ragChat, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    question: question,
                    message: question
                })

            });

        } catch {

            data = await fetchJSON(API.ask, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    question: question,
                    message: question
                })

            });

        }

        const answer = firstAvailable(
            data.answer,
            data.response,
            data.message,
            data.result,
            "No answer available."
        );

        addChatMessage(answer, "assistant");

        showMessage(
            "chatStatus",
            "Response received.",
            "success"
        );

    } catch (error) {

        addChatMessage(
            `Unable to process your question: ${error.message}`,
            "assistant"
        );

        showMessage(
            "chatStatus",
            error.message,
            "error"
        );

    }

}


/* ============================================================
   23. PDF EXPORT
============================================================ */

function initializeExports() {

    const pdfButtons = [
        "exportPdf",
        "exportPdfButton"
    ];

    pdfButtons.forEach(id => {

        const button = getElement(id);

        if (button) {

            button.addEventListener("click", () => {

                window.location.href = API.exportPdf;

            });

        }

    });


    const excelButtons = [
        "exportExcel",
        "exportExcelButton"
    ];

    excelButtons.forEach(id => {

        const button = getElement(id);

        if (button) {

            button.addEventListener("click", () => {

                window.location.href = API.exportExcel;

            });

        }

    });

}


/* ============================================================
   24. SYSTEM TESTING
============================================================ */

function initializeSystemTesting() {

    const button = getElement("runSystemTest");

    if (!button) return;

    button.addEventListener("click", async () => {

        button.disabled = true;

        button.innerHTML = `
            <i class="fas fa-spinner fa-spin"></i>
            Running Tests...
        `;

        try {

            let data;

            try {

                data = await fetchJSON(API.systemTest);

            } catch {

                data = await fetchJSON(API.status);

            }

            const results = getArray(
                firstAvailable(data.tests, data.results, [])
            );

            if (results.length) {

                const html = results.map(test => {

                    const name =
                        typeof test === "string"
                            ? test
                            : firstAvailable(test.name, test.test, "Test");

                    const status =
                        typeof test === "object"
                            ? firstAvailable(test.status, "Completed")
                            : "Completed";

                    return `
                        <div class="system-test-item">
                            <span>${escapeHTML(name)}</span>
                            <strong>${escapeHTML(status)}</strong>
                        </div>
                    `;

                }).join("");

                setHTML("systemTestStatus", html);

            } else {

                setHTML(
                    "systemTestStatus",
                    `<p>${escapeHTML(
                        firstAvailable(
                            data.message,
                            data.status,
                            "System test completed."
                        )
                    )}</p>`
                );

            }

        } catch (error) {

            showMessage(
                "systemTestStatus",
                error.message,
                "error"
            );

        } finally {

            button.disabled = false;

            button.innerHTML = `
                <i class="fas fa-play"></i>
                Run System Test
            `;

        }

    });

}


/* ============================================================
   25. REFRESH BUTTON
============================================================ */

function initializeRefresh() {

    const button = getElement("refreshDashboard");

    if (!button) return;

    button.addEventListener("click", async () => {

        button.disabled = true;

        try {

            await refreshAllData();

        } finally {

            button.disabled = false;

        }

    });

}


/* ============================================================
   26. INITIALIZE APPLICATION
============================================================ */

async function initializeApp() {

    initializeHeader();

    initializeNavigation();

    initializeFileSelection();

    initializeUpload();

    initializeAnalysis();

    initializeUserStoryGenerator();

    initializeChat();

    initializeExports();

    initializeSystemTesting();

    initializeRefresh();

    await loadUploadedFiles();

    await loadDashboard();

    console.log(
        "Project Risk Advisor frontend initialized successfully."
    );

}


document.addEventListener("DOMContentLoaded", initializeApp);
