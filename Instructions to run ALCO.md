# 🏛️ ALCO — Agentic Legal Compliance Orchestrator

> **AI-powered court judgment analysis platform for government compliance with human-verified action plans, DPDP Act compliance, and secure data residency.**

---

## 📋 Table of Contents

1. [Project Overview](#project-overview)
2. [System Architecture](#system-architecture)
3. [Installation & Setup](#installation--setup)
4. [How the System Works](#how-the-system-works)
5. [UI Components & Features](#ui-components--features)
6. [Backend Architecture](#backend-architecture)
7. [Database Schema](#database-schema)
8. [Security & Compliance](#security--compliance)
9. [API Reference](#api-reference)
10. [Configuration](#configuration)
11. [Troubleshooting](#troubleshooting)

---

## 🎯 Project Overview

**ALCO** is a specialized legal technology platform designed for government agencies to:
- **Automate** extraction of key information from unstructured court judgments
- **Intelligently** generate compliance action plans based on court orders
- **Securely** encrypt and audit personally identifiable information (PII)
- **Verify** AI-generated insights through human-in-the-loop review
- **Track** compliance activities with complete audit trails

### Key Features
✅ **Dirty PDF Handling** — Automatically cleans scanned PDFs (deskewing, contrast enhancement, stamp removal)
✅ **AI-Powered Extraction** — Uses Google Gemini API for intelligent judgment analysis
✅ **DPDP Compliance** — Encrypts PII at rest using Fernet encryption
✅ **Human-in-the-Loop** — Side-by-side PDF viewer for verification
✅ **Audit Trails** — Complete logging of all actions and decisions
✅ **Data Residency Ready** — Can run locally or on-premise for sensitive environments
✅ **Modern Light UI** — Clean, responsive interface for government users

---

## 🏗️ System Architecture

### 6-Stage Processing Pipeline

```
┌─────────────────────────────────────────────────────────────┐
│ STAGE 1: PDF INGESTION & CLEANING                            │
├─────────────────────────────────────────────────────────────┤
│ • PDF Preprocessor: Deskew, enhance contrast, remove stamps   │
│ • Handles both digital and scanned PDFs                       │
│ • Output: Cleaned PDF ready for extraction                    │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STAGE 2: TEXT & BOUNDING BOX EXTRACTION                      │
├─────────────────────────────────────────────────────────────┤
│ • PyMuPDF extracts text with bounding box coordinates        │
│ • Enables side-by-side verification in UI                    │
│ • Handles multi-page documents                               │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STAGE 3: AI EXTRACTION (GEMINI / LOCAL)                      │
├─────────────────────────────────────────────────────────────┤
│ • Extracts: Case Details, Parties, Court Orders, Deadlines   │
│ • Assigns confidence scores (High/Medium/Low)                │
│ • Encrypts PII fields (petitioner, respondent, judges)       │
│ • Output: Structured extractions in database                 │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STAGE 4: INTELLIGENT ACTION PLANNING                         │
├─────────────────────────────────────────────────────────────┤
│ • Analyzes extractions for compliance requirements           │
│ • Generates actions: Appeals, Filings, Compliance reviews    │
│ • Assigns responsible departments and deadlines              │
│ • Prioritizes by urgency (Critical/High/Medium/Low)          │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STAGE 5: HUMAN REVIEW & VERIFICATION                         │
├─────────────────────────────────────────────────────────────┤
│ • Side-by-side PDF + Extractions + Action Plan               │
│ • Reviewer: Approve / Edit / Reject each item                │
│ • All changes logged with reviewer name and timestamp        │
│ • Complete audit trail maintained                            │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STAGE 6: SECURE STORAGE & DASHBOARD                          │
├─────────────────────────────────────────────────────────────┤
│ • SQLite with WAL mode for concurrent access                 │
│ • PII encrypted at rest                                      │
│ • Action plans available in compliance dashboard             │
│ • Real-time statistics and department tracking               │
└─────────────────────────────────────────────────────────────┘
```

---

## 🚀 Installation & Setup

### Prerequisites
- **Python 3.9+**
- **pip** (Python package manager)
- **Google Gemini API Key** (for AI extraction) — [Get Key](https://makersuite.google.com/app/apikey)
- **macOS/Linux/Windows** (tested on macOS)

### Step 1: Clone & Install Dependencies

```bash
cd /path/to/alcofinal
pip install -r requirements.txt
```

### Step 2: Configure Environment Variables

Create a `.env` file in the project root:

```env
# Google Gemini API Configuration
GOOGLE_API_KEY=your_api_key_here

# Reviewer Token (for production security)
REVIEWER_TOKEN=your_secret_token_2026

# Data Residency (optional)
DATA_RESIDENCY_MODE=hybrid  # or 'on_premise' or 'cloud'

# Flask Configuration
FLASK_ENV=development
FLASK_DEBUG=True
```

### Step 3: Initialize Database

The database automatically initializes on first run, but you can manually reset:

```bash
rm -rf database/alco.db
python3 app.py
```

### Step 4: Run the Application

```bash
python3 app.py
```

The application will start at:
```
🌐 http://localhost:5001
```

---

## 🔄 How the System Works

### User Workflow

#### **1️⃣ Upload & Process**
1. User uploads court judgment PDF (drag & drop or browse)
2. System automatically preprocesses the PDF
3. Background job extracts text and AI extracts structured data
4. User redirected to "Cases Pending Review"

#### **2️⃣ Review Case**
1. User selects case from "Cases Pending Review"
2. Interface shows 3 tabs:
   - **Extractions** — Key data points with confidence scores
   - **Action Plan** — Compliance actions to take
   - **Form-D ATR** — Structured response document
3. Side-by-side PDF viewer highlights extracted text
4. User can: Approve, Edit, or Reject each item

#### **3️⃣ Finalize Case**
1. User clicks "Approve All" or selectively approves items
2. Reviewer can edit values directly in modal
3. Click "Finalize" to lock case and add to approved list
4. System logs all changes with reviewer name

#### **4️⃣ Dashboard & Compliance Tracking**
1. Approved action plans appear in "Compliance Dashboard"
2. View statistics: Cases processed, actions by department, deadlines
3. Filter by department to track specific responsibilities
4. Real-time insight into compliance status

#### **5️⃣ Audit Trail**
1. "Audit & Compliance" section shows:
   - **Verification Log** — All approvals, edits, rejections
   - **PII Access Log** — Encrypted fields and who accessed them
2. Complete traceability for compliance audits

---

## 🎨 UI Components & Features

### 📱 **Sidebar Navigation** (Left Panel)

| Component | Icon | Purpose |
|-----------|------|---------|
| **Logo** | ⚖️ | ALCO branding with gradient effect |
| **Upload & Process** | 📤 | Navigate to PDF upload page |
| **Pending Review** | 📂 | View cases awaiting human verification |
| **Pending Badge** | 🔴 | Shows count of unreviewed cases |
| **Dashboard** | 📊 | View compliance statistics |
| **Audit & Compliance** | 📋 | Access verification and PII logs |
| **AI Status Indicator** | 🟢/🟡 | Shows Gemini API connection status |
| **DPDP Badge** | 🔒 | Indicates DPDP Act compliance |

---

### 📄 **Upload & Process Page**

#### **Upload Area**
- **Drag & Drop Zone** — Visual feedback on hover
- **File Input** — Click to browse files
- **Supported Formats** — PDF (digital or scanned, up to 50MB)

#### **Processing Status** (shows during upload)
- **Spinner Animation** — Visual processing indicator
- **Progress Bar** — Shows extraction progress
- **Status Text** — Updates user on current step:
  - "Extracting text from document"
  - "Analyzing with AI..."
  - "Generating action plan..."

#### **Upload Result** (after completion)
- **Success Message** — Confirmation with case details
- **Case Number** — Auto-extracted from document
- **Page Count** — Number of pages processed
- **Quick Action** — Link to review the case immediately

---

### 📋 **Cases Pending Review Page**

#### **Case Cards** (List View)

Each card displays:
- **Case Icon** — Visual indicator with primary color
- **Case Title** — Name of the case
- **Case Number** — Unique identifier
- **Court Name** — Which court issued judgment
- **Date of Order** — When judgment was issued
- **Status Badge** — Color-coded status:
  - 🟡 **Pending** — Awaiting review
  - 🟢 **Approved** — Reviewer approved
  - 🔴 **Rejected** — Item rejected
  - 🟣 **Processing** — Still being analyzed

#### **Interactive Features**
- **Click Case** → Opens detailed review interface
- **Status Indicator** → Color changes based on review status
- **Hover Effect** → Subtle highlight and translate animation

---

### 🔍 **Case Review Detail Page**

This is the core verification interface with 3 main sections:

#### **A. Review Header**
- **Back Button** — Return to cases list
- **Case Title & Badge** — Shows case info and case number
- **Action Buttons**:
  - **Approve All** ✓ — Quickly approve all extractions
  - **Finalize** ⚖️ — Lock case and add to approved list

---

#### **B. Left Panel — Extraction & Action Plan**

**Three Tabs:**

##### **Tab 1: Extractions** 🔍
Shows all extracted data points:

| Element | Details |
|---------|---------|
| **Field Name** | What was extracted (e.g., "Petitioner") |
| **Confidence Score** | High/Medium/Low badge |
| **Field Value** | Extracted text (encrypted if PII) |
| **Source Reference** | Original text from PDF |
| **Status Label** | Pending/Approved/Edited/Rejected |
| **Action Buttons** | Edit/Approve/Reject options |

**Color Coding:**
- 🟢 **Green border** — Approved extraction
- 🔵 **Cyan border** — User edited this field
- 🔴 **Red border** — Rejected (grayed out)

---

##### **Tab 2: Action Plan** 📋
Shows compliance actions to be taken:

| Element | Details |
|---------|---------|
| **Action Type** | Category badge (Compliance/Appeal/Filing/Enforcement) |
| **Priority** | Critical/High/Medium/Low color badge |
| **Description** | What action needs to be taken |
| **Responsible Department** | Which department must act |
| **Deadline** | When action must be completed |
| **Nature of Action** | Specific compliance requirement |
| **Rationale** | Why this action is required |
| **Status** | Same as extractions (Approved/Edited/Rejected) |

**Type Badges:**
- 🔵 **Compliance** — DPDP/regulatory compliance action
- 🟣 **Appeal** — Appeal filing required
- 🟦 **Filing** — Legal filing required
- 🟧 **Review** — Internal review required
- 🔴 **Enforcement** — Enforcement action required

**Priority Badges:**
- 🔴 **Critical** — Immediate action required
- 🟠 **High** — Urgent action
- 🔵 **Medium** — Standard timeline
- 🟡 **Low** — Routine action

---

##### **Tab 3: Form-D ATR** 📝
Structured response document in machine-readable format:
- JSON-formatted response
- Ready for government filing
- Can be copied or exported

---

#### **C. Right Panel — PDF Viewer**

**Header Controls:**
- **File Icon** — Indicates "Source Document"
- **Previous Page Button** ← — Navigate to previous page
- **Page Counter** — "Page X of Y"
- **Next Page Button** → — Navigate to next page

**Main Viewer:**
- **Full PDF Page Image** — High-resolution PDF rendering
- **Blue Bounding Box** — Highlights which text was extracted
- **Interactive** — Click extractions to jump to source

**Functionality:**
- Synchronizes with extraction cards
- Hover extraction → box highlights in PDF
- Click source reference → PDF scrolls to that page

---

### 📊 **Compliance Dashboard**

#### **Statistics Grid** (Top Section)
4-column grid showing key metrics:

| Stat | Shows | Color |
|------|-------|-------|
| **Cases Processed** | Total uploaded cases | Purple |
| **Pending Review** | Cases awaiting approval | Orange |
| **Approved Plans** | Verified action plans | Green |
| **Critical Actions** | Urgent deadlines | Red |

Each card:
- Large number display
- Descriptive label
- Color-coded for quick scanning
- Hover animation for interactivity

#### **Department Filter** 🏢
- Dropdown showing all departments
- "All Departments" option shows aggregate
- Live filter of action plans table below

#### **Approved Actions Table**
Shows finalized action plans:

| Column | Content |
|--------|---------|
| **Case Number** | From extracted data |
| **Court** | Court of jurisdiction |
| **Action Type** | Type with color badge |
| **Department** | Responsible department |
| **Deadline** | Due date (color by urgency) |
| **Status** | Approved/Completed status |
| **Reviewer** | Who approved it |

**Table Features:**
- Sortable columns (click header)
- Hover highlight rows
- Color-coded deadline urgency
- Pagination for large datasets

---

### 🔐 **Audit & Compliance Tab**

#### **Two Sub-Tabs:**

##### **Verification Log** ✓
Shows all review actions:

| Column | Shows |
|--------|-------|
| **Timestamp** | When action occurred |
| **Case Number** | Which case |
| **Action** | Approve/Edit/Reject |
| **Field** | Which data point |
| **Reviewer** | Who made decision |
| **Changes** | Old → New value |
| **Reason** | Why changed (if edited) |

**Color Indicators:**
- 🟢 Green — Approve actions
- 🟡 Yellow — Edit actions
- 🔴 Red — Reject actions

---

##### **PII Access Log** 🔒
Shows all encrypted field access:

| Column | Shows |
|--------|-------|
| **Timestamp** | Access time |
| **Field Name** | Which PII was accessed |
| **Accessor** | Who accessed it |
| **Case ID** | Which case |
| **Action** | View/Decrypt/Export |
| **Reason** | Purpose of access |

**Compliance Feature:**
- ✅ DPDP Act Section 16 compliant
- ✅ Cannot delete or modify logs
- ✅ Read-only archive of access
- ✅ Automatic timestamp with user ID

---

### 🎨 **Minor UI Components**

#### **Badges & Labels**
- **Status Badges** — Color circles (Pending, Approved, Rejected)
- **Priority Badges** — Colored text labels
- **Confidence Badges** — High/Medium/Low with icons
- **Category Labels** — Small colored tags for extraction categories

#### **Buttons**
| Button Type | Usage |
|------------|-------|
| **Primary (Blue)** | Main actions (Submit, Finalize) |
| **Success (Green)** | Approve, Complete |
| **Danger (Red)** | Reject, Delete |
| **Ghost (Outline)** | Cancel, Back |
| **Small** | Inline actions |

#### **Modal Dialogs**
- **Edit Modal** — Edit extraction or action plan value
- **Confirmation Modal** — Confirm finalize action
- **Error Modal** — Show error messages
- **Success Toast** — Brief notification of successful action

#### **Loading States**
- **Spinner** — Animated circle during processing
- **Progress Bar** — Shows upload/processing progress
- **Skeleton Loading** — Placeholder while data loads

---

## 🔧 Backend Architecture

### **Core Modules**

#### **1. `app.py` — Flask Application (Main Server)**
**Purpose:** HTTP server, API endpoints, request routing

**Key Routes:**
- `GET /` — Renders main UI
- `POST /api/upload` — File upload endpoint
- `GET /api/cases` — List all cases
- `GET /api/case/<id>` — Get case details
- `POST /api/extraction/<id>/review` — Approve/Reject extraction
- `POST /api/finalize` — Finalize case
- `GET /api/dashboard` — Dashboard statistics
- `GET /api/audit-log` — Audit trail

---

#### **2. `database.py` — SQLite Database Handler**
**Purpose:** All database CRUD operations

**Key Functions:**
```python
# Cases
create_case(case_number, case_title, court_name, pdf_path)
get_case(case_id)
get_all_cases()
update_case(case_id, status, raw_text, page_count)

# Extractions
create_extraction(case_id, field_name, field_value, confidence)
get_extractions(case_id)
update_extraction(extraction_id, status)

# Action Plans
create_action_plan(case_id, action_type, description, deadline)
get_action_plans(case_id)
update_action_plan(plan_id, status)

# Audit
create_audit_entry(case_id, entity_type, action, reviewer, old_value, new_value)
get_audit_log(case_id)

# Dashboard
get_dashboard_stats()
get_approved_action_plans()
```

---

#### **3. `pdf_processor.py` — PDF Text Extraction**
**Purpose:** Extract text and bounding boxes from PDFs

**Key Functions:**
```python
extract_text_from_pdf(pdf_path)
  → Returns: {full_text, page_text[], page_count}

search_text_in_pdf(pdf_path, query)
  → Returns: Bounding boxes of matching text

get_pdf_page_as_image(pdf_path, page_number)
  → Returns: PNG image of specific page for UI display
```

**Library:** PyMuPDF (fitz)
**Output:** Full text, page-by-page text, bounding boxes for UI highlighting

---

#### **4. `pdf_preprocessor.py` — "Dirty PDF" Cleaning**
**Purpose:** Handle scanned/damaged PDFs

**Preprocessing Steps:**
1. **Deskewing** — Rotate skewed pages straight
2. **Contrast Enhancement** — Make faint text readable
3. **Stamp Mitigation** — Remove colored stamps/watermarks
4. **Noise Reduction** — Clean up scanning artifacts

**Key Function:**
```python
preprocessor = PDFPreprocessor()
cleaned_path, quality_report = preprocessor.preprocess(input_pdf)
  → Returns: Cleaned PDF path + quality metrics
```

---

#### **5. `ai_engine.py` — AI Extraction & Planning**
**Purpose:** AI-powered judgment analysis

**Key Functions:**
```python
# Extraction
ai_engine.extract_from_judgment(full_text, page_count, pdf_path)
  → Extracts: Case details, parties, orders, deadlines, etc.
  → Returns: List of extractions with confidence scores

# Action Planning
ai_engine.generate_action_plan(extractions)
  → Analyzes extractions for compliance
  → Returns: List of action plan items with deadlines

# Form-D Generation
ai_engine.generate_form_d_atr(case_data, extractions)
  → Creates structured government response document
  → Returns: JSON-formatted Form-D response
```

**AI Models Used:**
- **Gemini 1.5 Flash** — Fast, routine extractions
- **Gemini 1.5 Pro** — Complex reasoning for action planning
- **Local Inference** — Optional on-premise alternative

---

#### **6. `security.py` — Encryption & Compliance**
**Purpose:** DPDP Act compliance and PII protection

**Key Classes:**

```python
class PIIEncryptor:
  # Identifies PII fields:
  # - Petitioner, Respondent, Parties
  # - Judge, Counsel, Witness
  # - Appellant, Defendant, Complainant
  
  PIIEncryptor.encrypt(value)  # → Encrypted ciphertext
  PIIEncryptor.decrypt(ciphertext)  # → Original value
  PIIEncryptor.is_pii_field(field_name)  # → Boolean
```

**Encryption:**
- **Algorithm:** Fernet (AES-128)
- **Key Management:** `.encryption_key` file (production: use KMS)
- **When Encrypted:** On database insert for identified PII fields
- **When Decrypted:** On retrieval, with access logging

---

#### **7. `requirements.txt` — Dependencies**
```
flask==3.1.1          # Web framework
pymupdf==1.25.5       # PDF text extraction
google-generativeai   # Gemini API
cryptography==44.0.2  # Fernet encryption
python-dotenv         # Environment variables
Pillow==11.2.1        # Image processing
requests==2.32.3      # HTTP requests
```

---

## 💾 Database Schema

### **Table 1: `cases`**
Stores uploaded court judgments

```sql
CREATE TABLE cases (
    id INTEGER PRIMARY KEY,
    case_number TEXT,           -- "2023/DHC/12345"
    case_title TEXT,            -- "John Doe v. State of X"
    court_name TEXT,            -- "Delhi High Court"
    date_of_order TEXT,         -- "2023-12-15"
    pdf_filename TEXT,          -- Original filename
    pdf_path TEXT,              -- Path to cleaned PDF
    raw_text TEXT,              -- Full extracted text
    page_count INTEGER,         -- Number of pages
    status TEXT,                -- processing|extracted|pending_review|approved|rejected|failed
    created_at TIMESTAMP,       -- When uploaded
    updated_at TIMESTAMP        -- Last modified
);
```

---

### **Table 2: `extractions`**
Extracted data points from judgments

```sql
CREATE TABLE extractions (
    id INTEGER PRIMARY KEY,
    case_id INTEGER,            -- Foreign key → cases
    field_name TEXT,            -- "Petitioner", "Respondent", etc.
    field_value TEXT,           -- Extracted value (may be encrypted)
    confidence REAL,            -- 0.0 to 1.0 confidence score
    source_text TEXT,           -- Original text from PDF
    page_number INTEGER,        -- Which page found
    bbox TEXT,                  -- Bounding box: "x,y,width,height"
    category TEXT,              -- case_details|parties|orders|timelines|legal_references|summary
    status TEXT,                -- pending|approved|edited|rejected
    created_at TIMESTAMP
);
```

---

### **Table 3: `action_plans`**
Compliance actions to be taken

```sql
CREATE TABLE action_plans (
    id INTEGER PRIMARY KEY,
    case_id INTEGER,            -- Foreign key → cases
    action_type TEXT,           -- compliance|appeal|filing|review|enforcement
    description TEXT,           -- What action to take
    responsible_department TEXT,-- E.g., "Legal", "Compliance", "Appeals"
    deadline TEXT,              -- "2024-03-15"
    priority TEXT,              -- critical|high|medium|low
    nature_of_action TEXT,      -- Legal nature (compliance requirement, etc.)
    rationale TEXT,             -- Why this action is needed
    status TEXT,                -- pending|approved|edited|rejected
    created_at TIMESTAMP
);
```

---

### **Table 4: `audit_log`**
Complete audit trail of all actions

```sql
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    case_id INTEGER,            -- Which case
    entity_type TEXT,           -- extraction|action_plan|case
    entity_id INTEGER,          -- Which extraction/plan
    action TEXT,                -- approve|edit|reject|upload|process|extract
    field_name TEXT,            -- Which field changed
    old_value TEXT,             -- Before change
    new_value TEXT,             -- After change
    reviewer TEXT,              -- Who performed action
    timestamp TIMESTAMP         -- When it happened
);
```

---

### **Table 5: `api_usage`**
Tracks Gemini API call costs

```sql
CREATE TABLE api_usage (
    date TEXT PRIMARY KEY,      -- "2024-03-15"
    flash_calls INTEGER,        -- Count of Flash model calls
    pro_calls INTEGER           -- Count of Pro model calls
);
```

---

## 🔒 Security & Compliance

### **DPDP Act Compliance** (Data Protection)

✅ **PII Encryption at Rest**
- All identified PII fields encrypted using Fernet (AES-128)
- Transparent encryption/decryption layer in database module

✅ **Encryption Key Management**
- Key stored in `.encryption_key` file (versioned in .gitignore)
- Production: Use AWS KMS or Azure Key Vault

✅ **PII Access Logging**
- Every decrypt operation logged with user/timestamp
- Immutable audit trail
- Cannot delete PII access logs

✅ **Data Residency Options**
- **Cloud** — Gemini API calls to Google servers
- **Hybrid** — Local processing + API calls
- **On-Premise** — Local PDF processing + local inference model

---

### **Authentication & Authorization**

- **Reviewer Token** (Optional) — `X-Reviewer-Token` header
- Production mode requires valid token for protected endpoints
- Demo mode allows all access

---

### **Secure Database Features**

- **WAL Mode** — Write-Ahead Logging for concurrent access
- **Foreign Keys** — Referential integrity enforced
- **Indexes** — Performance optimized queries
- **Constraints** — Data validation at database level

---

## 📡 API Reference

### **Upload & Processing**

#### `POST /api/upload`
Upload a court judgment PDF for processing

**Request:**
```
Content-Type: multipart/form-data

pdf: <binary file>
```

**Response:**
```json
{
  "case_id": 42,
  "status": "processing",
  "message": "PDF queued for processing",
  "case_number": "2023/DHC/12345"
}
```

---

#### `GET /api/cases`
Get list of all cases

**Response:**
```json
[
  {
    "id": 42,
    "case_number": "2023/DHC/12345",
    "case_title": "John Doe v. State",
    "status": "pending_review",
    "page_count": 15,
    "created_at": "2024-03-15T10:30:00"
  }
]
```

---

#### `GET /api/case/<case_id>`
Get detailed case information

**Response:**
```json
{
  "case": {
    "id": 42,
    "case_number": "2023/DHC/12345",
    "case_title": "John Doe v. State",
    "court_name": "Delhi High Court",
    "date_of_order": "2023-12-15",
    "page_count": 15,
    "status": "pending_review"
  },
  "extractions": [
    {
      "id": 101,
      "field_name": "Petitioner",
      "field_value": "[ENCRYPTED]",
      "confidence": 0.95,
      "status": "pending"
    }
  ],
  "action_plans": [
    {
      "id": 201,
      "action_type": "compliance",
      "description": "File DPDP compliance response",
      "deadline": "2024-04-15",
      "priority": "critical"
    }
  ]
}
```

---

#### `POST /api/extraction/<extraction_id>/review`
Approve/Reject/Edit an extraction

**Request:**
```json
{
  "action": "approve",  // or "reject" or "edit"
  "new_value": "Updated petitioner name",  // Only for "edit"
  "reviewer": "John Smith"
}
```

**Response:**
```json
{
  "success": true,
  "extraction_id": 101,
  "action": "approve",
  "audit_logged": true
}
```

---

#### `POST /api/action-plan/<plan_id>/review`
Approve/Reject/Edit an action plan

**Request:**
```json
{
  "action": "approve",
  "new_deadline": "2024-04-20",  // Optional update
  "reviewer": "Jane Doe"
}
```

---

#### `POST /api/finalize`
Lock case and add to approved list

**Request:**
```json
{
  "case_id": 42,
  "reviewer": "John Smith"
}
```

**Response:**
```json
{
  "success": true,
  "case_id": 42,
  "status": "approved",
  "form_d_generated": true
}
```

---

#### `GET /api/dashboard`
Get compliance dashboard statistics

**Response:**
```json
{
  "stats": {
    "total_cases": 150,
    "pending_review": 12,
    "approved_plans": 138,
    "critical_actions": 5
  },
  "by_department": {
    "Legal": 45,
    "Compliance": 38,
    "Appeals": 42,
    "Admin": 13
  },
  "action_plans": [
    {
      "id": 201,
      "case_number": "2023/DHC/12345",
      "action_type": "compliance",
      "department": "Legal",
      "deadline": "2024-04-15",
      "priority": "critical",
      "reviewer": "John Smith"
    }
  ]
}
```

---

#### `GET /api/audit-log?case_id=<id>`
Get audit trail for a case

**Response:**
```json
[
  {
    "id": 1001,
    "timestamp": "2024-03-15T14:30:00",
    "action": "approve",
    "field_name": "Petitioner",
    "old_value": "N/A",
    "new_value": "[APPROVED]",
    "reviewer": "John Smith"
  }
]
```

---

#### `GET /api/pdf/<case_id>/page/<page_num>`
Get PDF page as image for UI display

**Response:** PNG image (binary)

---

## ⚙️ Configuration

### **Environment Variables** (`.env`)

```env
# ─── AI Configuration ───────────────────────────────────────
GOOGLE_API_KEY=sk-...                    # Gemini API key

# ─── Security ────────────────────────────────────────────────
REVIEWER_TOKEN=alco_secret_2026          # Optional auth token
ENCRYPTION_KEY_FILE=database/.encryption_key

# ─── Data Residency ──────────────────────────────────────────
DATA_RESIDENCY_MODE=hybrid               # cloud|hybrid|on_premise

# ─── Flask ──────────────────────────────────────────────────
FLASK_ENV=development                    # development|production
FLASK_DEBUG=True
SECRET_KEY=your_secret_key

# ─── Database ────────────────────────────────────────────────
DATABASE_PATH=database/alco.db
```

### **Flask Configuration** (`app.py`)

```python
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB max upload
UPLOAD_FOLDER = "static/uploads"                     # PDF storage
```

---

## 🚨 Troubleshooting

### **1. "ModuleNotFoundError: No module named 'google'"**

**Solution:**
```bash
pip install google-generativeai
```

---

### **2. "GOOGLE_API_KEY not found"**

**Symptoms:** Extractions fail silently

**Solution:**
1. Get API key from https://makersuite.google.com/app/apikey
2. Add to `.env`:
   ```
   GOOGLE_API_KEY=your_key_here
   ```
3. Restart Flask app

---

### **3. PDF Upload Fails / Processing Hangs**

**Common Causes:**
- **PDF too large** — Max 50MB
- **Corrupted PDF** — Try another file
- **Background job crashed** — Check console logs

**Solution:**
```bash
# Check logs
cat alco_system.log

# Restart with clean database
rm -rf database/alco.db
python3 app.py
```

---

### **4. "PII Decryption Failed"**

**Cause:** Encryption key changed or corrupted

**Solution:**
```bash
# Backup database
cp database/alco.db database/alco.db.backup

# Reset encryption (WARNING: Old encrypted data will be inaccessible)
rm database/.encryption_key
python3 app.py
```

---

### **5. "Port 5001 Already in Use"**

**Solution:**
```bash
# Find process using port
lsof -i :5001

# Kill it
kill -9 <PID>

# Or use different port
FLASK_RUN_PORT=5002 python3 app.py
```

---

### **6. Dashboard Shows No Statistics**

**Cause:** No approved cases yet

**Solution:**
1. Upload a PDF
2. Review and approve extractions
3. Click "Finalize"
4. Refresh dashboard

---

### **7. "Audit Log Shows Encrypted Values"**

**Normal Behavior:**
- PII fields stored encrypted in database
- UI decrypts for display
- Audit log shows `[ENCRYPTED]` for security

**To Decrypt for Review:**
- User must be reviewer with proper permissions
- Decryption logged in PII Access Log

---

## 📚 Additional Resources

### **Project Files**
- `app.py` — Main Flask application
- `database.py` — Database operations
- `pdf_processor.py` — PDF text extraction
- `pdf_preprocessor.py` — PDF cleaning
- `ai_engine.py` — AI extraction & planning
- `security.py` — Encryption & compliance
- `templates/index.html` — UI markup
- `static/css/styles.css` — Styling (Light Theme)
- `static/js/app.js` — Frontend logic

### **Database**
- `database/alco.db` — SQLite database (auto-created)
- `database/.encryption_key` — Fernet key (gitignored)
- `database/cache/` — Temporary processing files

### **Uploads**
- `static/uploads/` — Processed PDFs stored here

---

## 📄 License & Attribution

This project uses:
- **Google Gemini API** for AI extraction
- **PyMuPDF** for PDF processing
- **Flask** for web framework
- **Fernet** from cryptography library

---

## 🤝 Support & Feedback

For issues or feature requests:
1. Check the Troubleshooting section above
2. Review logs in `alco_system.log`
3. Test with sample PDFs first
4. Ensure API key is valid

---

**Last Updated:** May 7, 2026  
**Version:** 1.0.4 (Light Theme)  
**DPDP Status:** ✅ Compliant
