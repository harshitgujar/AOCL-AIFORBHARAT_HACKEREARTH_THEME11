/* ═══════════════════════════════════════════════════════════
   ALCO — Frontend Application Logic
   ═══════════════════════════════════════════════════════════ */

let currentCaseId = null;
let currentPage = 1;
let totalPages = 1;
let currentModalData = null;
const REVIEWER_TOKEN = window.ALCO_REVIEWER_TOKEN || '';

// ─── Navigation ─────────────────────────────────────────────
document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', e => {
        e.preventDefault();
        showView(item.dataset.view);
    });
});

function showView(viewName) {
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    const target = document.getElementById('view-' + viewName);
    const nav = document.querySelector(`[data-view="${viewName}"]`);
    if (target) target.classList.add('active');
    if (nav) nav.classList.add('active');

    if (viewName === 'cases') loadCases();
    if (viewName === 'dashboard') loadDashboard();
    if (viewName === 'audit') {
        switchAuditTab('verification');
        loadAuditTrail();
    }
}

function switchAuditTab(tab) {
    document.querySelectorAll('[data-audit-tab]').forEach(t => t.classList.toggle('active', t.dataset.auditTab === tab));
    document.getElementById('audit-verification-content').classList.toggle('active', tab === 'verification');
    document.getElementById('audit-pii-content').classList.toggle('active', tab === 'pii');
    if (tab === 'pii') loadPiiLogs();
    else loadAuditTrail();
}

// ─── Upload ─────────────────────────────────────────────────
const uploadArea = document.getElementById('upload-area');
const pdfInput = document.getElementById('pdf-input');

uploadArea.addEventListener('click', () => pdfInput.click());
uploadArea.addEventListener('dragover', e => { e.preventDefault(); uploadArea.classList.add('dragover'); });
uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('dragover'));
uploadArea.addEventListener('drop', e => {
    e.preventDefault();
    uploadArea.classList.remove('dragover');
    if (e.dataTransfer.files.length > 0 && e.dataTransfer.files[0].type === 'application/pdf') {
        uploadPDF(e.dataTransfer.files[0]);
    }
});
pdfInput.addEventListener('change', () => { if (pdfInput.files[0]) uploadPDF(pdfInput.files[0]); });

async function uploadPDF(file) {
    uploadArea.style.display = 'none';
    const ps = document.getElementById('processing-status');
    const ur = document.getElementById('upload-result');
    ps.style.display = 'block';
    ur.style.display = 'none';

    animateProgress();

    const formData = new FormData();
    formData.append('pdf', file);

    try {
        const res = await fetch('/api/upload', {
            method: 'POST',
            headers: { 'X-Reviewer-Token': REVIEWER_TOKEN },
            body: formData
        });
        const data = await res.json();
        ps.style.display = 'none';

        if (data.success) {
            ur.style.display = 'block';
            ur.className = 'upload-result result-success';

            if (data.status === 'processing') {
                ur.innerHTML = `
                    <h3><i class="fas fa-clock"></i> Processing Started</h3>
                    <p style="margin:0.75rem 0;color:var(--text-muted)">${data.message}</p>
                    <div class="empty-state" style="margin-top:1.5rem; padding:2rem; background:rgba(99,102,241,0.05); border-radius:12px;">
                        <div class="spinner" style="margin-bottom:1rem"></div>
                        <p style="color:var(--text-muted)">Your document is being analyzed by the AI pipeline in the background. You can check its status in the Cases list.</p>
                    </div>
                    <div style="margin-top:1.5rem;display:flex;gap:0.75rem">
                        <button class="btn btn-primary" onclick="showView('cases')"><i class="fas fa-list"></i> Go to Cases</button>
                        <button class="btn btn-ghost" onclick="pollProcessingStatus(${data.case_id})"><i class="fas fa-sync"></i> Refresh Status</button>
                        <button class="btn btn-ghost" onclick="resetUpload()"><i class="fas fa-plus"></i> Upload Another</button>
                    </div>`;
                setTimeout(() => pollProcessingStatus(data.case_id), 3000);
            } else {
                ur.innerHTML = `
                    <h3><i class="fas fa-check-circle"></i> Processing Complete</h3>
                    <p style="margin:0.75rem 0;color:var(--text-muted)">${data.message}</p>
                    <div style="display:flex;gap:1rem;margin-top:1rem;flex-wrap:wrap">
                        <div class="stat-card" style="flex:1;min-width:120px"><div class="stat-label">Pages</div><div class="stat-value primary">${data.page_count}</div></div>
                        <div class="stat-card" style="flex:1;min-width:120px"><div class="stat-label">Extractions</div><div class="stat-value cyan">${data.extractions_count}</div></div>
                        <div class="stat-card" style="flex:1;min-width:120px"><div class="stat-label">Actions</div><div class="stat-value amber">${data.action_plans_count}</div></div>
                        <div class="stat-card" style="flex:1;min-width:120px"><div class="stat-label">AI Mode</div><div class="stat-value emerald" style="font-size:1rem">${data.ai_mode}</div></div>
                    </div>
                    <div style="margin-top:1.5rem;display:flex;gap:0.75rem">
                        <button class="btn btn-primary" onclick="openCaseReview(${data.case_id})"><i class="fas fa-search"></i> Review Now</button>
                        <button class="btn btn-ghost" onclick="resetUpload()"><i class="fas fa-plus"></i> Upload Another</button>
                    </div>`;
            }
            updatePendingBadge();
        } else {
            ur.style.display = 'block';
            ur.className = 'upload-result';
            ur.innerHTML = `<h3 style="color:var(--red)"><i class="fas fa-exclamation-triangle"></i> Error</h3><p style="color:var(--text-muted);margin-top:0.5rem">${data.error}</p>
                <button class="btn btn-ghost" onclick="resetUpload()" style="margin-top:1rem"><i class="fas fa-redo"></i> Try Again</button>`;
        }
    } catch (err) {
        ps.style.display = 'none';
        ur.style.display = 'block';
        ur.className = 'upload-result';
        ur.innerHTML = `<h3 style="color:var(--red)"><i class="fas fa-exclamation-triangle"></i> Connection Error</h3><p style="color:var(--text-muted)">${err.message}</p>`;
    }
}

async function pollProcessingStatus(caseId) {
    console.log(`🔍 Polling status for Case ID: ${caseId}...`);
    const ur = document.getElementById('upload-result');
    if (!ur || ur.classList.contains('result-complete')) {
        console.log('⏹️ Polling stopped: Element missing or already complete.');
        return;
    }

    try {
        const res = await fetch(`/api/cases/${caseId}`);
        const data = await res.json();
        const status = data.status;
        console.log(`📊 Case ${caseId} status: ${status}`);

        if (status === 'pending_review') {
            console.log('✅ Processing complete! Updating UI...');
            ur.className = 'upload-result result-success result-complete';
            ur.innerHTML = `
                <h3><i class="fas fa-check-circle"></i> Processing Complete!</h3>
                <p style="margin:0.75rem 0;color:var(--text-muted)">The AI has finished analyzing the document and generating the action plan.</p>
                <div style="margin-top:1.5rem;display:flex;gap:0.75rem">
                    <button class="btn btn-primary" onclick="openCaseReview(${caseId})"><i class="fas fa-search"></i> Review Results</button>
                    <button class="btn btn-ghost" onclick="resetUpload()"><i class="fas fa-plus"></i> Upload Another</button>
                </div>`;
            showToast('Processing complete!', 'success');
            updatePendingBadge();
        } else {
            // Keep polling every 3 seconds
            setTimeout(() => pollProcessingStatus(caseId), 3000);
        }
    } catch (e) {
        console.error('❌ Polling error:', e);
        setTimeout(() => pollProcessingStatus(caseId), 5000); // Retry later
    }
}

function animateProgress() {
    const fill = document.getElementById('progress-fill');
    const detail = document.getElementById('processing-detail');
    const steps = [
        [20, 'Extracting text from PDF...'],
        [45, 'Running AI extraction pipeline...'],
        [70, 'Generating action plan...'],
        [90, 'Saving results...']
    ];
    let i = 0;
    const iv = setInterval(() => {
        if (i < steps.length) { fill.style.width = steps[i][0] + '%'; detail.textContent = steps[i][1]; i++; }
        else clearInterval(iv);
    }, 1200);
}

function resetUpload() {
    uploadArea.style.display = 'block';
    document.getElementById('processing-status').style.display = 'none';
    document.getElementById('upload-result').style.display = 'none';
    pdfInput.value = '';
}

// ─── Cases List ─────────────────────────────────────────────
async function loadCases() {
    const container = document.getElementById('cases-list');
    container.innerHTML = '<div class="empty-state"><div class="spinner"></div><p>Loading cases...</p></div>';
    try {
        const res = await fetch('/api/cases');
        const cases = await res.json();
        if (cases.length === 0) {
            container.innerHTML = '<div class="empty-state"><i class="fas fa-inbox"></i><p>No cases yet. Upload a court judgment PDF to get started.</p></div>';
            return;
        }
        container.innerHTML = cases.map(c => {
            const statusCls = c.status === 'approved' ? 'status-approved' : c.status === 'rejected' ? 'status-rejected' : c.status === 'processing' ? 'status-processing' : 'status-pending';
            return `<div class="case-card" onclick="openCaseReview(${c.id})">
                <div class="case-icon"><i class="fas fa-file-pdf"></i></div>
                <div class="case-info">
                    <h3>${c.case_title || c.pdf_filename}</h3>
                    <div class="case-meta">
                        ${c.case_number ? `<span><i class="fas fa-hashtag"></i> ${c.case_number}</span>` : ''}
                        ${c.court_name ? `<span><i class="fas fa-landmark"></i> ${c.court_name}</span>` : ''}
                        ${c.date_of_order ? `<span><i class="fas fa-calendar"></i> ${c.date_of_order}</span>` : ''}
                        <span><i class="fas fa-file"></i> ${c.page_count} pages</span>
                    </div>
                </div>
                <span class="case-status ${statusCls}">${c.status.replace('_', ' ')}</span>
            </div>`;
        }).join('');
    } catch (e) { container.innerHTML = `<div class="empty-state"><p style="color:var(--red)">Error loading cases: ${e.message}</p></div>`; }
}

async function updatePendingBadge() {
    try {
        const res = await fetch('/api/cases?status=pending_review');
        const cases = await res.json();
        const badge = document.getElementById('pending-badge');
        if (cases.length > 0) { badge.textContent = cases.length; badge.style.display = 'inline'; }
        else badge.style.display = 'none';
    } catch (e) { /* silent */ }
}

// ─── Case Review ────────────────────────────────────────────
async function openCaseReview(caseId) {
    currentCaseId = caseId;
    currentPage = 1;
    showView('review');
    document.getElementById('view-review').classList.add('active');

    try {
        const res = await fetch(`/api/cases/${caseId}`);
        const data = await res.json();
        totalPages = data.page_count || 1;

        document.getElementById('review-case-title').textContent = data.case_title || data.pdf_filename;
        document.getElementById('review-case-number').textContent = data.case_number || `Case #${caseId}`;

        renderExtractions(data.extractions || []);
        renderActionPlans(data.action_plans || []);
        loadPdfPage(caseId, 1);
        switchReviewTab('extractions');
    } catch (e) { showToast('Error loading case: ' + e.message, 'error'); }
}

function renderExtractions(exts) {
    const container = document.getElementById('tab-extractions');
    if (exts.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>No extractions found.</p></div>';
        return;
    }
    container.innerHTML = exts.map(e => {
        const confCls = e.confidence >= 0.85 ? 'conf-high' : e.confidence >= 0.6 ? 'conf-med' : 'conf-low';
        const confLabel = e.confidence >= 0.85 ? 'High' : e.confidence >= 0.6 ? 'Medium' : 'Low';
        const statusCls = e.status !== 'pending' ? e.status : '';
        const catCls = `cat-${e.category || 'general'}`;

        const safeSourceText = e.source_text ? encodeURIComponent(e.source_text.substring(0, 60)).replace(/'/g, "%27") : '';
        const safeFieldValue = e.field_value ? encodeURIComponent(e.field_value).replace(/'/g, "%27") : '';
        const safeFieldName = e.field_name ? encodeURIComponent(e.field_name).replace(/'/g, "%27") : '';

        return `<div class="ext-card ${statusCls}" id="ext-${e.id}">
            <div class="ext-header">
                <div><span class="ext-field">${e.field_name}</span><span class="cat-label ${catCls}">${(e.category || '').replace('_', ' ')}</span></div>
                <span class="confidence ${confCls}"><i class="fas fa-circle" style="font-size:6px"></i> ${(e.confidence * 100).toFixed(0)}% ${confLabel}</span>
            </div>
            <div class="ext-value">${e.field_value}</div>
            ${e.source_text ? `<div class="ext-source" onclick="highlightSource('${safeSourceText}', ${e.page_number || 1}, '${e.bbox || ''}')" title="Click to locate in PDF"><i class="fas fa-quote-left" style="margin-right:4px"></i>${e.source_text.substring(0, 120)}${e.source_text.length > 120 ? '...' : ''}</div>` : ''}
            <div class="ext-actions">
                ${e.status === 'pending' ? `
                    <button class="btn btn-xs btn-success" onclick="verifyExtraction(${e.id}, 'approve')"><i class="fas fa-check"></i> Approve</button>
                    <button class="btn btn-xs btn-ghost" onclick="editExtraction(${e.id}, '${safeFieldValue}', '${safeFieldName}')"><i class="fas fa-edit"></i> Edit</button>
                    <button class="btn btn-xs btn-danger" onclick="verifyExtraction(${e.id}, 'reject')"><i class="fas fa-times"></i> Reject</button>
                ` : `<span class="ext-status-label" style="background:${e.status === 'approved' || e.status === 'edited' ? 'rgba(16,185,129,0.15);color:var(--emerald)' : 'rgba(239,68,68,0.15);color:var(--red)'}">${e.status}</span>`}
            </div>
        </div>`;
    }).join('');
}

function renderActionPlans(plans) {
    const container = document.getElementById('tab-action-plan');
    if (plans.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>No action plans generated.</p></div>';
        return;
    }
    container.innerHTML = plans.map(p => {
        const typeCls = `type-${p.action_type || 'review'}`;
        const priCls = `pri-${p.priority || 'medium'}`;
        const statusCls = p.status !== 'pending' ? p.status : '';

        return `<div class="ap-card ${statusCls}" id="ap-${p.id}">
            <div class="ap-top">
                <div style="display:flex;gap:0.4rem;align-items:center">
                    <span class="ap-type ${typeCls}">${p.action_type}</span>
                    <span class="priority-badge ${priCls}">${p.priority}</span>
                </div>
            </div>
            <div class="ap-desc">${p.description}</div>
            <div class="ap-meta">
                ${p.responsible_department ? `<span><i class="fas fa-building"></i> ${p.responsible_department}</span>` : ''}
                ${p.deadline ? `<span><i class="fas fa-clock"></i> ${p.deadline}</span>` : ''}
                ${p.nature_of_action ? `<span><i class="fas fa-tag"></i> ${p.nature_of_action}</span>` : ''}
            </div>
            ${p.rationale ? `<div class="ap-rationale"><strong>Rationale:</strong> ${p.rationale}</div>` : ''}
            <div class="ext-actions">
                ${p.status === 'pending' ? `
                    <button class="btn btn-xs btn-success" onclick="verifyActionPlan(${p.id}, 'approve')"><i class="fas fa-check"></i> Approve</button>
                    <button class="btn btn-xs btn-ghost" onclick="editActionPlan(${p.id})"><i class="fas fa-edit"></i> Edit</button>
                    <button class="btn btn-xs btn-danger" onclick="verifyActionPlan(${p.id}, 'reject')"><i class="fas fa-times"></i> Reject</button>
                ` : `<span class="ext-status-label" style="background:${p.status === 'approved' || p.status === 'edited' ? 'rgba(16,185,129,0.15);color:var(--emerald)' : 'rgba(239,68,68,0.15);color:var(--red)'}">${p.status}</span>`}
            </div>
        </div>`;
    }).join('');
}

// ─── Verification Actions ───────────────────────────────────
async function verifyExtraction(extId, action, newValue) {
    try {
        const body = { action, reviewer: 'Reviewer' };
        if (newValue) body.new_value = newValue;
        const res = await fetch(`/api/extractions/${extId}/verify`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Reviewer-Token': REVIEWER_TOKEN
            },
            body: JSON.stringify(body)
        });
        const data = await res.json();
        if (data.success) { showToast(`Extraction ${action}d`, 'success'); openCaseReview(currentCaseId); }
        else showToast(data.error, 'error');
    } catch (e) { showToast(e.message, 'error'); }
}

async function verifyActionPlan(apId, action, updates) {
    try {
        const body = { action, reviewer: 'Reviewer', ...(updates || {}) };
        const res = await fetch(`/api/action-plans/${apId}/verify`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Reviewer-Token': REVIEWER_TOKEN
            },
            body: JSON.stringify(body)
        });
        const data = await res.json();
        if (data.success) { showToast(`Action plan ${action}d`, 'success'); openCaseReview(currentCaseId); }
        else showToast(data.error, 'error');
    } catch (e) { showToast(e.message, 'error'); }
}

async function approveAllItems() {
    if (!confirm('Approve all pending extractions and action plans?')) return;
    try {
        const res = await fetch(`/api/cases/${currentCaseId}/approve-all`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Reviewer-Token': REVIEWER_TOKEN
            },
            body: JSON.stringify({ reviewer: 'Reviewer' })
        });
        const data = await res.json();
        if (data.success) { showToast('All items approved!', 'success'); openCaseReview(currentCaseId); updatePendingBadge(); }
    } catch (e) { showToast(e.message, 'error'); }
}

async function finalizeCase() {
    try {
        const res = await fetch(`/api/cases/${currentCaseId}/finalize`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Reviewer-Token': REVIEWER_TOKEN
            },
            body: JSON.stringify({ reviewer: 'Reviewer' })
        });
        const data = await res.json();
        if (data.success) { showToast(`Case finalized! ${data.approved_extractions} extractions, ${data.approved_action_plans} action plans approved.`, 'success'); updatePendingBadge(); showView('dashboard'); }
        else showToast(data.error, 'error');
    } catch (e) { showToast(e.message, 'error'); }
}

// ─── Edit Modals ────────────────────────────────────────────
function editExtraction(extId, encodedValue, fieldName) {
    const value = decodeURIComponent(encodedValue);
    currentModalData = { type: 'extraction', id: extId };
    document.getElementById('modal-title').textContent = 'Edit Extraction: ' + fieldName;
    document.getElementById('modal-body').innerHTML = `<label>Value</label><textarea id="edit-value" rows="3">${value}</textarea>`;
    document.getElementById('edit-modal').style.display = 'flex';
}

function editActionPlan(apId) {
    currentModalData = { type: 'action_plan', id: apId };
    const card = document.getElementById('ap-' + apId);
    const desc = card?.querySelector('.ap-desc')?.textContent || '';
    document.getElementById('modal-title').textContent = 'Edit Action Plan';
    document.getElementById('modal-body').innerHTML = `
        <label>Description</label><textarea id="edit-desc" rows="3">${desc}</textarea>
        <label>Department</label><input id="edit-dept" value="">
        <label>Deadline</label><input id="edit-deadline" value="">
        <label>Priority</label>
        <select id="edit-priority"><option value="critical">Critical</option><option value="high">High</option><option value="medium" selected>Medium</option><option value="low">Low</option></select>`;
    document.getElementById('edit-modal').style.display = 'flex';
}

function closeModal() { document.getElementById('edit-modal').style.display = 'none'; currentModalData = null; }

async function saveModalEdit() {
    if (!currentModalData) return;
    if (currentModalData.type === 'extraction') {
        const val = document.getElementById('edit-value').value;
        await verifyExtraction(currentModalData.id, 'edit', val);
    } else {
        const updates = {
            description: document.getElementById('edit-desc').value,
            responsible_department: document.getElementById('edit-dept').value,
            deadline: document.getElementById('edit-deadline').value,
            priority: document.getElementById('edit-priority').value,
        };
        await verifyActionPlan(currentModalData.id, 'edit', updates);
    }
    closeModal();
}

// ─── PDF Viewer ─────────────────────────────────────────────
function loadPdfPage(caseId, page) {
    currentPage = page;
    document.getElementById('pdf-page-info').textContent = `Page ${page} of ${totalPages}`;
    document.getElementById('pdf-page-img').src = `/api/pdf/${caseId}/page/${page}?t=${Date.now()}`;
}
function prevPage() { if (currentPage > 1) loadPdfPage(currentCaseId, currentPage - 1); }
function nextPage() { if (currentPage < totalPages) loadPdfPage(currentCaseId, currentPage + 1); }
function highlightSource(encodedText, page, bboxStr) {
    loadPdfPage(currentCaseId, page);
    if (bboxStr && bboxStr !== 'undefined' && bboxStr !== 'null') {
        setTimeout(() => {
            try {
                const bbox = JSON.parse(bboxStr);
                const overlay = document.getElementById('pdf-bbox-overlay');
                // Standard A4 PDF dimensions ~ 595x842
                const pdfW = 595.0;
                const pdfH = 842.0;
                overlay.style.left = ((bbox[0] / pdfW) * 100) + '%';
                overlay.style.top = ((bbox[1] / pdfH) * 100) + '%';
                overlay.style.width = (((bbox[2] - bbox[0]) / pdfW) * 100) + '%';
                overlay.style.height = (((bbox[3] - bbox[1]) / pdfH) * 100) + '%';
                overlay.style.display = 'block';
                showToast('Visual Grounding applied from BBox', 'info');
            } catch (e) {
                document.getElementById('pdf-bbox-overlay').style.display = 'none';
                showToast('Navigated to page ' + page, 'info');
            }
        }, 300);
    } else {
        document.getElementById('pdf-bbox-overlay').style.display = 'none';
        showToast('Navigated to source on page ' + page, 'info');
    }
}

async function loadFormD(caseId) {
    const container = document.getElementById('tab-form-d');
    container.innerHTML = '<div class="spinner"></div> Loading Form-D...';
    try {
        const res = await fetch(`/api/cases/${caseId}/form-d`);
        const data = await res.json();
        if (data.form_d_content) {
            container.textContent = data.form_d_content;
        } else {
            container.innerHTML = '<div class="empty-state">Error loading Form-D</div>';
        }
    } catch (e) {
        container.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`;
    }
}

function switchReviewTab(tab) {
    document.querySelectorAll('.review-tabs .tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
    document.getElementById('tab-extractions').classList.toggle('active', tab === 'extractions');
    document.getElementById('tab-action-plan').classList.toggle('active', tab === 'action-plan');
    const formDTab = document.getElementById('tab-form-d');
    if (formDTab) formDTab.classList.toggle('active', tab === 'form-d');
}

// ─── Dashboard ──────────────────────────────────────────────
async function loadDashboard() {
    const dept = document.getElementById('dept-filter').value;
    try {
        const res = await fetch(`/api/dashboard${dept ? '?department=' + encodeURIComponent(dept) : ''}`);
        const data = await res.json();
        const s = data.stats;

        document.getElementById('stats-grid').innerHTML = `
            <div class="stat-card"><div class="stat-label">Total Cases</div><div class="stat-value primary">${s.total_cases}</div></div>
            <div class="stat-card"><div class="stat-label">Pending Review</div><div class="stat-value amber">${s.pending_review}</div></div>
            <div class="stat-card"><div class="stat-label">Approved</div><div class="stat-value emerald">${s.approved}</div></div>
            <div class="stat-card"><div class="stat-label">Critical Actions</div><div class="stat-value red">${s.critical_actions}</div></div>
            <div class="stat-card"><div class="stat-label">Total Extractions</div><div class="stat-value cyan">${s.total_extractions}</div></div>`;

        const select = document.getElementById('dept-filter');
        if (select.options.length <= 1 && data.departments.length > 0) {
            data.departments.forEach(d => { const o = document.createElement('option'); o.value = d; o.textContent = d; select.appendChild(o); });
        }

        // Update security/residency info
        if (data.security) {
            const modeSpan = document.getElementById('residency-mode');
            if (modeSpan) {
                modeSpan.textContent = `${data.security.inference_mode.charAt(0).toUpperCase() + data.security.inference_mode.slice(1)} Inference`;
                const dot = modeSpan.previousElementSibling;
                if (dot) dot.className = `ai-dot ${data.security.inference_mode === 'cloud' || data.security.inference_mode === 'hybrid' ? 'active' : 'inactive'}`;
            }
        }

        const tbody = document.getElementById('dashboard-tbody');
        const empty = document.getElementById('dashboard-empty');
        if (data.action_plans.length === 0) { tbody.innerHTML = ''; empty.style.display = 'block'; return; }
        empty.style.display = 'none';
        tbody.innerHTML = data.action_plans.map(p => {
            const priCls = `pri-${p.priority}`;
            return `<tr>
                <td><span class="priority-badge ${priCls}">${p.priority}</span></td>
                <td><strong>${p.case_title || 'Case #' + p.case_id}</strong><br><span style="font-size:0.75rem;color:var(--text-dim)">${p.case_number || ''}</span></td>
                <td>${p.description.substring(0, 120)}${p.description.length > 120 ? '...' : ''}</td>
                <td>${p.responsible_department || '-'}</td>
                <td>${p.deadline || '-'}</td>
                <td><span class="ap-type type-${p.action_type}">${p.action_type}</span></td>
            </tr>`;
        }).join('');
    } catch (e) { showToast('Error loading dashboard: ' + e.message, 'error'); }
}

// ─── Audit Trail ────────────────────────────────────────────
async function loadAuditTrail() {
    try {
        const res = await fetch('/api/audit');
        const logs = await res.json();
        const tbody = document.getElementById('audit-tbody');
        if (logs.length === 0) { tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:var(--text-dim);padding:2rem">No audit records yet.</td></tr>'; return; }
        tbody.innerHTML = logs.map(l => `<tr>
            <td style="font-size:0.78rem;color:var(--text-dim)">${new Date(l.timestamp).toLocaleString()}</td>
            <td>#${l.case_id}</td>
            <td>${l.entity_type}</td>
            <td><span class="ext-status-label" style="background:${l.action === 'approve' ? 'rgba(16,185,129,0.15);color:var(--emerald)' : l.action === 'reject' ? 'rgba(239,68,68,0.15);color:var(--red)' : l.action === 'edit' ? 'rgba(6,182,212,0.15);color:var(--cyan)' : 'rgba(99,102,241,0.15);color:var(--primary)'}">${l.action}</span></td>
            <td>${l.field_name || '-'}</td>
            <td>${l.reviewer}</td>
            <td style="font-size:0.78rem">${l.new_value ? l.new_value.substring(0, 60) : '-'}</td>
        </tr>`).join('');
    } catch (e) { showToast('Error loading audit trail', 'error'); }
}

async function loadPiiLogs() {
    try {
        const res = await fetch('/api/security/pii-logs');
        const logs = await res.json();
        const tbody = document.getElementById('pii-audit-tbody');
        if (logs.length === 0) {
            tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;color:var(--text-dim);padding:2rem">No PII access records yet.</td></tr>';
            return;
        }
        tbody.innerHTML = logs.map(l => `<tr>
            <td style="font-size:0.78rem;color:var(--text-dim)">${new Date(l.timestamp).toLocaleString()}</td>
            <td>#${l.case_id}</td>
            <td>${l.accessor}</td>
            <td><strong>${l.field_name}</strong></td>
            <td><span class="ext-status-label" style="background:rgba(168, 85, 247, 0.15);color:var(--purple)">${l.access_type}</span></td>
            <td>${l.ip_address || '-'}</td>
            <td>${l.purpose || '-'}</td>
        </tr>`).join('');
    } catch (e) { showToast('Error loading PII logs', 'error'); }
}

// ─── Inference Mode Switcher ────────────────────────────────
document.getElementById('ai-mode-toggle')?.addEventListener('click', () => {
    const selector = document.getElementById('ai-mode-selector');
    selector.style.display = selector.style.display === 'none' ? 'block' : 'none';
});

async function switchInferenceMode(mode) {
    try {
        const res = await fetch('/api/settings/inference-mode', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Reviewer-Token': REVIEWER_TOKEN
            },
            body: JSON.stringify({ mode })
        });
        const data = await res.json();
        if (data.success) {
            updateModeDisplay(mode);
            document.getElementById('ai-mode-selector').style.display = 'none';
            showToast(`Switched to ${mode.toUpperCase()} inference`, 'success');
        } else {
            showToast(data.error, 'error');
        }
    } catch (e) {
        showToast('Failed to switch mode: ' + e.message, 'error');
    }
}

function updateModeDisplay(mode) {
    const label = document.getElementById('residency-mode');
    const dot = document.getElementById('ai-dot');
    const modeLabels = { cloud: 'Cloud Inference', local: 'Local Inference', hybrid: 'Hybrid Mode' };
    label.textContent = modeLabels[mode] || mode;
    dot.className = 'ai-dot ' + (mode === 'local' ? 'local' : 'active');
}

async function loadCurrentMode() {
    try {
        const res = await fetch('/api/settings/inference-mode');
        const data = await res.json();
        updateModeDisplay(data.mode);
    } catch (e) { /* silent */ }
}

// ─── Toasts ─────────────────────────────────────────────────
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    const icon = type === 'success' ? 'check-circle' : type === 'error' ? 'exclamation-circle' : 'info-circle';
    toast.innerHTML = `<i class="fas fa-${icon}"></i> ${message}`;
    container.appendChild(toast);
    setTimeout(() => { toast.style.opacity = '0'; setTimeout(() => toast.remove(), 300); }, 4000);
}

// ─── Init ───────────────────────────────────────────────────
updatePendingBadge();
loadCurrentMode();
