"""
ALCO - Agentic Legal Compliance Orchestrator
Main Flask Application
"""

import os
import json
import traceback
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_file, send_from_directory, abort
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import threading
import logging

load_dotenv()

from database import (
    init_db, create_case, update_case, get_case, get_all_cases,
    create_extraction, get_extractions, update_extraction,
    create_action_plan, get_action_plans, update_action_plan,
    create_audit_entry, get_audit_log,
    get_dashboard_stats, get_approved_action_plans, get_departments
)
from pdf_processor import extract_text_from_pdf, search_text_in_pdf, get_pdf_page_as_image
from pdf_preprocessor import PDFPreprocessor
from security import PIIEncryptor, log_pii_access, get_pii_access_log, DataResidencyConfig
from ai_engine import AIEngine

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB max

_BASE_DIR = os.path.dirname(__file__)
UPLOAD_FOLDER = os.environ.get("ALCO_UPLOAD_FOLDER")

# Vercel Support: Use /tmp for uploads and logs
if os.environ.get("VERCEL"):
    UPLOAD_FOLDER = "/tmp/uploads"
    LOG_FILE = "/tmp/alco_system.log"
    print(f"Vercel detected. Using upload folder: {UPLOAD_FOLDER}")
else:
    LOG_FILE = os.path.join(os.path.dirname(__file__), "alco_system.log")

if not UPLOAD_FOLDER:
    UPLOAD_FOLDER = os.path.join(_BASE_DIR, "static", "uploads")
elif not os.path.isabs(UPLOAD_FOLDER) and not os.environ.get("VERCEL"):
    UPLOAD_FOLDER = os.path.join(_BASE_DIR, UPLOAD_FOLDER)

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("ALCO")

ai_engine = AIEngine()
init_db()

# ─── Auth Layer ─────────────────────────────────────────────────────────────

def require_auth(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        # In demo mode, if REVIEWER_TOKEN is not set, allow all. 
        # In production, this would be mandatory.
        token = os.environ.get("REVIEWER_TOKEN")
        if token and request.headers.get("X-Reviewer-Token") != token:
            return jsonify({"error": "Unauthorized. Invalid or missing X-Reviewer-Token."}), 401
        return f(*args, **kwargs)
    return decorated


@app.route("/")
def index():
    return render_template(
        "index.html", 
        ai_enabled=ai_engine.ai_enabled,
        reviewer_token=os.environ.get("REVIEWER_TOKEN", "")
    )


# ─── PDF Upload & Processing ────────────────────────────────────────────────

# ─── PDF Upload & Processing ────────────────────────────────────────────────

def background_process_pdf(case_id, filepath):
    """Long-running PDF processing in a background thread."""
    with app.app_context():
        try:
            # Step 0: Preprocess PDF (Handle "Dirty PDF" Reality)
            logger.info(f"Step 0: Preprocessing {filepath}...")
            preprocessor = PDFPreprocessor()
            cleaned_path, q_report = preprocessor.preprocess(filepath)
            
            # Log preprocessing success
            create_audit_entry(case_id, "case", case_id, "process", 
                              field_name="preprocessing", 
                              new_value=json.dumps(q_report), 
                              reviewer="PDF Cleaner")

            # Step 1: Extract text from PDF
            # CRITICAL: Extract text from the ORIGINAL PDF, not the cleaned one.
            # The preprocessor converts pages to images (destroying the text layer),
            # so the cleaned PDF is image-only and yields no text.
            logger.info("Step 1: Extracting text from ORIGINAL PDF...")
            pdf_data = extract_text_from_pdf(filepath)
            
            # Fallback: If original PDF is also image-only (scanned), try the cleaned version with OCR
            if len(pdf_data["full_text"].strip()) < 100:
                logger.warning("Original PDF has minimal text. Attempting OCR on cleaned PDF...")
                try:
                    import fitz
                    ocr_doc = fitz.open(cleaned_path)
                    ocr_texts = []
                    for pg_idx in range(len(ocr_doc)):
                        page = ocr_doc[pg_idx]
                        # Try structured text extraction from the image-PDF
                        tp = page.get_textpage_ocr(dpi=300, full=True)
                        ocr_text = page.get_text("text", textpage=tp)
                        ocr_texts.append(f"\n[PAGE_START {pg_idx+1}]\n{ocr_text}\n[PAGE_END {pg_idx+1}]\n")
                    ocr_doc.close()
                    ocr_full = "".join(ocr_texts)
                    if len(ocr_full.strip()) > len(pdf_data["full_text"].strip()):
                        logger.info(f"OCR yielded {len(ocr_full)} chars vs original {len(pdf_data['full_text'])} chars. Using OCR text.")
                        pdf_data["full_text"] = ocr_full
                        pdf_data["total_chars"] = len(ocr_full)
                except Exception as ocr_err:
                    logger.warning(f"OCR fallback failed (tesseract may not be installed): {ocr_err}")
            
            update_case(case_id, raw_text=pdf_data["full_text"], page_count=pdf_data["page_count"], status="extracted")

            # Step 2: AI extraction
            # Use original text for extraction, but pass CLEANED PDF path for multimodal image analysis
            logger.info("Step 2: AI Extraction...")
            extractions = ai_engine.extract_from_judgment(pdf_data["full_text"], pdf_data["page_count"], pdf_path=cleaned_path)
            
            case_number, case_title, court_name, date_of_order = "", "", "", ""
            import fitz
            doc = fitz.open(cleaned_path)

            for ext in extractions:
                bbox_str = ""
                source_text = ext.get("source_text", "")
                page_num = ext.get("page_number", 1)
                
                # Visual Grounding: Smart Page Locator Fallback
                try:
                    page_num = int(page_num)
                except (ValueError, TypeError):
                    page_num = 1

                if source_text and len(doc) > 0:
                    try:
                        search_str = source_text[:60] if len(source_text) > 60 else source_text
                        rects = []
                        # 1. Try Suggested Page
                        if 1 <= page_num <= len(doc):
                            rects = doc[page_num - 1].search_for(search_str)
                        # 2. Global Fallback
                        if not rects:
                            for p_idx in range(len(doc)):
                                if p_idx + 1 == page_num: continue
                                found_rects = doc[p_idx].search_for(search_str)
                                if found_rects:
                                    rects = found_rects
                                    page_num = p_idx + 1
                                    break
                        if rects:
                            r = rects[0]
                            bbox_str = f"[{r.x0:.1f}, {r.y0:.1f}, {r.x1:.1f}, {r.y1:.1f}]"
                    except Exception as e:
                        logger.warning(f"Visual grounding failed for ext: {e}")

                if ext.get("field_name") and ext.get("field_value"):
                    create_extraction(
                        case_id, ext["field_name"], ext["field_value"],
                        ext.get("confidence", 0.0), ext.get("source_text", ""),
                        page_num, ext.get("category", "general"), bbox=bbox_str
                    )
                fn = ext.get("field_name", "").lower()
                if "case number" in fn: case_number = ext.get("field_value", "")
                elif "case title" in fn: case_title = ext.get("field_value", "")
                elif "court" in fn: court_name = ext.get("field_value", "")
                elif "date" in fn and "order" in fn: date_of_order = ext.get("field_value", "")

            update_case(case_id, case_number=case_number, case_title=case_title,
                        court_name=court_name, date_of_order=date_of_order)

            # Step 3: Generate action plan
            logger.info("Step 3: Generating action plan...")
            action_plans = ai_engine.generate_action_plan(extractions, pdf_data["full_text"])
            
            for ap in action_plans:
                create_action_plan(
                    case_id, ap.get("action_type", "review"), ap.get("description", ""),
                    ap.get("responsible_department", ""), ap.get("deadline", ""),
                    ap.get("priority", "medium"), ap.get("nature_of_action", ""),
                    ap.get("rationale", "")
                )

            update_case(case_id, status="pending_review")
            create_audit_entry(case_id, "case", case_id, "process", reviewer="AI Engine")
            create_audit_entry(case_id, "case", case_id, "extract", reviewer="AI Engine")
            logger.info(f"Background processing complete for Case {case_id}")

        except Exception as e:
            tb = traceback.format_exc()
            logger.error(f"CRITICAL ERROR in background_process_pdf: {e}\n{tb}")
            update_case(case_id, status="failed")


@app.route("/api/upload", methods=["POST"])
@require_auth
def upload_pdf():
    if "pdf" not in request.files:
        return jsonify({"error": "No PDF file provided"}), 400

    file = request.files["pdf"]
    if file.filename == "" or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Invalid file. Please upload a PDF."}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(UPLOAD_FOLDER, filename)

    # Handle duplicate filenames
    base, ext = os.path.splitext(filename)
    counter = 1
    while os.path.exists(filepath):
        filename = f"{base}_{counter}{ext}"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        counter += 1

    file.save(filepath)
    case_id = create_case(filename, filepath)

    # Launch background thread for heavy lifting
    thread = threading.Thread(target=background_process_pdf, args=(case_id, filepath))
    thread.daemon = True
    thread.start()

    return jsonify({
        "success": True,
        "case_id": case_id,
        "status": "processing",
        "message": "PDF uploaded and processing started in background."
    })


# ─── Cases ───────────────────────────────────────────────────────────────────

@app.route("/api/cases")
def list_cases():
    status = request.args.get("status")
    cases = get_all_cases(status)
    return jsonify(cases)


@app.route("/api/cases/<int:case_id>")
def get_case_detail(case_id):
    case = get_case(case_id)
    if not case:
        return jsonify({"error": "Case not found"}), 404
    case["extractions"] = get_extractions(case_id)
    case["action_plans"] = get_action_plans(case_id)
    return jsonify(case)


@app.route("/api/cases/<int:case_id>/form-d")
def get_form_d(case_id):
    """Phase 4: Automated Drafting of ATR (Form-D) and Parawise Remarks."""
    case = get_case(case_id)
    if not case:
        return jsonify({"error": "Case not found"}), 404
        
    extractions = get_extractions(case_id)
    action_plans = get_action_plans(case_id)
    
    # Construct the formal Form-D ATR document
    form_d_text = f"FORM-D: FINAL ORDER/JUDGMENT REPORT\n"
    form_d_text += f"Karnataka Conduct of Government Litigation Rules, 2025\n"
    form_d_text += "=" * 60 + "\n\n"
    form_d_text += f"1. Case Title: {case.get('case_title', 'N/A')}\n"
    form_d_text += f"2. Case Number: {case.get('case_number', 'N/A')}\n"
    form_d_text += f"3. Court: {case.get('court_name', 'N/A')}\n"
    form_d_text += f"4. Date of Order: {case.get('date_of_order', 'N/A')}\n\n"
    
    form_d_text += "5. EXTRACTIONS SUMMARY:\n"
    for ext in extractions:
        form_d_text += f"   - {ext['field_name']}: {ext['field_value']}\n"
        
    form_d_text += "\n6. PARAWISE REMARKS / ACTION PLAN:\n"
    for idx, ap in enumerate(action_plans, 1):
        form_d_text += f"   [{idx}] Action: {ap['action_type'].upper()} ({ap['priority'].upper()} Priority)\n"
        form_d_text += f"       Description: {ap['description']}\n"
        form_d_text += f"       Department: {ap['responsible_department']}\n"
        form_d_text += f"       Deadline: {ap['deadline']}\n"
        
    return jsonify({
        "case_id": case_id,
        "form_d_content": form_d_text
    })


# ─── Extractions ─────────────────────────────────────────────────────────────

@app.route("/api/cases/<int:case_id>/extractions")
def list_extractions(case_id):
    exts = get_extractions(case_id)
    # Log PII access for DPDP compliance
    for e in exts:
        if PIIEncryptor.is_pii_field(e["field_name"]):
            log_pii_access(case_id, e["field_name"], "view", ip_address=request.remote_addr)
    return jsonify(exts)


@app.route("/api/extractions/<int:ext_id>/verify", methods=["POST"])
@require_auth
def verify_extraction(ext_id):
    data = request.json
    action = data.get("action")  # approve, edit, reject
    if action not in ("approve", "edit", "reject"):
        return jsonify({"error": "Invalid action"}), 400

    from database import get_db
    conn = get_db()
    ext = conn.execute("SELECT * FROM extractions WHERE id = ?", (ext_id,)).fetchone()
    conn.close()
    if not ext:
        return jsonify({"error": "Extraction not found"}), 404

    old_value = ext["field_value"]
    new_value = data.get("new_value", old_value)

    if action == "approve":
        update_extraction(ext_id, status="approved")
    elif action == "edit":
        update_extraction(ext_id, field_value=new_value, status="edited", confidence=1.0)
        # Phase 5: Feedback Loop for Local Model Retraining
        try:
            import json
            train_path = os.environ.get("ALCO_TRAINING_DATA_PATH", "training_data/ollama_finetune.jsonl")
            if not os.path.isabs(train_path):
                train_path = os.path.join(_BASE_DIR, train_path)
            
            os.makedirs(os.path.dirname(train_path), exist_ok=True)
            with open(train_path, "a") as f:
                training_record = {
                    "prompt": f"Extract {ext['field_name']} from the following text:\n{ext.get('source_text', '')}",
                    "completion": new_value,
                    "rejected_completion": old_value,
                    "case_id": ext["case_id"],
                    "timestamp": datetime.now().isoformat()
                }
                f.write(json.dumps(training_record) + "\n")
            logger.info(f"Feedback Loop: Recorded correction for {ext['field_name']} to retraining dataset.")
        except Exception as e:
            logger.error(f"Failed to record training feedback: {e}")
            
    elif action == "reject":
        update_extraction(ext_id, status="rejected")

    create_audit_entry(ext["case_id"], "extraction", ext_id, action,
                       ext["field_name"], old_value, new_value, data.get("reviewer", "Reviewer"))

    return jsonify({"success": True, "message": f"Extraction {action}d successfully"})


# ─── Action Plans ────────────────────────────────────────────────────────────

@app.route("/api/cases/<int:case_id>/action-plans")
def list_action_plans(case_id):
    return jsonify(get_action_plans(case_id))


@app.route("/api/action-plans/<int:ap_id>/verify", methods=["POST"])
@require_auth
def verify_action_plan(ap_id):
    data = request.json
    action = data.get("action")
    if action not in ("approve", "edit", "reject"):
        return jsonify({"error": "Invalid action"}), 400

    from database import get_db
    conn = get_db()
    ap = conn.execute("SELECT * FROM action_plans WHERE id = ?", (ap_id,)).fetchone()
    conn.close()
    if not ap:
        return jsonify({"error": "Action plan not found"}), 404

    if action == "approve":
        update_action_plan(ap_id, status="approved")
    elif action == "edit":
        updates = {}
        for field in ["description", "responsible_department", "deadline", "priority", "nature_of_action"]:
            if field in data:
                updates[field] = data[field]
        updates["status"] = "edited"
        update_action_plan(ap_id, **updates)
    elif action == "reject":
        update_action_plan(ap_id, status="rejected")

    create_audit_entry(ap["case_id"], "action_plan", ap_id, action,
                       "action_plan", ap["description"][:100], data.get("description", ap["description"])[:100],
                       data.get("reviewer", "Reviewer"))

    return jsonify({"success": True, "message": f"Action plan {action}d successfully"})


# ─── Bulk Verify ─────────────────────────────────────────────────────────────

@app.route("/api/cases/<int:case_id>/approve-all", methods=["POST"])
@require_auth
def approve_all(case_id):
    from database import get_db
    conn = get_db()
    conn.execute("UPDATE extractions SET status = 'approved' WHERE case_id = ? AND status = 'pending'", (case_id,))
    conn.execute("UPDATE action_plans SET status = 'approved' WHERE case_id = ? AND status = 'pending'", (case_id,))
    conn.commit()
    conn.close()
    update_case(case_id, status="approved")
    create_audit_entry(case_id, "case", case_id, "approve", reviewer=request.json.get("reviewer", "Reviewer"))
    return jsonify({"success": True, "message": "All items approved"})


@app.route("/api/cases/<int:case_id>/finalize", methods=["POST"])
@require_auth
def finalize_case(case_id):
    """Finalize a case after individual reviews - check if enough items are approved."""
    exts = get_extractions(case_id)
    aps = get_action_plans(case_id)
    approved_ext = sum(1 for e in exts if e["status"] in ("approved", "edited"))
    approved_ap = sum(1 for a in aps if a["status"] in ("approved", "edited"))

    if approved_ext == 0 and approved_ap == 0:
        return jsonify({"error": "No items have been approved yet"}), 400

    update_case(case_id, status="approved")
    create_audit_entry(case_id, "case", case_id, "approve", reviewer=request.json.get("reviewer", "Reviewer"))
    return jsonify({"success": True, "approved_extractions": approved_ext, "approved_action_plans": approved_ap})


# ─── PDF Serving ─────────────────────────────────────────────────────────────

@app.route("/api/pdf/<int:case_id>")
def serve_pdf(case_id):
    case = get_case(case_id)
    if not case:
        return jsonify({"error": "Case not found"}), 404
    return send_file(case["pdf_path"], mimetype="application/pdf")


@app.route("/api/pdf/<int:case_id>/page/<int:page_num>")
def serve_pdf_page(case_id, page_num):
    case = get_case(case_id)
    if not case:
        return jsonify({"error": "Case not found"}), 404
    try:
        img = get_pdf_page_as_image(case["pdf_path"], page_num)
        from io import BytesIO
        return send_file(BytesIO(img), mimetype="image/png")
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/pdf/<int:case_id>/search")
def search_pdf(case_id):
    case = get_case(case_id)
    if not case:
        return jsonify({"error": "Case not found"}), 404
    term = request.args.get("q", "")
    if not term:
        return jsonify([])
    results = search_text_in_pdf(case["pdf_path"], term)
    return jsonify(results)


# ─── Inference Mode Toggle ───────────────────────────────────────────────────

@app.route("/api/settings/inference-mode", methods=["GET"])
def get_inference_mode():
    """Get current inference mode."""
    config = DataResidencyConfig()
    return jsonify({
        "mode": config.get_inference_mode(),
        "ai_enabled": ai_engine.ai_enabled,
        "forced_mode": getattr(ai_engine, '_forced_mode', None),
        "gemini_available": ai_engine.ai_enabled,
        "ollama_url": ai_engine.ollama_url,
    })


@app.route("/api/settings/inference-mode", methods=["POST"])
@require_auth
def set_inference_mode():
    """Switch inference mode at runtime: cloud, local, or hybrid."""
    data = request.get_json()
    mode = data.get("mode", "").lower()
    if mode not in ("cloud", "local", "hybrid"):
        return jsonify({"error": "Invalid mode. Use: cloud, local, or hybrid"}), 400
    
    # Update environment variables (runtime only, doesn't persist to .env)
    if mode == "local":
        os.environ["ALCO_DEPLOY_MODE"] = "local"
        os.environ["ALCO_ALLOW_CLOUD_API"] = "false"
        ai_engine._forced_mode = "local"
    elif mode == "cloud":
        os.environ["ALCO_DEPLOY_MODE"] = "cloud"
        os.environ["ALCO_ALLOW_CLOUD_API"] = "true"
        ai_engine._forced_mode = "cloud"
    else:  # hybrid
        os.environ["ALCO_DEPLOY_MODE"] = "hybrid"
        os.environ["ALCO_ALLOW_CLOUD_API"] = "true"
        ai_engine._forced_mode = None
    
    # Refresh the config in ai_engine
    ai_engine.config = DataResidencyConfig()
    
    logger.info(f"Inference mode switched to: {mode}")
    return jsonify({
        "success": True,
        "mode": mode,
        "message": f"Inference mode set to {mode.upper()}"
    })


# ─── Dashboard ───────────────────────────────────────────────────────────────

@app.route("/api/dashboard")
def dashboard_data():
    stats = get_dashboard_stats()
    department = request.args.get("department")
    action_plans = get_approved_action_plans(department)
    departments = get_departments()
    
    # Add security status
    config = DataResidencyConfig()
    return jsonify({
        "stats": stats, 
        "action_plans": action_plans, 
        "departments": departments,
        "security": config.to_dict()
    })


@app.route("/api/security/pii-logs")
def pii_logs():
    case_id = request.args.get("case_id", type=int)
    return jsonify(get_pii_access_log(case_id))


# ─── Audit Trail ─────────────────────────────────────────────────────────────

@app.route("/api/audit")
def audit_trail():
    case_id = request.args.get("case_id", type=int)
    return jsonify(get_audit_log(case_id))


if __name__ == "__main__":
    print("\n" + "="*60)
    print("  ALCO - Agentic Legal Compliance Orchestrator")
    print("="*60)
    print(f"  AI Mode: {'Gemini API' if ai_engine.ai_enabled else 'Rule-based'}")
    print(f"  Upload folder: {UPLOAD_FOLDER}")
    PORT = int(os.environ.get("PORT", 5000))
    print(f"  Starting server at http://localhost:{PORT}")
    print("="*60 + "\n")
    
    # Production settings
    DEBUG_MODE = os.environ.get("FLASK_DEBUG", "False").lower() == "true"
    app.run(debug=DEBUG_MODE, host="0.0.0.0", port=PORT)
