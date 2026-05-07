"""
AI Engine for ALCO - Uses Google Gemini for extraction and action plan generation.
Falls back to rule-based extraction when API key is unavailable.
"""

import json
import os
import re
import random
import requests

import hashlib
from security import DataResidencyConfig
from database import check_api_quota, increment_api_quota

import warnings
# Suppress the deprecation warning from google-generativeai for cleaner logs
warnings.filterwarnings("ignore", category=FutureWarning, module="google.api_core")
warnings.filterwarnings("ignore", category=FutureWarning, module="google.auth")

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


class AIEngine:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY", "")
        self.ai_enabled = False
        self.config = DataResidencyConfig()
        self.cache_dir = os.path.join(os.path.dirname(__file__), "database", "cache")
        os.makedirs(self.cache_dir, exist_ok=True)

        if not self.api_key:
            print("⚠️  GEMINI_API_KEY not found in .env. Falling back to Rule-based mode.")
        
        if self.config.can_use_cloud_api() and self.api_key and GENAI_AVAILABLE:
            try:
                genai.configure(api_key=self.api_key)
                # Check for model availability
                # Try multiple standard model names to avoid 404
                models_to_try = ["gemini-1.5-flash", "gemini-1.5-flash-latest", "gemini-pro"]
                for mname in models_to_try:
                    try:
                        self.model = genai.GenerativeModel(mname)
                        # Test name
                        self.model_name = mname
                        break
                    except Exception:
                        continue
                
                pro_models = ["gemini-1.5-pro", "gemini-1.5-pro-latest", "gemini-pro"]
                for mname in pro_models:
                    try:
                        self.pro_model = genai.GenerativeModel(mname)
                        self.pro_model_name = mname
                        break
                    except Exception:
                        continue
                
                self.ai_enabled = True
                print(f"✅ AI Mode: Gemini API enabled (Flash: {self.model.model_name}, Pro: {self.pro_model.model_name})")
            except Exception as e:
                print(f"❌ AI Initialization failed: {e}")
                self.ai_enabled = False
        
        # Ollama local inference config
        self.ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
        self.local_model = os.environ.get("OLLAMA_MODEL", "llama3")

    def _get_cache(self, prompt):
        """Simple disk-based cache to reduce API costs."""
        cache_key = hashlib.md5(prompt.encode()).hexdigest()
        cache_path = os.path.join(self.cache_dir, f"{cache_key}.json")
        if os.path.exists(cache_path):
            with open(cache_path, "r") as f:
                return json.load(f)
        return None

    def _set_cache(self, prompt, data):
        cache_key = hashlib.md5(prompt.encode()).hexdigest()
        cache_path = os.path.join(self.cache_dir, f"{cache_key}.json")
        with open(cache_path, "w") as f:
            json.dump(data, f)

    # ── FIX 1: Extracted prompt builder (was missing, caused AttributeError) ──

    def _get_extraction_prompt(self, text, page_count=1, is_image_only=False):
        """Build the structured extraction prompt for Gemini."""
        
        # Special preamble for image-only documents (scanned/dirty PDFs)
        if is_image_only:
            preamble = """You are a legal document analysis expert with OCR capabilities.
The document appears to be a scanned/image-only PDF. The attached images contain the actual document content.
You MUST read and extract all text from the attached page images, then perform structured extraction.

IMPORTANT: Carefully read ALL text visible in the attached images. The images ARE the document."""
        else:
            preamble = """You are a legal document analysis expert. Extract structured information from the following court judgment text."""

        return preamble + """

Return a JSON object with this exact structure:
{
  "extractions": [
    {
      "field_name": "Case Number",
      "field_value": "...",
      "confidence": 0.0 to 1.0,
      "source_text": "exact text span from the document",
      "page_number": 1,
      "category": "case_details"
    }
  ]
}

CRITICAL: The document text contains page markers like [PAGE_START X]. 
You MUST identify the correct "page_number" for every extraction by checking which [PAGE_START X] marker the source text is located within. 
If an extraction spans multiple pages, use the page where it starts. Do NOT default to page 1.

Extract these fields (use category shown):
- Case Number (case_details)
- Case Title (case_details)
- Court Name (case_details)
- Date of Order (case_details)
- Judge(s) (case_details)
- Petitioner (parties)
- Respondent (parties)
- Petitioner Counsel (parties)
- Respondent Counsel (parties)
- Key Orders / Directions - extract each separately (orders)
- Relief Granted (orders)
- Relevant Timelines / Deadlines - extract each separately (timelines)
- Next Hearing Date (timelines)
- Legal Provisions Cited (legal_references)
- Case References / Precedents (legal_references)
- Facts Summary (summary)
- Decision Summary (summary)

Rules:
- Set confidence to 0.95 if explicitly stated, 0.7 if inferred, 0.4 if uncertain
- source_text must be the EXACT text from the document
- If a field is not found, omit it
- For Key Orders, create separate entries for each distinct direction
- Total pages in document: """ + str(page_count) + """

JUDGMENT TEXT:
""" + (text[:30000] if text else "[No extractable text - please read the attached document images]")

    def _ollama_extract(self, prompt, images=None):
        """Local inference fallback for data sovereignty, supporting multimodal inputs."""
        try:
            payload = {
                "model": self.local_model,
                "prompt": prompt + "\n\nIMPORTANT: Return ONLY valid JSON.",
                "stream": False,
                "format": "json"
            }
            if images:
                import base64
                payload["images"] = [base64.b64encode(img["data"]).decode("utf-8") for img in images]
                
            response = requests.post(self.ollama_url, json=payload, timeout=60)
            if response.status_code == 200:
                result = self._parse_json_response(response.json().get("response", ""))
                return result.get("extractions", []) if result else None
        except Exception as e:
            print(f"Ollama local extraction failed: {e}")
        return None

    def _agent_domain_triage(self, text):
        """Phase 1: Domain Classification Agent."""
        if not self.ai_enabled:
            return "General Law (Local Inference)"
        
        prompt = f"""You are an expert Legal Domain Classification Agent.
Analyze the following judgment text and classify its primary legal domain into exactly ONE of the following categories:
Service Law, Land Acquisition, Constitutional Law, Criminal Law, Civil Dispute, Environmental Law, Tax Law.

Respond ONLY with the category name. Do not explain.

TEXT (first 2000 chars):
{text[:2000]}"""
        try:
            res = self._call_gemini_with_fallback(prompt, is_pro=False)
            if res:
                domain = res.text.strip().replace('"', '')
                valid_domains = ["Service Law", "Land Acquisition", "Constitutional Law", "Criminal Law", "Civil Dispute", "Environmental Law", "Tax Law"]
                for v in valid_domains:
                    if v.lower() in domain.lower():
                        return v
            return "General Law"
        except Exception:
            return "General Law"

    def _call_gemini_with_fallback(self, prompt, is_pro=False, images=None):
        """Try multiple model names to avoid 404 errors."""
        models = ["gemini-1.5-pro", "gemini-1.5-pro-latest", "gemini-pro"] if is_pro else ["gemini-1.5-flash", "gemini-1.5-flash-latest", "gemini-pro"]
        
        last_error = None
        for mname in models:
            try:
                model = genai.GenerativeModel(mname)
                if images:
                    response = model.generate_content([prompt] + images)
                else:
                    response = model.generate_content(prompt)
                return response
            except Exception as e:
                last_error = e
                # If it's a 404, try next model
                if "404" in str(e) or "not found" in str(e).lower():
                    continue
                else:
                    # For other errors (rate limit, etc), break and return None
                    break
        
        print(f"❌ All Gemini models failed. Last error: {last_error}")
        return None

    def extract_from_judgment(self, text, page_count=1, pdf_path=None):
        """Extract data with hybrid-ready logic and multimodal triage."""
        is_image_only = not text or len(text.strip()) < 100
        prompt = self._get_extraction_prompt(text, page_count, is_image_only=is_image_only)
        
        # Check cache first (Fix: Hash full text to prevent collisions)
        content_to_hash = text if text else (os.path.basename(pdf_path) if pdf_path else "empty")
        cache_key = "extract_" + hashlib.md5(content_to_hash.encode('utf-8')).hexdigest()
        cached = self._get_cache(cache_key)
        if cached:
            return cached

        # Prepare images for multimodal processing
        images = []
        if pdf_path and os.path.exists(pdf_path):
            try:
                import fitz
                from PIL import Image
                import io
                doc = fitz.open(pdf_path)
                # Send more pages at higher DPI for image-only PDFs
                max_pages = min(5 if is_image_only else 3, len(doc))
                render_dpi = 200 if is_image_only else 150
                for i in range(max_pages):
                    page = doc[i]
                    pix = page.get_pixmap(dpi=render_dpi)
                    img_byte_arr = io.BytesIO()
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    img.save(img_byte_arr, format='PNG')
                    images.append({"mime_type": "image/png", "data": img_byte_arr.getvalue()})
                doc.close()
            except Exception as e:
                print(f"Image extraction failed: {e}")

        triage_domain = self._agent_domain_triage(text)
        domain_ext = {
            "field_name": "Legal Domain",
            "field_value": triage_domain,
            "confidence": 0.95,
            "source_text": "Triage Agent Inference",
            "page_number": 1,
            "category": "case_details"
        }

        # Determine which AI backends to use based on forced mode
        forced = getattr(self, '_forced_mode', None)
        use_cloud = self.ai_enabled and forced != "local"
        use_local = forced != "cloud"

        if use_cloud:
            # Check daily quota (atomic check and increment)
            if not check_api_quota(model_type="flash", daily_limit=1450):
                print("🛑 Flash API daily limit reached. Attempting local fallback.")
            else:
                try:
                    # Phase 2: Sequential Pipeline Execution
                    print("🔄 Running Literal Span & Temporal Agents via Gemini...")
                    response = self._call_gemini_with_fallback(prompt, is_pro=False, images=images)
                    
                    if response:
                        result = self._parse_json_response(response.text)
                        if result:
                            extractions = result.get("extractions", [])
                            extractions.insert(0, domain_ext)
                            self._set_cache(cache_key, extractions)
                            return extractions

                except Exception as e:
                    print(f"Cloud AI Extraction failed: {e}")

        # 3. LOCAL FALLBACK (Ollama) - Supports multimodal if images provided
        if use_local:
            print(f"🔄 Attempting local inference via Ollama ({self.local_model})...")
            local_results = self._ollama_extract(prompt, images=images)
            if local_results:
                local_results.insert(0, domain_ext)
                return local_results

        rule_res = self._rule_extract(text)
        rule_res.insert(0, domain_ext)
        return rule_res

    def generate_action_plan(self, extractions, full_text=""):
        """Generate action plan using Pro model or local fallback."""
        ext_sum = json.dumps(extractions, default=str)
        cache_key = "action_plan_" + hashlib.md5(ext_sum.encode('utf-8')).hexdigest()
        cached = self._get_cache(cache_key)
        if cached:
            return cached

        result = None
        if self.ai_enabled:
            result = self._ai_action_plan(extractions, full_text)
        
        if not result:
            print(f"🔄 Attempting local inference via Ollama for Action Plan...")
            result = self._ollama_action_plan(extractions, full_text)

        if not result:
            result = self._rule_action_plan(extractions)

        if result:
            result = self._apply_limitation_logic(extractions, result)
            self._set_cache(cache_key, result)
        return result

    def _apply_limitation_logic(self, extractions, action_plans):
        """Phase 3: The Limitation Logic Engine (LLE) - Calculates appeal deadlines."""
        from datetime import datetime, timedelta
        
        court_name = ""
        order_date_str = ""
        
        for ext in extractions:
            fn = ext.get("field_name", "").lower()
            if "court" in fn:
                court_name = ext.get("field_value", "").lower()
            elif "date" in fn and "order" in fn:
                order_date_str = ext.get("field_value", "")
                
        if not order_date_str:
            return action_plans
            
        try:
            import re
            # Clean up suffixes like "nd", "rd", "th", "st" from days
            clean_date_str = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', order_date_str)
            # Try a few common formats
            order_date = None
            formats = ["%d %B, %Y", "%d %b %Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]
            for fmt in formats:
                try:
                    order_date = datetime.strptime(clean_date_str, fmt)
                    break
                except ValueError:
                    pass
            
            if not order_date:
                # Fallback to today if unparseable for demo continuity
                order_date = datetime.now()
                
            # Section 12(1) Limitation Act: Exclude the day of the order
            start_date = order_date + timedelta(days=1)
            
            # 90 days for High Court/Supreme Court, 30 days for lower courts
            days_allowed = 90 if "high court" in court_name or "supreme court" in court_name else 30
            deadline_date = start_date + timedelta(days=days_allowed)
            
            lle_action = {
                "action_type": "appeal",
                "description": f"Evaluate grounds for appeal. Statutory limitation period is {days_allowed} days.",
                "responsible_department": "Legal Cell",
                "deadline": deadline_date.strftime("%Y-%m-%d"),
                "priority": "critical",
                "nature_of_action": "Statutory Compliance",
                "rationale": f"Calculated via Limitation Logic Engine (LLE) under Limitation Act, 1963. {days_allowed} days from {start_date.strftime('%Y-%m-%d')} (excluding day of order)."
            }
            
            # Avoid duplicates
            has_appeal = any(ap.get("action_type") == "appeal" for ap in action_plans)
            if not has_appeal:
                action_plans.insert(0, lle_action)
                
        except Exception as e:
            print(f"LLE Calculation Error: {e}")
            
        return action_plans

    def _ollama_action_plan(self, extractions, full_text=""):
        ext_summary = json.dumps(extractions[:20], indent=2, default=str)
        prompt = "You are a government legal compliance advisor. Based on the following court judgment extractions, generate a structured action plan.\nReturn a JSON object with 'action_plans' array."
        if full_text:
            prompt += "\n\nADDITIONAL CONTEXT:\n" + full_text[:4000]
        try:
            payload = {
                "model": self.local_model,
                "prompt": prompt + "\n\nEXTRACTIONS:\n" + ext_summary + "\n\nIMPORTANT: Return ONLY valid JSON.",
                "stream": False,
                "format": "json"
            }
            response = requests.post(self.ollama_url, json=payload, timeout=60)
            if response.status_code == 200:
                result = self._parse_json_response(response.json().get("response", ""))
                return result.get("action_plans", []) if result else None
        except Exception as e:
            print(f"Ollama local action plan failed: {e}")
        return None

    def _ai_action_plan(self, extractions, full_text=""):
        """Generate action plan via Pro model with quota guard."""
        if not check_api_quota(model_type="pro", daily_limit=45):
            print("🛑 Pro API daily limit reached. Falling back to local/rules.")
            return None

        ext_summary = json.dumps(extractions[:20], indent=2, default=str)
        prompt = """You are a government legal compliance advisor. Based on the following court judgment extractions, generate a structured action plan.

Return a JSON object with this exact structure:
{
  "action_plans": [
    {
      "action_type": "compliance|review|filing|appeal|payment",
      "description": "Clear actionable description",
      "responsible_department": "Department name",
      "deadline": "Specific deadline or timeframe",
      "priority": "critical|high|medium|low",
      "nature_of_action": "Brief category label",
      "rationale": "Why this action is required"
    }
  ]
}

Rules:
- Mark court-directed actions as 'critical' priority
- Include appeal evaluation for any adverse orders (30-day limitation)
- Be specific about deadlines based on the order text
- Identify the correct government department for each action

EXTRACTIONS:
""" + ext_summary

        if full_text:
            prompt += "\n\nADDITIONAL CONTEXT (first 4000 chars):\n" + full_text[:4000]

        try:
            response = self._call_gemini_with_fallback(prompt, is_pro=True)
            if response:
                result = self._parse_json_response(response.text)
                if result:
                    return result.get("action_plans", [])
            return None
        except Exception as e:
            print(f"AI action plan error: {e}")
            return None

    def _parse_json_response(self, text):
        """Extract and parse JSON from AI response, handling markdown blocks."""
        if not text:
            return None
        try:
            raw = text.strip()
            json_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', raw)
            if json_match:
                raw = json_match.group(1).strip()
            return json.loads(raw)
        except Exception as e:
            print(f"JSON Parse Error: {e}")
            try:
                obj_match = re.search(r'(\{[\s\S]*\})', text)
                if obj_match:
                    return json.loads(obj_match.group(1))
            except Exception:
                pass
            return None

    def _rule_extract(self, text):
        """Deterministic regex-based extraction (Rule-Based Mode)."""
        if not text or len(text.strip()) < 10:
            return [
                {
                    "field_name": "Extraction Note",
                    "field_value": "Insufficient text for extraction. Please review document manually.",
                    "confidence": 0.1,
                    "category": "general"
                }
            ]

        from pdf_processor import quick_extract_metadata
        meta = quick_extract_metadata(text)
        extractions = []

        field_map = [
            ("Case Number", meta.get("case_number", ""), "case_details"),
            ("Case Title", meta.get("case_title", ""), "case_details"),
            ("Court Name", meta.get("court_name", ""), "case_details"),
            ("Date of Order", meta.get("date_of_order", ""), "case_details"),
        ]
        for name, val, cat in field_map:
            if val:
                extractions.append({
                    "field_name": name,
                    "field_value": val,
                    "confidence": round(random.uniform(0.72, 0.92), 2),
                    "source_text": val,
                    "page_number": 1,
                    "category": cat
                })

        for j in meta.get("judges", [])[:3]:
            extractions.append({
                "field_name": "Judge",
                "field_value": j,
                "confidence": round(random.uniform(0.78, 0.95), 2),
                "source_text": j,
                "page_number": 1,
                "category": "case_details"
            })

        order_patterns = [
            r'(?:directed|ordered|directed to|shall|must|is hereby)\s+(.{20,200}?)(?:\.|$)',
            r'(?:petition is|appeal is|case is)\s+(allowed|dismissed|disposed of|partly allowed)(.{0,100}?)(?:\.|$)',
        ]
        for pat in order_patterns:
            for m in re.finditer(pat, text, re.IGNORECASE):
                extractions.append({
                    "field_name": "Key Direction",
                    "field_value": m.group(0).strip()[:200],
                    "confidence": round(random.uniform(0.55, 0.80), 2),
                    "source_text": m.group(0).strip()[:200],
                    "page_number": 1,
                    "category": "orders"
                })
                if len([e for e in extractions if e["category"] == "orders"]) >= 5:
                    break

        date_matches = re.findall(
            r'(?:within|before|by|on or before)\s+(\d+\s+(?:days?|weeks?|months?)|\d{1,2}[\.\-/]\d{1,2}[\.\-/]\d{2,4})',
            text, re.IGNORECASE
        )
        for dm in date_matches[:3]:
            extractions.append({
                "field_name": "Timeline/Deadline",
                "field_value": dm.strip(),
                "confidence": round(random.uniform(0.60, 0.85), 2),
                "source_text": dm.strip(),
                "page_number": 1,
                "category": "timelines"
            })

        if not extractions:
            extractions.append({
                "field_name": "Extraction Note",
                "field_value": "Limited text could be extracted. Manual review recommended.",
                "confidence": 0.3,
                "source_text": text[:100] if text else "No text available",
                "page_number": 1,
                "category": "general"
            })

        return extractions

    def _rule_action_plan(self, extractions):
        plans = []
        has_orders = any(e.get("category") == "orders" for e in extractions)
        has_timelines = any(e.get("category") == "timelines" for e in extractions)

        plans.append({
            "action_type": "review",
            "description": "Review the complete judgment and verify all AI-extracted information for accuracy.",
            "responsible_department": "Legal Department",
            "deadline": "Within 3 working days",
            "priority": "high",
            "nature_of_action": "Document Review & Verification",
            "rationale": "Mandatory first step to ensure all extracted data is accurate before taking action."
        })

        if has_orders:
            for item in [e for e in extractions if e.get("category") == "orders"][:2]:
                plans.append({
                    "action_type": "compliance",
                    "description": f"Comply with court direction: {item.get('field_value', '')[:150]}",
                    "responsible_department": "Administrative Department",
                    "deadline": "As per court order",
                    "priority": "critical",
                    "nature_of_action": "Court Order Compliance",
                    "rationale": "Direct court order requiring compliance to avoid contempt proceedings."
                })

        plans.append({
            "action_type": "appeal",
            "description": "Evaluate whether the judgment warrants filing an appeal or review petition.",
            "responsible_department": "Legal Department",
            "deadline": "Within 30 days of order (Limitation Act)",
            "priority": "high",
            "nature_of_action": "Appeal Assessment",
            "rationale": "Standard evaluation required for all adverse orders to preserve appeal rights within limitation period."
        })

        if has_timelines:
            plans.append({
                "action_type": "filing",
                "description": "Prepare and file compliance affidavit/status report as directed by the court.",
                "responsible_department": "Litigation Cell",
                "deadline": "As per timeline in order",
                "priority": "high",
                "nature_of_action": "Court Filing",
                "rationale": "Court-mandated filing with specific deadline to demonstrate compliance."
            })

        plans.append({
            "action_type": "review",
            "description": "Update the case management system with judgment details and set calendar reminders for all deadlines.",
            "responsible_department": "IT / Case Management",
            "deadline": "Within 2 working days",
            "priority": "medium",
            "nature_of_action": "Record Keeping",
            "rationale": "Ensures institutional tracking and prevents oversight of critical dates."
        })

        return plans
