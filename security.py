"""
Security module for ALCO — DPDP Act compliance, PII encryption, and access control.
Implements encryption at rest (Fernet), PII masking, and access audit logging.
"""

import os
import re
import json
import hashlib
import sqlite3
from datetime import datetime
from cryptography.fernet import Fernet

# ─── Path Management ────────────────────────────────────────────────────────
_BASE_DIR = os.path.dirname(__file__)

KEY_FILE = os.environ.get("ALCO_ENCRYPTION_KEY_PATH")
if not KEY_FILE:
    KEY_FILE = os.path.join(_BASE_DIR, "database", ".encryption_key")
elif not os.path.isabs(KEY_FILE):
    KEY_FILE = os.path.join(_BASE_DIR, KEY_FILE)

_DB_PATH = os.environ.get("ALCO_DB_PATH")
if not _DB_PATH:
    _DB_PATH = os.path.join(_BASE_DIR, "database", "alco.db")
elif not os.path.isabs(_DB_PATH):
    _DB_PATH = os.path.join(_BASE_DIR, _DB_PATH)


def _get_or_create_key():
    """Load or generate the Fernet encryption key. In production, use a KMS."""
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE, "rb") as f:
            return f.read()
    key = Fernet.generate_key()
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    with open(KEY_FILE, "wb") as f:
        f.write(key)
    return key


_fernet = Fernet(_get_or_create_key())


# ─── PII Encryption at Rest ─────────────────────────────────────────────────

class PIIEncryptor:
    """Encrypt/decrypt PII fields for storage. DPDP Act Section 16 compliance."""

    # Fields considered PII in court judgments
    PII_FIELDS = {
        "petitioner", "respondent", "petitioner counsel", "respondent counsel",
        "judge", "parties", "witness", "complainant", "accused",
        "appellant", "defendant",
    }

    @staticmethod
    def is_pii_field(field_name):
        """Check if a field name contains PII."""
        return field_name.lower().strip() in PIIEncryptor.PII_FIELDS or \
               any(kw in field_name.lower() for kw in ["name", "counsel", "party", "judge", "witness"])

    @staticmethod
    def encrypt(plaintext):
        """Encrypt a string for database storage."""
        if not plaintext:
            return plaintext
        return _fernet.encrypt(plaintext.encode()).decode()

    @staticmethod
    def decrypt(ciphertext):
        """Decrypt a string from database storage."""
        if not ciphertext:
            return ciphertext
        try:
            return _fernet.decrypt(ciphertext.encode()).decode()
        except Exception:
            return ciphertext  # Return as-is if not encrypted (backward compat)

    @staticmethod
    def encrypt_if_pii(field_name, value):
        """Encrypt value only if the field is identified as PII."""
        if PIIEncryptor.is_pii_field(field_name):
            return PIIEncryptor.encrypt(value), True
        return value, False

    @staticmethod
    def decrypt_if_pii(field_name, value):
        """Decrypt value only if the field is identified as PII."""
        if PIIEncryptor.is_pii_field(field_name):
            return PIIEncryptor.decrypt(value)
        return value


# ─── PII Masking for Display ────────────────────────────────────────────────

def mask_pii(text, level="partial"):
    """
    Mask PII in text for safe display.
    Levels: 'partial' (Sh** R***sh), 'full' (********), 'none' (no masking)
    """
    if level == "none" or not text:
        return text

    if level == "full":
        return "█" * min(len(text), 20)

    # Partial masking: show first 2 and last 1 characters of each word
    words = text.split()
    masked = []
    for w in words:
        if len(w) <= 3:
            masked.append(w)
        else:
            masked.append(w[:2] + "*" * (len(w) - 3) + w[-1])
    return " ".join(masked)


def mask_aadhaar(text):
    """Mask Aadhaar numbers (XXXX XXXX 1234)."""
    return re.sub(r'\b(\d{4})\s*(\d{4})\s*(\d{4})\b', r'XXXX XXXX \3', text)


def mask_phone(text):
    """Mask phone numbers."""
    return re.sub(r'\b(\d{2})\d{6}(\d{2})\b', r'\1XXXXXX\2', text)


# ─── PII Access Logging (DPDP Section 16) ───────────────────────────────────


def init_pii_tables():
    """Create PII access log table."""
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(_DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pii_access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            access_type TEXT NOT NULL CHECK(access_type IN ('view', 'edit', 'export', 'delete')),
            accessor TEXT DEFAULT 'system',
            ip_address TEXT,
            purpose TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pii_access_case ON pii_access_log(case_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pii_access_time ON pii_access_log(timestamp)")
    conn.commit()
    conn.close()


def log_pii_access(case_id, field_name, access_type, accessor="Reviewer", ip_address="", purpose="case_review"):
    """Log every access to PII data. DPDP Act compliance."""
    conn = sqlite3.connect(_DB_PATH)
    conn.execute(
        "INSERT INTO pii_access_log (case_id, field_name, access_type, accessor, ip_address, purpose) VALUES (?, ?, ?, ?, ?, ?)",
        (case_id, field_name, access_type, accessor, ip_address, purpose)
    )
    conn.commit()
    conn.close()


def get_pii_access_log(case_id=None, limit=200):
    """Retrieve PII access log."""
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    if case_id:
        rows = conn.execute("SELECT * FROM pii_access_log WHERE case_id = ? ORDER BY timestamp DESC LIMIT ?", (case_id, limit)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM pii_access_log ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ─── Data Residency Configuration ───────────────────────────────────────────

class DataResidencyConfig:
    """
    Configuration for hybrid cloud/on-premise deployment.
    Controls where data is processed and stored.
    """

    def __init__(self):
        self.mode = os.environ.get("ALCO_DEPLOY_MODE", "local")  # local | cloud | hybrid
        self.allow_cloud_api = os.environ.get("ALCO_ALLOW_CLOUD_API", "true").lower() == "true"
        self.data_classification = os.environ.get("ALCO_DATA_CLASS", "confidential")  # public | confidential | sealed
        self.local_model_url = os.environ.get("OLLAMA_URL", "http://localhost:11434")

    def can_use_cloud_api(self):
        """Check if cloud API usage is permitted based on data classification."""
        if self.data_classification == "sealed":
            return False  # Sealed documents NEVER leave the network
        if self.mode == "local":
            return False  # Local-only mode
        return self.allow_cloud_api

    def get_inference_mode(self):
        """Return the inference mode: 'cloud', 'local', or 'hybrid'."""
        if not self.can_use_cloud_api():
            return "local"
        if self.mode == "hybrid":
            return "hybrid"
        return "cloud"

    def to_dict(self):
        return {
            "mode": self.mode,
            "allow_cloud_api": self.allow_cloud_api,
            "data_classification": self.data_classification,
            "inference_mode": self.get_inference_mode(),
            "local_model_url": self.local_model_url,
        }


# Initialize PII tables on import
init_pii_tables()
