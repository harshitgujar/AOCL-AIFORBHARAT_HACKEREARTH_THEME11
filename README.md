# ⚖️ ALCO — Agentic Legal Compliance Orchestrator

**ALCO** is a sophisticated, AI-driven legal tech platform designed to automate the lifecycle of court judgment processing for government and enterprise compliance. It transforms raw, often degraded PDF documents into structured, actionable data with human-in-the-loop verification.

## 🚀 Key Features

### 🧠 **6-Stage Agentic Pipeline**
1. **Ingestion**: Secure document upload with background processing.
2. **Preprocessing**: Advanced "Dirty PDF" cleaning (Deskewing, Denoising, Stamp Removal) using OpenCV and NumPy.
3. **Extraction**: Multimodal AI extraction (Gemini Flash primary, Ollama local fallback) for case details, orders, and parties.
4. **Compliance**: **Limitation Logic Engine (LLE)** calculates statutory appeal deadlines (e.g., Limitation Act 1963).
5. **Review**: High-fidelity dashboard for Human-in-the-Loop (HITL) approval with visual grounding (PDF highlights).
6. **Security**: **DPDP Act 2023** compliant with AES-256 PII encryption and immutable audit trails.

### 🛠️ **Technical Highlights**
- **Hybrid AI Strategy**: Seamlessly switches between Cloud (Gemini) and Local (Ollama/llama3) inference to ensure data residency and cost-efficiency.
- **Visual Grounding**: Click any extracted data point to instantly jump to the exact page and bounding box in the source PDF.
- **Form-D Generation**: Automated generation of "Action Taken Reports" (ATR) based on Karnataka Conduct of Government Litigation Rules, 2025.
- **Immutable Audit Log**: Every action (AI or Human) is recorded in a tamper-proof verification log.

## 💻 Tech Stack
- **Backend**: Python, Flask, PyMuPDF (fitz)
- **AI Models**: Google Gemini (Flash/Pro), Ollama (Llama 3)
- **Database**: SQLite3 with WAL Mode for high concurrency
- **Security**: AES-256-CBC Encryption (Fernet), PII Access Logging
- **Frontend**: Vanilla JS (SPA), CSS3 Glassmorphism UI

## 📂 Project Structure
- `app.py`: Main REST API and background orchestrator.
- `ai_engine.py`: Prompt engineering and AI pipeline management.
- `pdf_preprocessor.py`: Image-based PDF cleaning for scanned documents.
- `security.py`: DPDP compliance and encryption layer.
- `database.py`: Optimized SQLite storage and analytics.

## 🚀 Deployment

### Vercel (Recommended)
This project is pre-configured for Vercel deployment using the included `vercel.json`.
1. Push your code to GitHub.
2. Link your repository to Vercel.
3. Ensure you set the following Environment Variables in Vercel:
   - `GEMINI_API_KEY`: Your Google AI Studio API key.
   - `REVIEWER_TOKEN`: A secure token for administrative access.
   - `ALCO_DEPLOY_MODE`: `cloud`
   
> [!NOTE]
> Since Vercel uses ephemeral storage, the SQLite database (`/tmp/alco.db`) will reset on every cold start. This is suitable for demonstrations, but for production persistence, consider connecting to an external database (e.g., Neon Postgres or Supabase).

---
*Created for Judicial Demonstration and Production-Grade Legal Compliance.*
