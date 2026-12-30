"""Conservative layout cues for ordinary documents; never use filenames/form values."""
import re

def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).casefold()))

def layout_category(text, labels, preferred=()):
    """Return a content-based category only for distinctive visible headings.
    A specific education slot is not inferred from a generic certificate.
    """
    lines = [_norm(x) for x in str(text).splitlines() if x.strip()][:14]
    header = " ".join(lines)
    hits = set()
    if (any(re.search(r"\b(?:unique identification authority of india|uidai|aadhaar|aadhar)\b", x) for x in lines)
            and ("government of india" in header or "unique identification authority of india" in header or "uidai" in header
                 or any(x in ("aadhaar","aadhar","aadhaar card","aadhar card") for x in lines))):
        hits.add("Aadhaar Card")
    if ("permanent account number" in header or
        ("income tax department" in header and re.search(r"\b[a-z]{5}[0-9]{4}[a-z]\b", header))):
        hits.add("PAN Card")
    if any(re.fullmatch(r"(?:secondary school (?:leaving )?certificate|school marksheet|higher secondary (?:school )?(?:certificate|examination)|(?:class )?(?:10th|12th|x|xii) (?:mark sheet|marksheet)|statement of marks secondary school examination)", x) for x in lines):
        hits.add("School Marksheet")
    if any(re.fullmatch(r"(?:background verification form|background verification application form)", x) for x in lines):
        hits.add("BGV Form")
    if any(re.fullmatch(r"letter of authori[sz]ation", x) for x in lines):
        hits.add("Letter of Authorization")
    # Bachelor's evidence requires an actual award/course and not merely a generic certificate.
    certificate = any(re.search(r"\b(?:degree certificate|provisional degree certificate|course completion certificate)\b", x) for x in lines)
    bachelor = bool(re.search(r"\b(?:bachelor(?: s)? (?:of|degree)|b ?tech|b ?sc|b ?com|bca|bba)\b", header))
    master = bool(re.search(r"\bmaster(?: s)? (?:of|degree)\b", header))
    if certificate and bachelor and not master:
        possible = ["Bachelor's Qualification Certificate", "Graduation Certificate", "Highest Educational Qualification Certificate"]
        available = [x for x in possible if x in preferred]
        # "Highest" is a collection-slot label only: the review cannot establish
        # that no higher qualification exists. A unique applicable slot is sufficient.
        if len(available)==1: hits.add(available[0])
        elif not available and "Graduation Certificate" in labels: hits.add("Graduation Certificate")
    if certificate and master and not bachelor:
        if "Highest Educational Qualification Certificate" in preferred and "Post-Graduation Certificate" not in preferred:
            hits.add("Highest Educational Qualification Certificate")
        elif "Post-Graduation Certificate" in labels:
            hits.add("Post-Graduation Certificate")
    # School marksheets intentionally remain distinguishable even outside the company checklist.
    pool = set(labels) | {"School Marksheet"}
    hits = hits & pool
    return next(iter(hits)) if len(hits)==1 else "Unknown"

def plausible_name(value):
    """A narrow heuristic, never an identity match. Keep uncertain layout names visible."""
    value = value.strip()
    if len(value)>120 or not 2<=len(value.split())<=6:
        return False
    if not all(c.isalpha() or c.isspace() or c in ".'-" for c in value):
        return False
    if re.search(r"\b(?:government|india|authority|department|aadhaar|aadhar|address|father|mother|husband|wife|gender|male|female|certificate|university|college|signature|name|birth|date|number|card|income|tax|student|candidate)\b", value, re.I):
        return False
    return True

def layout_candidates(text, category):
    """Return unlabelled literal candidates separately from explicit labelled values."""
    lines = [x.strip() for x in str(text).splitlines() if x.strip()]
    values = {}
    def add(field, value):
        value = value.strip(" \t,;")
        if value and value not in values.setdefault(field,[]) and len(values[field])<8:
            values[field].append(value)
    if category == "Aadhaar Card":
        for i,line in enumerate(lines):
            # A common card layout: holder name immediately above labelled DOB.
            if i and re.match(r"(?i)^(?:d\.?\s*o\.?\s*b\.?|date of birth)\b",line) and plausible_name(lines[i-1]):
                # No inference next to an explicit parent/guardian label.
                if i<2 or not re.search(r"(?i)\b(?:father|mother|guardian|husband|wife)\b", lines[i-2]):
                    add("full_name",lines[i-1])
    if category in {"Aadhaar Card", "PAN Card"}:
        # OCR often places noise before DOB and after the date.
        for i,line in enumerate(lines):
            match=re.search(r"(?i)\b(?:DOB|D\.O\.B\.?|date of birth)\s*[:=-]?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})\b",line)
            if not match: continue
            add("date_of_birth",match[1])
            if category != "Aadhaar Card": continue
            # Look only near DOB, without using the saved candidate name.
            for previous in reversed(lines[max(0,i-3):i]):
                if re.search(r"(?i)\b(?:father|mother|guardian|address|husband|wife)\b",previous): break
                # A title-cased Latin name following OCR border noise.
                candidate=re.match(r"^[^A-Za-z]*([A-Z][a-z]+(?:[ -][A-Z][a-z]+){1,4})\b",previous)
                if candidate:
                    value=re.sub(r"\s+(?:We|He|The|In|Of)$", "", candidate[1])
                    if plausible_name(value):
                        add("full_name",value); break
    if category in {"Graduation Certificate","Post-Graduation Certificate",
                    "Bachelor's Qualification Certificate","Highest Educational Qualification Certificate"}:
        # Certificate prose, not form-value-guided search.
        joined = " ".join(lines)
        for match in re.finditer(r"(?i)\b(?:this is to certify that|hereby certify that)\s+(.{3,120}?)\s+(?:has successfully completed|has completed|has passed|was awarded|has been awarded|is awarded)\b",joined):
            if plausible_name(match[1]): add("full_name",match[1])
        for line in lines[:8]:
            if re.fullmatch(r"[\w .&'-]{3,100}\s+(?:University|College|Institute(?: of [\w .&'-]+)?)",line,re.I) and not re.search(r"\b(?:name|affiliated|certificate)\b",line,re.I):
                add("institution",line)
        for line in lines:
            if re.fullmatch(r"(?i)(?:Bachelor|Master) of [\w .&()/-]{2,100}",line):
                add("qualification",line)
    return values
