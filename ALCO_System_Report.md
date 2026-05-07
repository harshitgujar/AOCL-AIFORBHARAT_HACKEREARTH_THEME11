# ALCO — Agentic Legal Compliance Orchestrator

## Complete System Walkthrough & Technical Architecture Report

**Date:** 7 May 2026  
**System Version:** ALCO v1.0.4  
**AI Mode:** Gemini API (Hybrid Cloud/Local)  
**Test Document:** `dirty_judgment_test_2.pdf` — Scanned, skewed, stamp-overlaid court judgment  
**Compliance:** DPDP Act 2023, Karnataka Conduct of Government Litigation Rules, 2025

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [System Architecture](#system-architecture)
3. [End-to-End Walkthrough](#end-to-end-walkthrough)
   - [Stage 1: Upload & Process](#stage-1-upload--process)
   - [Stage 2: Cases Pending Review](#stage-2-cases-pending-review)
   - [Stage 3: Extractions Panel](#stage-3-review-screen--extractions-panel)
   - [Stage 4: Action Plan](#stage-4-review-screen--action-plan)
   - [Stage 5: Form-D ATR](#stage-5-review-screen--form-d-atr)
   - [Stage 6: Compliance Dashboard](#stage-6-compliance-dashboard)
   - [Stage 7: Audit Trail](#stage-7-audit--compliance--verification-logs)
   - [Stage 8: PII Access Logs](#stage-8-audit--compliance--pii-access-logs)
4. [Technical Architecture — File Breakdown](#technical-architecture--file-by-file-breakdown)
5. [Data Flow Sequence](#data-flow-sequence)
6. [Security & Compliance Features](#security--compliance-features)
7. [AI Pipeline Details](#ai-pipeline-details)
8. [Summary Statistics](#summary-statistics)

---

## Executive Summary

ALCO (Agentic Legal Compliance Orchestrator) is a production-grade AI system designed to automate the processing of court judgments for government compliance. It ingests raw court order PDFs — including degraded, scanned, or stamp-overlaid "dirty" documents — and produces structured compliance outputs through a 6-stage agentic pipeline:

1. **Document Ingestion** — Secure upload with authentication and background processing
2. **Dirty PDF Preprocessing** — Deskewing, contrast enhancement, noise reduction, stamp mitigation
3. **AI Extraction** — Multimodal extraction via Gemini API with Ollama local and regex fallbacks
4. **Compliance Engine** — Limitation Logic Engine (LLE) for statutory deadline calculation
5. **Human-in-the-Loop Review** — Approve/Edit/Reject workflow with visual grounding
6. **DPDP Security Layer** — AES-256-CBC PII encryption, immutable audit trail, data residency controls

The system is fully operational, processing **32 cases** with **159 extractions** to date, and is ready for judicial demonstration.

---

## System Architecture

### High-Level Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ALCO — 6-Stage Agentic Pipeline                     │
├─────────────┬──────────────┬──────────────┬────────────┬─────────┬─────────┤
│  Stage 1    │   Stage 2    │   Stage 3    │  Stage 4   │ Stage 5 │ Stage 6 │
│  INGEST     │  PREPROCESS  │  EXTRACT     │ COMPLIANCE │ REVIEW  │ SECURITY│
│             │              │              │            │         │         │
│ PDF Upload  │ Deskew       │ Gemini Flash │ LLE Engine │ Approve │ AES-256 │
│ Auth Token  │ Denoise      │ Ollama Local │ Gemini Pro │ Edit    │ PII Log │
│ Background  │ Stamp Remove │ Rule-Based   │ Rule-Based │ Reject  │ Audit   │
│ Thread      │ Sharpen      │ Multimodal   │ Deadlines  │ Form-D  │ DPDP    │
└─────────────┴──────────────┴──────────────┴────────────┴─────────┴─────────┘
```

### Component Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                          FRONTEND (SPA)                              │
│  index.html  ←→  app.js  ←→  styles.css                            │
│  Upload │ Cases List │ Review │ Dashboard │ Audit                   │
└────────────────────────┬─────────────────────────────────────────────┘
                         │ REST API (JSON)
                         ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     FLASK APPLICATION (app.py)                       │
│                                                                      │
│  /api/upload          → PDF ingestion + background thread            │
│  /api/cases           → CRUD operations                              │
│  /api/cases/{id}      → Case detail with extractions + plans         │
│  /api/extractions     → Verify (approve/edit/reject)                 │
│  /api/action-plans    → Verify (approve/edit/reject)                 │
│  /api/cases/{id}/form-d → Automated Form-D ATR generation           │
│  /api/dashboard       → Aggregate stats + department filter          │
│  /api/audit           → Immutable verification log                   │
│  /api/security/pii-logs → DPDP Section 16 access records            │
│  /api/pdf/{id}/page   → Page-level rendering for visual grounding   │
│                                                                      │
│  Auth: X-Reviewer-Token header on all mutating endpoints             │
└───┬──────────┬──────────────┬───────────────┬───────────────┬────────┘
    │          │              │               │               │
    ▼          ▼              ▼               ▼               ▼
┌────────┐ ┌──────────┐ ┌───────────┐ ┌──────────┐ ┌──────────────┐
│PDF Pre-│ │PDF       │ │AI Engine  │ │Database  │ │Security      │
│process │ │Processor │ │           │ │          │ │              │
│        │ │          │ │ Gemini API│ │ SQLite   │ │ PIIEncryptor │
│Deskew  │ │Text Ext. │ │ Ollama   │ │ WAL Mode │ │ AES-256-CBC  │
│Denoise │ │Block Ext.│ │ Rule-Rx  │ │ CRUD     │ │ PII Detection│
│Stamp   │ │Page Img  │ │ LLE      │ │ Quota    │ │ Access Log   │
│Sharpen │ │Search    │ │ Cache    │ │ Stats    │ │ Residency    │
└────────┘ └──────────┘ └───┬──┬───┘ └──────────┘ └──────────────┘
                            │  │
                   ┌────────┘  └────────┐
                   ▼                    ▼
            ┌────────────┐      ┌──────────────┐
            │ Gemini API │      │ Ollama Local │
            │ Flash+Pro  │      │ llama3       │
            │ Multimodal │      │ Data Sov.    │
            └────────────┘      └──────────────┘
```

### Database Schema

```
┌──────────────────────┐     ┌───────────────────────┐
│       cases          │     │     extractions        │
├──────────────────────┤     ├───────────────────────┤
│ id (PK)              │────▶│ id (PK)               │
│ case_number          │     │ case_id (FK)           │
│ case_title           │     │ field_name             │
│ court_name           │     │ field_value (encrypted)│
│ date_of_order        │     │ confidence             │
│ pdf_filename         │     │ source_text            │
│ pdf_path             │     │ page_number            │
│ raw_text             │     │ bbox                   │
│ page_count           │     │ category               │
│ status               │     │ status                 │
│ created_at           │     │ created_at             │
│ updated_at           │     └───────────────────────┘
└──────────────────────┘
         │
         │              ┌───────────────────────┐
         │              │    action_plans        │
         │              ├───────────────────────┤
         └─────────────▶│ id (PK)               │
                        │ case_id (FK)           │
                        │ action_type            │
                        │ description            │
                        │ responsible_department │
                        │ deadline               │
                        │ priority               │
                        │ nature_of_action       │
                        │ rationale              │
                        │ status                 │
                        │ created_at             │
                        └───────────────────────┘

┌──────────────────────┐     ┌───────────────────────┐
│     audit_log        │     │     api_usage          │
├──────────────────────┤     ├───────────────────────┤
│ id (PK)              │     │ date (PK)             │
│ case_id (FK)         │     │ flash_calls           │
│ entity_type          │     │ pro_calls             │
│ entity_id            │     └───────────────────────┘
│ action               │
│ field_name           │
│ old_value            │
│ new_value            │
│ reviewer             │
│ timestamp            │
└──────────────────────┘
```

---

## End-to-End Walkthrough

### Stage 1: Upload & Process

The landing page provides a drag-and-drop interface for uploading court judgment PDFs. The system supports both clean digital PDFs and degraded scanned documents up to 50MB.

**Key UI Elements:**
- Drag & drop zone with file browser fallback
- Sidebar navigation: Upload, Pending Review (with live badge count), Dashboard, Audit
- Status bar: Hybrid Mode indicator + DPDP Compliance badge

![ALCO Homepage](report_assets/01_homepage.png)

**Processing Pipeline (Background):**
```
Upload → Auth Check → Save File → Background Thread →
  Step 0: Preprocess (deskew, denoise, stamp removal) →
  Step 1: Text Extraction (original PDF + OCR fallback) →
  Step 2: AI Extraction (Gemini Flash multimodal) →
  Step 3: Action Plan (Gemini Pro + LLE) →
  Status: pending_review
```

> **Note:** Processing runs in a background thread. The frontend polls `/api/cases/{id}` every 3 seconds until status transitions from `processing` → `pending_review`.

---

### Stage 2: Cases Pending Review

After processing completes, cases appear in the review queue with AI-extracted metadata. Each case card displays:

- **Case Title** — AI-extracted or filename fallback
- **Case Number** — Writ Petition / Civil Appeal / SLP number
- **Court Name** — High Court / Supreme Court identification
- **Date of Order** — Extracted from judgment text
- **Page Count** — Total pages in the document
- **Status Badge** — `PENDING REVIEW`, `APPROVED`, `PROCESSING`, `FAILED`

![Cases Pending Review](report_assets/02_cases_list.png)

**Visible cases include:**
| Case | Court | Pages | Status |
|------|-------|-------|--------|
| 2020 Pramod Yadav vs State of MP | High Court of Judicature for MP | 26 | ✅ Approved |
| `dirty_judgment_test_2.pdf` | (Scanned) | 2 | Pending Review |
| `dirty_judgment_test_1.pdf` | (Scanned) | 2 | Pending Review |
| Ravi Kumar vs Nagar Palaika Parishad | High Court of MP at Jabalpur | 8 | Pending Review |

---

### Stage 3: Review Screen — Extractions Panel

The split-pane review interface shows AI-extracted fields on the left and the source document on the right. Each extraction includes:

- **Field Name** and **Category** — `case_details`, `parties`, `orders`, `timelines`, `legal_references`, `summary`
- **Confidence Score** — Color-coded: 🟢 High (≥85%), 🟡 Medium (≥60%), 🔴 Low (<60%)
- **Source Text** — Clickable quote that navigates to the exact page and bounding box in the PDF viewer
- **Actions** — Approve ✓ | Edit ✏️ | Reject ✗

![Extractions Panel](report_assets/03_extractions.png)

**Visual Grounding System:**
- Each extraction is linked to its exact bounding box `[x0, y0, x1, y1]` in the PDF
- Clicking the source text navigates the PDF viewer to the correct page
- A highlight overlay is rendered at the bounding box coordinates
- Smart Page Locator: if text isn't found on the suggested page, it performs a global search

---

### Stage 4: Review Screen — Action Plan

The Action Plan tab shows AI-generated compliance tasks derived from the judgment. Each action item contains:

| Field | Description |
|-------|-------------|
| **Action Type** | `review`, `appeal`, `compliance`, `filing`, `payment` |
| **Priority** | `critical`, `high`, `medium`, `low` — color-coded badges |
| **Department** | Responsible government department |
| **Deadline** | Computed from order date + statutory limitation periods |
| **Nature of Action** | Category label (e.g., "Document Review & Verification") |
| **Rationale** | Legal justification explaining why this action is required |

![Action Plan](report_assets/04_action_plan.png)

**Actions generated for the dirty test case:**

| # | Type | Priority | Department | Deadline | Description |
|---|------|----------|------------|----------|-------------|
| 1 | REVIEW | High | Legal Department | 3 working days | Verify all AI-extracted information for accuracy |
| 2 | APPEAL | High | Legal Department | 30 days (Limitation Act) | Evaluate grounds for appeal or review petition |
| 3 | REVIEW | Medium | IT / Case Management | 2 working days | Update case management system and set reminders |

**Limitation Logic Engine (LLE):**
- Automatically calculates appeal deadlines based on the court level
- High Court / Supreme Court: **90 days** (Section 12(1), Limitation Act 1963)
- Lower Courts: **30 days**
- Excludes the day of the order per statutory rules
- Inserted as a `critical` priority action at the top of the plan

---

### Stage 5: Review Screen — Form-D ATR

The Form-D ATR (Action Taken Report) tab auto-generates the formal compliance document as per **Karnataka Conduct of Government Litigation Rules, 2025**.

This is a ready-to-file regulatory report containing:

1. **Header** — Form-D designation and regulatory reference
2. **Case Identification** — Title, Number, Court, Date of Order
3. **Extractions Summary** — All AI-extracted data points
4. **Parawise Remarks / Action Plan** — Numbered compliance actions with priority, department, and deadline

![Form-D ATR](report_assets/05_form_d_atr.png)

**Sample Form-D Output:**
```
FORM-D: FINAL ORDER/JUDGMENT REPORT
Karnataka Conduct of Government Litigation Rules, 2025
============================================================

1. Case Title: [extracted]
2. Case Number: [extracted]
3. Court: [extracted]
4. Date of Order: [extracted]

5. EXTRACTIONS SUMMARY:
   - Legal Domain: General Law
   - [All AI-extracted fields]

6. PARAWISE REMARKS / ACTION PLAN:
   [1] Action: REVIEW (HIGH Priority)
       Description: Review the complete judgment...
       Department: Legal Department
       Deadline: Within 3 working days
   [2] Action: APPEAL (HIGH Priority)
       Description: Evaluate whether the judgment warrants...
       Department: Legal Department
       Deadline: Within 30 days of order (Limitation Act)
```

---

### Stage 6: Compliance Dashboard

The executive dashboard provides organizational compliance metrics at a glance with department-level filtering.

![Compliance Dashboard](report_assets/06_dashboard.png)

**Key Metrics:**

| Metric | Value | Description |
|--------|-------|-------------|
| Total Cases | **32** | All uploaded judgments |
| Pending Review | **23** | Awaiting human verification |
| Approved | **6** | Fully reviewed and approved |
| Critical Actions | **1** | Court-directed actions requiring immediate compliance |
| Total Extractions | **159** | AI-extracted data points across all cases |

**Dashboard Features:**
- **Department Filter** — Filter action plans by: Legal Department, Administrative Department, IT / Case Management, Litigation Cell
- **Action Table** — Shows approved action plans with case linkage, description, department, deadline, and type
- **Data Residency Indicator** — Displays current inference mode (Cloud/Hybrid/Local) with status dot

---

### Stage 7: Audit & Compliance — Verification Logs

The immutable audit trail records every action taken on every case, providing a complete chain of custody for legal compliance.

![Audit Trail](report_assets/07_audit_trail.png)

**Audit Log Fields:**

| Column | Description |
|--------|-------------|
| Timestamp | Precise datetime of the action |
| Case ID | Which case was affected |
| Entity | `case`, `extraction`, or `action_plan` |
| Action | `UPLOAD`, `PROCESS`, `EXTRACT`, `APPROVE`, `EDIT`, `REJECT` |
| Field | Specific field affected (e.g., "preprocessing") |
| Reviewer | Who performed the action (System, AI Engine, PDF Cleaner, Reviewer) |
| Details | JSON metadata payload |

**Lifecycle Example — Case #32 (Dirty PDF):**
```
1. UPLOAD  by System        → PDF file received
2. PROCESS by PDF Cleaner   → {"original_pages": 2, "pages_cleaned": 2, "pages_skipped": 0}
3. EXTRACT by AI Engine     → Extraction pipeline completed
4. PROCESS by AI Engine     → Action plan generated
```

---

### Stage 8: Audit & Compliance — PII Access Logs

DPDP Act Section 16 compliance requires logging all access to Personally Identifiable Information.

![PII Access Logs](report_assets/08_pii_logs.png)

**PII Log Fields:**

| Column | Description |
|--------|-------------|
| Timestamp | When the access occurred |
| Case ID | Which case's PII was accessed |
| Accessor | Identity of the accessing user/system |
| Field Name | Which PII field (Petitioner, Respondent, Counsel) |
| Access Type | `view`, `export`, `modify` |
| IP Address | Network origin of the request |
| Purpose | Reason for access |

---

## Technical Architecture — File-by-File Breakdown

### Backend Components

| File | Lines | Purpose | Key Technologies |
|------|-------|---------|-----------------|
| `app.py` | 507 | Flask application, REST API routes, background processing orchestrator | Flask, Threading, PyMuPDF |
| `ai_engine.py` | 616 | Gemini API integration, extraction prompt engineering, LLE, caching | google-generativeai, requests, hashlib |
| `pdf_preprocessor.py` | 249 | Dirty PDF cleaning pipeline (deskew, denoise, stamp removal) | PyMuPDF, Pillow, NumPy |
| `pdf_processor.py` | 102 | Text extraction, page rendering, text search, metadata extraction | PyMuPDF (fitz) |
| `database.py` | 352 | SQLite CRUD operations, API quota tracking, dashboard aggregation | sqlite3, WAL mode, PRAGMA |
| `security.py` | ~200 | PII encryption (AES-256-CBC), access logging, data residency config | cryptography, Fernet |

### Frontend Components

| File | Purpose |
|------|---------|
| `templates/index.html` | Single-page application shell with all views (Upload, Cases, Review, Dashboard, Audit) |
| `static/js/app.js` | Client-side logic: upload with polling, review workflow, dashboard, audit tabs |
| `static/css/styles.css` | Design system: glassmorphism cards, confidence badges, priority colors, responsive layout |

### Support Files

| File | Purpose |
|------|---------|
| `.env` | Environment configuration (API keys, port, auth token, deploy mode) |
| `requirements.txt` | Python dependencies |
| `generate_dirty_test.py` | Generates synthetic dirty/scanned PDFs for stress testing |
| `database/alco.db` | SQLite database with WAL journaling |
| `database/cache/` | MD5-keyed JSON cache for API response deduplication |

---

## Data Flow Sequence

```
USER                    FRONTEND                 FLASK API              BACKGROUND THREAD
 │                         │                         │                         │
 │  Upload PDF             │                         │                         │
 │────────────────────────▶│                         │                         │
 │                         │  POST /api/upload       │                         │
 │                         │────────────────────────▶│                         │
 │                         │                         │  Auth check             │
 │                         │                         │  Save file              │
 │                         │                         │  Create case (DB)       │
 │                         │                         │  Launch thread ─────────▶
 │                         │  {case_id, "processing"}│                         │
 │                         │◀────────────────────────│                         │
 │                         │                         │                         │
 │                         │  Poll: GET /cases/{id}  │   Step 0: Preprocess    │
 │                         │────────────────────────▶│   (deskew, denoise)     │
 │                         │  {status: "processing"} │                         │
 │                         │◀────────────────────────│   Step 1: Extract Text  │
 │                         │                         │   (original PDF + OCR)  │
 │                         │  Poll: GET /cases/{id}  │                         │
 │                         │────────────────────────▶│   Step 2: AI Extract    │
 │                         │  {status: "extracted"}  │   (Gemini Flash + imgs) │
 │                         │◀────────────────────────│                         │
 │                         │                         │   Step 3: Action Plan   │
 │                         │  Poll: GET /cases/{id}  │   (Gemini Pro + LLE)    │
 │                         │────────────────────────▶│                         │
 │                         │  {status: "pending_review", extractions, plans}   │
 │                         │◀────────────────────────│◀─────────────────────────
 │                         │                         │
 │  Review & Approve       │                         │
 │────────────────────────▶│                         │
 │                         │  POST /extractions/verify│
 │                         │────────────────────────▶│
 │                         │                         │  Update DB + Audit Log
 │                         │  {success: true}        │  + Feedback Loop (JSONL)
 │                         │◀────────────────────────│
```

---

## Security & Compliance Features

### 1. Authentication Layer

All mutating API endpoints require the `X-Reviewer-Token` header:
```
X-Reviewer-Token: alco_secret_demo_2026
```
Protected endpoints: `/api/upload`, `/api/extractions/{id}/verify`, `/api/action-plans/{id}/verify`, `/api/cases/{id}/approve-all`, `/api/cases/{id}/finalize`

### 2. PII Encryption (DPDP Act Compliance)

| Feature | Implementation |
|---------|---------------|
| Detection | Automatic PII field detection (Petitioner, Respondent, Counsel, etc.) |
| Encryption | AES-256-CBC via `PIIEncryptor` class |
| At-Rest | Encrypted values stored in SQLite |
| Access | Decrypted on-the-fly only for authorized viewers |
| Logging | Every PII access recorded with accessor, IP, timestamp, purpose |

### 3. Data Residency Configuration

| Mode | Setting | Behavior |
|------|---------|----------|
| Cloud | `ALCO_DEPLOY_MODE=cloud` | All AI via Gemini API |
| Local | `ALCO_DEPLOY_MODE=local` | Ollama-only, data never leaves machine |
| Hybrid | `ALCO_DEPLOY_MODE=hybrid` | Cloud API with automatic local fallback |

### 4. API Quota Protection

| Model | Daily Limit | Purpose |
|-------|-------------|---------|
| Gemini Flash | 1,450 calls/day | Extraction pipeline |
| Gemini Pro | 45 calls/day | Action plan generation |

Implementation: Atomic SQL check-and-increment to prevent race conditions in concurrent processing threads.

### 5. Feedback Loop (Continuous Learning)

When a reviewer **edits** an extraction, the correction is logged to `training_data/ollama_finetune.jsonl`:
```json
{
  "prompt": "Extract Case Number from the following text:\n...",
  "completion": "WP(C) 8942/2024",
  "rejected_completion": "8942 OF 2024",
  "case_id": 32,
  "timestamp": "2026-05-07T21:30:00"
}
```
This dataset enables future fine-tuning of the local Ollama model for improved accuracy.

---

## AI Pipeline Details

### Extraction Pipeline — Triple Fallback Architecture

```
                    ┌─────────────────────┐
                    │  Gemini Flash API    │  ← Primary (Cloud)
                    │  Multimodal: Text +  │
                    │  Page Images (200dpi)│
                    └────────┬────────────┘
                             │ Failed / Quota Hit
                             ▼
                    ┌─────────────────────┐
                    │  Ollama Local       │  ← Secondary (Local)
                    │  llama3 model       │
                    │  Multimodal support │
                    └────────┬────────────┘
                             │ Failed / Not Running
                             ▼
                    ┌─────────────────────┐
                    │  Rule-Based Regex   │  ← Deterministic Fallback
                    │  quick_extract_meta │
                    │  Pattern matching   │
                    └─────────────────────┘
```

### Dirty PDF Preprocessing Pipeline

```
Input: Scanned PDF with skew, noise, stamps
  │
  ├── 1. Quality Analysis (DPI, contrast, text density)
  │     └── If clean digital → BYPASS (return original)
  │
  ├── 2. Deskew (projection profile variance optimization)
  │     └── Test angles -5° to +5° at 0.5° steps
  │
  ├── 3. Grayscale Conversion
  │
  ├── 4. Contrast Enhancement (adaptive factor based on dynamic range)
  │
  ├── 5. Brightness Normalization (factor: 1.1)
  │
  ├── 6. Denoise (3x3 median filter for salt-and-pepper noise)
  │
  ├── 7. Sharpen (edge recovery after denoising)
  │
  ├── 8. Stamp Mitigation (LUT-based threshold: mid-gray pixels → white)
  │
  └── Output: Cleaned image-PDF (*_cleaned.pdf) + Quality Report JSON
```

### Limitation Logic Engine (LLE)

```
Input: Court Name + Date of Order (from extractions)

  1. Parse date (supports: DD Month YYYY, DD/MM/YYYY, YYYY-MM-DD, etc.)
  2. Exclude day of order: start_date = order_date + 1 day
  3. Determine limitation period:
     - High Court / Supreme Court → 90 days
     - Lower Courts → 30 days
  4. Calculate: deadline = start_date + limitation_days
  5. Insert "appeal" action with "critical" priority

Output: Appeal deadline action plan entry with LLE rationale
```

---

## Summary Statistics

| Metric | Value |
|--------|-------|
| Total Cases Processed | **32** |
| Total AI Extractions | **159** |
| Cases Pending Review | **23** |
| Cases Approved | **6** |
| Critical Actions | **1** |
| Unique Departments | **4** (Legal, Administrative, IT, Litigation Cell) |
| AI Mode | Gemini Cloud (Hybrid with Local Fallback) |
| Database | SQLite with WAL Mode |
| PII Encryption | AES-256-CBC |
| DPDP Compliance | ✅ Active |
| Authentication | Token-based (X-Reviewer-Token) |
| API Quota | Flash: 1,450/day, Pro: 45/day |

---

## Technology Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Backend | Python + Flask | 3.12 / 3.x |
| AI (Cloud) | Google Gemini API | Flash + Pro |
| AI (Local) | Ollama | llama3 |
| PDF Processing | PyMuPDF (fitz) | 1.27.2 |
| Image Processing | Pillow + NumPy | Latest |
| Database | SQLite3 | WAL Mode |
| Encryption | cryptography (Fernet) | AES-256-CBC |
| Frontend | Vanilla HTML/CSS/JS | SPA Architecture |

---

*Report generated by ALCO System v1.0.4 — Agentic Legal Compliance Orchestrator*  
*© 2026 | For Judicial Demonstration Purposes*
