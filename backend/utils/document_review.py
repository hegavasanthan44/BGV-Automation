"""Local document extraction and evidence-based review for fictional test data."""
from backend.utils.field_comparison import validated_gemini_fields
from backend.utils import gemini_original_policy as original_ai
from backend.utils.advanced_ocr import extract_document
from backend.utils.company_collection import classification_catalog, slot_observation, SLOT
import io
import os
import re
from datetime import date, datetime
from pathlib import Path
from backend.utils.category_classification import CATEGORY_CLASSIFIER_VERSION,catalog_type

MAX_TEXT = 20000
MAX_PAGES = 10
LABELS = [
    "BGV Form", "Letter of Authorization", "Aadhaar Card", "PAN Card",
    "UAN Number / PF Service History", "Graduation Certificate", "Passport",
    "Post-Graduation Certificate", "Previous Employment Offer Letter",
    "Appointment Letter", "Experience / Relieving Letter", "Last 3 Months Payslips",
    "Bank Statement", "Form 16", "School Marksheet"
]

def normalize(value):
    return " ".join(str(value).casefold().split())

def extract_text(content, extension):
    # Preserve the original 3-value API used by earlier phases and tests.
    extracted = extract_document(content, extension)
    return extracted.text, extracted.method, extracted.notes

def detect_type(text, allowed):
    # Longest category first; exact normalized label boundaries.
    normalized = normalize(text)
    for label in sorted(allowed, key=len, reverse=True):
        if re.search(r"(?<!\w)" + re.escape(normalize(label)) + r"(?!\w)", normalized):
            return label
    return "Unknown"

def local_fields(text):
    patterns = {
        "full_name": r"(?im)^\s*(?:full name|candidate name|name)\s*:\s*([^\n]+)",
        "date_of_birth": r"(?im)^\s*(?:date of birth|dob)\s*:\s*([^\n]+)",
        "graduation_year": r"(?im)^\s*graduation year\s*:\s*(\d{4})\b"
    }
    result = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if match:
            result[key] = match.group(1).strip()[:150]
    return result

def iso_date(value):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date().isoformat()
        except (ValueError, TypeError):
            continue
    return None

def compare_fields(fields, form):
    result = []
    for key in ("full_name", "date_of_birth", "graduation_year"):
        raw = fields.get(key)
        expected = form.get(key)
        if key == "graduation_year":
            m = re.search(r"(?i)\bgraduation year\s*[:=-]\s*(\d{4})\b", str(form.get("education_details", "")))
            expected = m.group(1) if m else None
        if not raw or not expected:
            status = "Not comparable"
        elif key == "date_of_birth":
            a, b = iso_date(raw), iso_date(expected)
            status = ("Not comparable" if not a or not b else "Same text value" if a == b else "Value differs")
        else:
            status = "Same text value" if normalize(raw) == normalize(expected) else "Value differs"
        result.append({"field": key, "document_value": raw or "", "form_value": expected or "", "observation": status})
    return result

def analyze_document(text, method, notes, declared, allowed, form, use_gemini=False, case_id=None):
    """Legacy text entry point retired; no external transmission."""
    return {'provider':'Unavailable','declared_type':declared,'suggested_type':'Unknown',
            'type_observation':'Unknown','extraction_method':'None','text_length':0,
            'comparisons':compare_fields({},form),'notes':['Use direct Gemini document review.'],
            'review_state':'Human review required','analysis_status':'unavailable'}
