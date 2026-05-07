"""
Database module for ALCO - Agentic Legal Compliance Orchestrator.
Handles SQLite database initialization and CRUD operations.
"""

import sqlite3
import os
import json
from datetime import datetime
from security import PIIEncryptor

# Preferred path from .env, fallback to local database directory
_BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.environ.get("ALCO_DB_PATH")

# Vercel Support: Use /tmp for SQLite since the rest of the filesystem is read-only
if os.environ.get("VERCEL"):
    DB_PATH = "/tmp/alco.db"
    print(f"Vercel detected. Using database path: {DB_PATH}")

if not DB_PATH:
    DB_PATH = os.path.join(_BASE_DIR, "database", "alco.db")
elif not os.path.isabs(DB_PATH) and not os.environ.get("VERCEL"):
    DB_PATH = os.path.join(_BASE_DIR, DB_PATH)


def get_db():
    """Get a database connection with row factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initialize the database schema."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_number TEXT,
            case_title TEXT,
            court_name TEXT,
            date_of_order TEXT,
            pdf_filename TEXT NOT NULL,
            pdf_path TEXT NOT NULL,
            raw_text TEXT,
            page_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'processing' CHECK(status IN ('processing', 'extracted', 'pending_review', 'approved', 'rejected', 'failed')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS extractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            field_value TEXT,
            confidence REAL DEFAULT 0.0,
            source_text TEXT,
            page_number INTEGER,
            bbox TEXT,
            category TEXT DEFAULT 'general',
            status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'edited', 'rejected')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS action_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            action_type TEXT NOT NULL,
            description TEXT NOT NULL,
            responsible_department TEXT,
            deadline TEXT,
            priority TEXT DEFAULT 'medium' CHECK(priority IN ('critical', 'high', 'medium', 'low')),
            nature_of_action TEXT,
            rationale TEXT,
            status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'edited', 'rejected')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL,
            action TEXT NOT NULL CHECK(action IN ('approve', 'edit', 'reject', 'upload', 'process', 'extract')),
            field_name TEXT,
            old_value TEXT,
            new_value TEXT,
            reviewer TEXT DEFAULT 'System',
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS api_usage (
            date TEXT PRIMARY KEY,
            flash_calls INTEGER DEFAULT 0,
            pro_calls INTEGER DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_extractions_case ON extractions(case_id);
        CREATE INDEX IF NOT EXISTS idx_action_plans_case ON action_plans(case_id);
        CREATE INDEX IF NOT EXISTS idx_audit_log_case ON audit_log(case_id);
        CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);
    """)

    try:
        cursor.execute("ALTER TABLE extractions ADD COLUMN bbox TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


# ─── Case CRUD ───────────────────────────────────────────────────────────────

def create_case(pdf_filename, pdf_path):
    """Create a new case record."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO cases (pdf_filename, pdf_path) VALUES (?, ?)",
        (pdf_filename, pdf_path)
    )
    case_id = cursor.lastrowid
    conn.commit()

    # Log the upload
    cursor.execute(
        "INSERT INTO audit_log (case_id, entity_type, entity_id, action, reviewer) VALUES (?, 'case', ?, 'upload', 'System')",
        (case_id, case_id)
    )
    conn.commit()
    conn.close()
    return case_id


def update_case(case_id, **kwargs):
    """Update case fields."""
    conn = get_db()
    cursor = conn.cursor()
    fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [case_id]
    cursor.execute(f"UPDATE cases SET {fields}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
    conn.commit()
    conn.close()


def get_case(case_id):
    """Get a single case by ID."""
    conn = get_db()
    row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_cases(status=None):
    """Get all cases, optionally filtered by status."""
    conn = get_db()
    if status:
        rows = conn.execute("SELECT * FROM cases WHERE status = ? ORDER BY created_at DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM cases ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ─── Extraction CRUD ────────────────────────────────────────────────────────

def create_extraction(case_id, field_name, field_value, confidence=0.0, source_text="", page_number=1, category="general", bbox=""):
    """Create an extraction record with PII encryption."""
    encrypted_value, is_pii = PIIEncryptor.encrypt_if_pii(field_name, field_value)
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO extractions (case_id, field_name, field_value, confidence, source_text, page_number, category, bbox)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (case_id, field_name, encrypted_value, confidence, source_text, page_number, category, bbox)
    )
    ext_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return ext_id


def get_extractions(case_id):
    """Get all extractions for a case, decrypting PII fields."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM extractions WHERE case_id = ? ORDER BY id", (case_id,)).fetchall()
    conn.close()
    
    results = []
    for r in rows:
        d = dict(r)
        d["field_value"] = PIIEncryptor.decrypt_if_pii(d["field_name"], d["field_value"])
        results.append(d)
    return results


def update_extraction(ext_id, **kwargs):
    """Update an extraction record, handling PII encryption if field_value is updated."""
    conn = get_db()
    cursor = conn.cursor()
    
    # Get original field name to check for PII
    row = conn.execute("SELECT field_name FROM extractions WHERE id = ?", (ext_id,)).fetchone()
    if not row:
        conn.close()
        return
    
    field_name = row["field_name"]
    
    if "field_value" in kwargs:
        kwargs["field_value"], _ = PIIEncryptor.encrypt_if_pii(field_name, kwargs["field_value"])
        
    fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [ext_id]
    cursor.execute(f"UPDATE extractions SET {fields} WHERE id = ?", values)
    conn.commit()
    conn.close()


# ─── Action Plan CRUD ───────────────────────────────────────────────────────

def create_action_plan(case_id, action_type, description, responsible_department="", deadline="", priority="medium", nature_of_action="", rationale=""):
    """Create an action plan item with optional encryption (though usually summary only)."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO action_plans (case_id, action_type, description, responsible_department, deadline, priority, nature_of_action, rationale)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (case_id, action_type, description, responsible_department, deadline, priority, nature_of_action, rationale)
    )
    ap_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return ap_id


def get_action_plans(case_id):
    """Get all action plan items for a case."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM action_plans WHERE case_id = ? ORDER BY id", (case_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_action_plan(ap_id, **kwargs):
    """Update an action plan item."""
    conn = get_db()
    fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
    values = list(kwargs.values()) + [ap_id]
    conn.execute(f"UPDATE action_plans SET {fields} WHERE id = ?", values)
    conn.commit()
    conn.close()


# ─── Audit Log ───────────────────────────────────────────────────────────────

def create_audit_entry(case_id, entity_type, entity_id, action, field_name="", old_value="", new_value="", reviewer="Reviewer"):
    """Log an audit trail entry."""
    conn = get_db()
    conn.execute(
        """INSERT INTO audit_log (case_id, entity_type, entity_id, action, field_name, old_value, new_value, reviewer)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (case_id, entity_type, entity_id, action, field_name, old_value, new_value, reviewer)
    )
    conn.commit()
    conn.close()


def get_audit_log(case_id=None):
    """Get audit log entries, optionally filtered by case."""
    conn = get_db()
    if case_id:
        rows = conn.execute("SELECT * FROM audit_log WHERE case_id = ? ORDER BY timestamp DESC", (case_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 200").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ─── Dashboard Queries ──────────────────────────────────────────────────────

def get_dashboard_stats():
    """Get aggregate statistics for the dashboard."""
    conn = get_db()
    stats = {}
    stats["total_cases"] = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    stats["pending_review"] = conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'pending_review'").fetchone()[0]
    stats["approved"] = conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'approved'").fetchone()[0]
    stats["rejected"] = conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'rejected'").fetchone()[0]
    stats["critical_actions"] = conn.execute("SELECT COUNT(*) FROM action_plans WHERE priority = 'critical' AND status = 'approved'").fetchone()[0]
    stats["total_extractions"] = conn.execute("SELECT COUNT(*) FROM extractions").fetchone()[0]
    stats["approved_extractions"] = conn.execute("SELECT COUNT(*) FROM extractions WHERE status = 'approved'").fetchone()[0]
    conn.close()
    return stats


def get_approved_action_plans(department=None):
    """Get all approved action plans with case info, optionally filtered by department."""
    conn = get_db()
    query = """
        SELECT ap.*, c.case_number, c.case_title, c.court_name, c.date_of_order
        FROM action_plans ap
        JOIN cases c ON ap.case_id = c.id
        WHERE ap.status = 'approved'
    """
    params = []
    if department:
        query += " AND ap.responsible_department = ?"
        params.append(department)
    query += " ORDER BY ap.priority DESC, ap.deadline ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_departments():
    """Get list of unique departments from action plans."""
    conn = get_db()
    rows = conn.execute(
        "SELECT DISTINCT responsible_department FROM action_plans WHERE responsible_department != '' ORDER BY responsible_department"
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def check_api_quota(model_type="flash", daily_limit=1500):
    """Atomically check and increment API quota to prevent race conditions."""
    today = datetime.now().strftime('%Y-%m-%d')
    conn = get_db()
    
    # Ensure a row exists for today
    conn.execute("INSERT OR IGNORE INTO api_usage (date) VALUES (?)", (today,))
    conn.commit()

    # Atomic update with condition
    cursor = conn.cursor()
    cursor.execute(f"""
        UPDATE api_usage 
        SET {model_type}_calls = {model_type}_calls + 1 
        WHERE date = ? AND {model_type}_calls < ?
    """, (today, daily_limit))
    
    success = cursor.rowcount > 0
    conn.commit()
    conn.close()
    
    return success

def increment_api_quota(model_type="flash"):
    """Deprecated: Quota is now atomically incremented during check_api_quota to avoid race conditions."""
    pass

