"""Offline category preflight: filename clues never prove authenticity or override text."""
import re
from pathlib import PurePath

LABELS = (
    "BGV Form", "Letter of Authorization", "Aadhaar Card", "PAN Card",
    "UAN Number / PF Service History", "Graduation Certificate", "Passport",
    "Post-Graduation Certificate", "Previous Employment Offer Letter",
    "Appointment Letter", "Experience / Relieving Letter", "Last 3 Months Payslips",
    "Bank Statement", "Form 16", "Bachelor's Qualification Certificate",
    "Highest Educational Qualification Certificate", "COI Screenshot",
    "Offer Letter", "Payslips", "Service Letter", "School Marksheet",
)
ALIASES = {
    "Aadhaar Card": ("aadhaar", "aadhar", "aadhaarcard", "aadharcard", "uidai", "unique identification authority of india"),
    "PAN Card": ("permanent account number", "pan card", "pancard", "permanent account number card", "pan"),
    "BGV Form": ("background verification form", "bgv form", "bgvform"),
    "Letter of Authorization": ("letter of authorization", "letter of authorisation", "loa"),
    "School Marksheet": ("mark sheet", "marksheet", "10th mark sheet", "secondary school certificate"),
    "Form 16": ("form 16", "form16"),
    "UAN Number / PF Service History": ("uan pf service history", "pf service history", "uan number"),
    "Bachelor's Qualification Certificate": ("bachelors qualification certificate", "bachelor s qualification certificate", "bachelor degree certificate"),
}
def norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).casefold()))
def canonical(label):
    match = re.fullmatch(r"Employment [1-4] - (Offer Letter|Payslips|Service Letter)", label)
    if match:
        return match.group(1)
    return {"Previous Employment Offer Letter":"Offer Letter", "Last 3 Months Payslips":"Payslips",
            "Experience / Relieving Letter":"Service Letter"}.get(label,label)
def vocabulary(allowed):
    items = {}
    for label in (*LABELS, *allowed):
        key = canonical(label)
        for variant in (label, key, *ALIASES.get(label, ())):
            items[norm(variant)] = key
    return items
def detect(text, allowed, *, filename=False):
    words = vocabulary(allowed)
    lines = [norm(x) for x in str(text).splitlines() if x.strip()]
    # Only a title/heading is strong evidence. Body mentions can be a checklist.
    heading_lines = [re.sub(r"^(?:document type|document category|document title|synthetic test document|fictional test document) ", "", x) for x in lines[:12]]
    exact = {words[x] for x in heading_lines if x in words}
    if len(exact) == 1:
        return next(iter(exact))
    if len(exact) > 1:
        return "Unknown"
    if not filename:
        from backend.utils.document_layout import layout_category
        return layout_category(text, set(words.values()), allowed)
    stem = norm(PurePath(text).stem)
    hits = []
    for label,category in sorted(words.items(),key=lambda item:len(item[0]), reverse=True):
        for m in re.finditer(r"(?<!\w)"+re.escape(label)+r"(?!\w)",stem):
            if not any(m.start()>=a and m.end()<=b for a,b,_ in hits):
                hits.append((m.start(),m.end(),category))
    labels = {x[2] for x in hits}
    return next(iter(labels)) if len(labels)==1 else "Unknown"

def preflight(expected, filename, text, quality, allowed):
    name = detect(filename, allowed, filename=True)
    content = detect(text, allowed)
    expected_kind = canonical(expected)
    low = (quality or {}).get("partial",False) or (quality or {}).get("observation","").startswith(("OCR caution","Partial"))
    if not str(text).strip():
        outcome = "Unreadable"
        message = "No readable text. Upload a clear image or text-based PDF of "+expected+"."
    elif (content != "Unknown" and content != expected_kind and not low
          and not {content,expected_kind} <= {"Graduation Certificate","Bachelor's Qualification Certificate","Highest Educational Qualification Certificate"}):
        outcome = "Mismatch"
        message = f"Document category mismatch. Expected: {expected}. Detected in text: {content}. Please upload the correct document."
    elif content == "Unknown" or low or content != expected_kind:
        outcome = "Review required"
        message = "Document text category is uncertain or OCR quality is limited. Check the original; this upload requires recruiter review."
        if name != "Unknown" and name != expected_kind:
            message += f" Filename suggests {name}; expected {expected}."
    elif name != "Unknown" and name != expected_kind:
        outcome = "Filename warning"
        message = f"Filename suggests {name}, but extracted text indicates {content}. Check the filename; recruiter review is required."
    else:
        outcome = "Category match"
        message = "Document category matches the extracted text. Identity and authenticity still require review."
    return {"expected":expected,"detected":content,"filename_hint":name,"outcome":outcome,"message":message}
