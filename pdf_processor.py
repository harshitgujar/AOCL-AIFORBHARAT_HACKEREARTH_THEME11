"""
PDF Processor for ALCO - Extracts text and positional metadata from court judgment PDFs.
"""

import fitz
import os
import re


def extract_text_from_pdf(pdf_path):
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    doc = fitz.open(pdf_path)
    result = {"page_count": len(doc), "total_chars": 0, "pages": [], "full_text": ""}
    all_text = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        if len(text.strip()) < 50:
            td = page.get_text("dict")
            parts = []
            for b in td.get("blocks", []):
                if b.get("type") == 0:
                    for l in b.get("lines", []):
                        for s in l.get("spans", []):
                            parts.append(s.get("text", ""))
            if parts:
                text = " ".join(parts)

        blocks = []
        for b in page.get_text("blocks"):
            if b[6] == 0:
                blocks.append({"text": b[4].strip(), "bbox": [round(b[0],2), round(b[1],2), round(b[2],2), round(b[3],2)]})

        result["pages"].append({"page_number": page_num+1, "text": text, "word_count": len(text.split()), "blocks": blocks})
        all_text.append(text)

    doc.close()
    full_text_parts = []
    for i, txt in enumerate(all_text):
        full_text_parts.append(f"\n[PAGE_START {i+1}]\n{txt}\n[PAGE_END {i+1}]\n")
    
    result["full_text"] = "".join(full_text_parts)
    result["total_chars"] = len(result["full_text"])
    return result


def search_text_in_pdf(pdf_path, search_term):
    doc = fitz.open(pdf_path)
    results = []
    for pn in range(len(doc)):
        for inst in doc[pn].search_for(search_term):
            results.append({"page": pn+1, "bbox": [round(inst.x0,2), round(inst.y0,2), round(inst.x1,2), round(inst.y1,2)]})
    doc.close()
    return results


def get_pdf_page_as_image(pdf_path, page_number, dpi=150):
    doc = fitz.open(pdf_path)
    if page_number < 1 or page_number > len(doc):
        doc.close()
        raise ValueError(f"Page {page_number} out of range")
    pix = doc[page_number-1].get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72))
    data = pix.tobytes("png")
    doc.close()
    return data


def quick_extract_metadata(text):
    meta = {"case_number": "", "case_title": "", "court_name": "", "date_of_order": "", "parties": [], "judges": []}

    for pat in [r'(?:W\.?P\.?|WP|Writ Petition|Civil Appeal|SLP)\s*(?:\(C\)|\(Crl\))?\s*(?:No\.?)?\s*(\d+[\s/]*(?:of|\/)\s*\d{4})',
                r'(?:Case\s*No\.?)\s*[:\-]?\s*(\S+(?:\s+of\s+\d{4})?)']:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            meta["case_number"] = m.group(0).strip()
            break

    for pat in [r'(?:dated|decided on|order dated)\s*[:\-]?\s*(\d{1,2}[\.\-/]\d{1,2}[\.\-/]\d{2,4})',
                r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s*,?\s*\d{4})']:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            meta["date_of_order"] = m.group(1).strip() if m.lastindex else m.group(0).strip()
            break

    for pat in [r'(?:IN THE\s+)?(HIGH COURT OF\s+[\w\s]+(?:AT\s+\w+)?)', r'(?:IN THE\s+)?(SUPREME COURT OF INDIA)']:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            meta["court_name"] = m.group(1).strip().title()
            break

    vm = re.search(r'([\w\s\.]+?)\s+(?:Vs?\.?|Versus)\s+([\w\s\.]+?)(?:\n|$)', text, re.IGNORECASE)
    if vm:
        meta["case_title"] = f"{vm.group(1).strip()} vs {vm.group(2).strip()}"

    for m in re.findall(r'(?:HON\'?BLE|Hon\'?ble)\s+((?:MR\.?\s*)?JUSTICE\s+[\w\s\.]+)', text, re.IGNORECASE):
        meta["judges"].append(m.strip())

    return meta
