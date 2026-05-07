"""
PDF Preprocessor for ALCO — Handles "dirty PDF" reality.
Implements deskewing, contrast enhancement, noise reduction, and stamp mitigation
to clean scanned/degraded court judgment PDFs before AI extraction.
"""

import fitz
import os
import io
import math
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

# Quality thresholds
MIN_DPI_THRESHOLD = 150
LOW_CONTRAST_THRESHOLD = 80


class PDFPreprocessor:
    """Pipeline to clean and enhance degraded court judgment PDFs."""

    def __init__(self, dpi=300):
        self.dpi = dpi
        self.quality_report = {}

    def preprocess(self, pdf_path):
        """
        Full preprocessing pipeline. Returns path to cleaned PDF and quality report.
        Steps: Analyze → Deskew → Enhance Contrast → Denoise → Binarize → Rebuild PDF
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        doc = fitz.open(pdf_path)
        num_pages = len(doc)
        
        self.quality_report = {
            "original_pages": num_pages,
            "pages_cleaned": 0,
            "pages_skipped": 0,
            "issues_detected": [],
            "preprocessing_applied": [],
        }

        # Check if PDF is already clean digital text
        if self._is_clean_digital(doc, num_pages):
            self.quality_report["pages_skipped"] = num_pages
            doc.close()
            self.quality_report["preprocessing_applied"].append("none_needed")
            return pdf_path, self.quality_report

        # Process each page
        cleaned_doc = fitz.open()
        try:
            for page_num in range(num_pages):
                page = doc[page_num]
                pix = page.get_pixmap(matrix=fitz.Matrix(self.dpi / 72, self.dpi / 72))
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

                # Run pipeline
                img, applied = self._clean_page(img, page_num + 1)

                if applied:
                    self.quality_report["pages_cleaned"] += 1
                    self.quality_report["preprocessing_applied"].extend(applied)

                # Insert cleaned image as new PDF page
                img_bytes = io.BytesIO()
                img.save(img_bytes, format="PNG", dpi=(self.dpi, self.dpi))
                img_bytes.seek(0)
                
                # --- UPDATED CODE ---
                img_doc = fitz.open("png", img_bytes.getvalue())
                pdf_bytes = img_doc.convert_to_pdf() # Convert image to PDF bytes
                temp_pdf = fitz.open("pdf", pdf_bytes) # Open as PDF document
                
                cleaned_doc.insert_pdf(temp_pdf) # Now insert_pdf will work
                
                temp_pdf.close()
                img_doc.close()
                # --------------------

        except Exception as e:
            cleaned_doc.close()
            doc.close()
            raise e

        doc.close()

        # Save cleaned PDF
        base, ext = os.path.splitext(pdf_path)
        cleaned_path = f"{base}_cleaned{ext}"
        cleaned_doc.save(cleaned_path)
        cleaned_doc.close()

        self.quality_report["preprocessing_applied"] = list(set(self.quality_report["preprocessing_applied"]))
        return cleaned_path, self.quality_report

    def analyze_quality(self, pdf_path):
        """Analyze PDF quality without modifying it. Returns quality metrics."""
        doc = fitz.open(pdf_path)
        metrics = {
            "page_count": len(doc),
            "is_digital": self._is_clean_digital(doc),
            "estimated_dpi": [],
            "text_density": [],
            "issues": [],
        }

        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            word_count = len(text.split())
            metrics["text_density"].append(word_count)

            # Check for images (scanned pages)
            images = page.get_images()
            if images and word_count < 50:
                metrics["issues"].append(f"Page {page_num+1}: Likely scanned (low text, has images)")

            # Estimate DPI from image resolution
            for img in images:
                xref = img[0]
                base_image = doc.extract_image(xref)
                if base_image:
                    w, h = base_image.get("width", 0), base_image.get("height", 0)
                    if w > 0:
                        est_dpi = int(w / (page.rect.width / 72))
                        metrics["estimated_dpi"].append(est_dpi)
                        if est_dpi < MIN_DPI_THRESHOLD:
                            metrics["issues"].append(f"Page {page_num+1}: Low DPI (~{est_dpi})")

        doc.close()
        return metrics

    def _is_clean_digital(self, doc, num_pages):
        """Check if PDF is clean digital text (not scanned)."""
        total_words = 0
        total_images = 0
        for page_num in range(min(3, num_pages)):
            page = doc[page_num]
            total_words += len(page.get_text("text").split())
            total_images += len(page.get_images())
        # If we have substantial text and few/no images, it's digital
        return total_words > 200 and total_images <= 1

    def _clean_page(self, img, page_num):
        """Apply cleaning pipeline to a single page image."""
        applied = []

        # 1. Auto-rotate / Deskew
        img, rotated = self._deskew(img)
        if rotated:
            applied.append("deskew")

        # 2. Convert to grayscale for processing
        gray = img.convert("L")

        # 3. Contrast enhancement
        enhancer = ImageEnhance.Contrast(gray)
        stats = gray.getextrema()
        contrast_range = stats[1] - stats[0]
        if contrast_range < 200:
            factor = min(2.5, 250 / max(contrast_range, 1))
            gray = enhancer.enhance(factor)
            applied.append("contrast_enhancement")

        # 4. Brightness normalization
        enhancer = ImageEnhance.Brightness(gray)
        gray = enhancer.enhance(1.1)

        # 5. Noise reduction (median filter for salt-and-pepper noise)
        gray = gray.filter(ImageFilter.MedianFilter(size=3))
        applied.append("denoise")

        # 6. Sharpening (to recover text edges after denoising)
        gray = gray.filter(ImageFilter.SHARPEN)
        applied.append("sharpen")

        # 7. Stamp/watermark mitigation
        # Threshold-based: stamps are usually lighter than text
        gray, stamp_removed = self._mitigate_stamps(gray)
        if stamp_removed:
            applied.append("stamp_mitigation")

        # Convert back to RGB for PDF embedding
        result = gray.convert("RGB")
        return result, applied

    def _deskew(self, img):
        """Detect and correct rotation/skew using a downsampled image for performance."""
        # Work on a thumbnail for speed
        thumb = img.copy()
        thumb.thumbnail((500, 500))
        gray = thumb.convert("L")
        
        best_angle = 0
        best_score = 0

        # Test small rotations
        for angle in [a * 0.5 for a in range(-10, 11)]:
            rotated = gray.rotate(angle, fillcolor=255, expand=False)
            
            # Use numpy for projection profile - much faster than Python loops
            data = np.asarray(rotated)
            # Calculate variance of horizontal projection (row means)
            # Max variance = sharpest horizontal lines (best alignment)
            row_means = np.mean(data, axis=1)
            variance = np.var(row_means)
            
            if variance > best_score:
                best_score = variance
                best_angle = angle

        if abs(best_angle) > 0.2:
            img = img.rotate(best_angle, fillcolor=(255, 255, 255), expand=True)
            return img, True
        return img, False

    def _mitigate_stamps(self, gray_img):
        """
        Remove/reduce rubber stamps and watermarks.
        Stamps are typically colored (red/blue) and lighter than black text.
        In grayscale, stamps appear as mid-gray while text is near-black.
        """
        pixels = list(gray_img.getdata())
        w, h = gray_img.size

        # Count mid-gray pixels (potential stamps: 100-180 range)
        stamp_pixels = sum(1 for p in pixels if 100 < p < 180)
        stamp_ratio = stamp_pixels / len(pixels)

        if stamp_ratio > 0.05:  # More than 5% mid-gray pixels suggests stamps
            # Adaptive thresholding using Image.point() for high performance (C-based LUT)
            # Logic: p > 140 -> 255; 100 < p <= 140 -> p + 80; else -> p
            lut = []
            for p in range(256):
                if p > 140:
                    lut.append(255)
                elif p > 100:
                    lut.append(min(255, p + 80))
                else:
                    lut.append(p)
            
            gray_img = gray_img.point(lut)
            return gray_img, True

        return gray_img, False
