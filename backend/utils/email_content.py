"""Deterministic, fictional-only BGV email composition and duplicate keys."""
import hashlib
import json
import re
from base64 import urlsafe_b64encode
from email.message import EmailMessage
from urllib.parse import urlsplit, parse_qs

EVENTS = ("invitation", "missing_reminder", "review_notice")

def extract_local_token(link):
    try:
        parsed = urlsplit(link)
        params = parse_qs(parsed.query, strict_parsing=True)
        tokens = params.get("token", [])
        if (parsed.scheme != "http" or parsed.netloc != "127.0.0.1:8502"
                or parsed.path != "/" or parsed.fragment or set(params) != {"token"}
                or len(tokens) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", tokens[0])):
            raise ValueError
        return tokens[0]
    except (ValueError, TypeError):
        raise ValueError("Use the exact private localhost candidate link created by the recruiter.")

def compose(event, case_id, bgv_type, mandatory, missing, link="", review=None, *, name=None, expiry=None):
    """Professional mode changes presentation only; caller authorizes recipient."""
    from backend.utils.professional_email import professional_enabled,compose_professional
    if professional_enabled():
        return compose_professional(event,case_id,bgv_type,mandatory,missing,link,review,name=name,expiry=expiry)
    start = "Test environment — synthetic data only. No real candidate action is requested.\n\n"
    basic = f"Test case: {case_id}\nBGV type: {bgv_type}\n"
    if event == "invitation":
        subject = "[BGV TEST] Candidate Background Verification — Document Submission Required"
        body = (start + "Dear Candidate,\n\n" + basic
                + "\nPlease upload the following required test documents:\n"
                + "\n".join("- " + item for item in mandatory)
                + "\n\nLocal test portal:\n" + link)
    elif event == "missing_reminder":
        if not missing:
            raise ValueError("There are no missing mandatory document categories.")
        subject = "[BGV TEST] Background Verification — Pending Documents"
        body = (start + "Dear Candidate,\n\n" + basic
                + "\nThe following mandatory upload categories are still missing:\n"
                + "\n".join("- " + item for item in missing)
                + "\n\nLocal test portal:\n" + link)
    elif event == "review_notice":
        if review is None:
            raise ValueError("Run the LangGraph workflow before creating a review notice.")
        subject = "[BGV TEST] AI Document Review Summary"
        body = (start + "Dear Recruiter,\n\n" + basic
                + f"Documents analyzed: {review['analyzed_documents']}/{review['total_documents']}\n"
                + f"Documents with reported differences: {review['difference_count']}\n"
                + f"Missing mandatory categories: {len(review['missing_mandatory'])}\n\n"
                + "Open the local review dashboard: http://127.0.0.1:8503\n"
                + "Human review is required. No verification or employment decision has been made.")
    else:
        raise ValueError("Unsupported communication event.")
    if event != "review_notice":
        if bgv_type=="Standard" and case_id.startswith("ADOBE-BGV-"):
            body += "\n\nComplete the highest qualification and up to four most recent employment records in the digital form. Saving generates per-employment offer letter, payslip and service letter slots. Include fictional reference email addresses."
        elif bgv_type=="Standard" and case_id.startswith("DELL-BGV-"):
            body += "\n\nComplete the digital form with current/permanent addresses, bachelor's education and the last five years of employment/non-employment periods."
        body += "\n\nThis link works only on the computer running the local prototype. Keep it private."
    return subject, body + "\n\nBGV Automation — development test only."

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()

def email_key(case_id, event, recipient, token_hash="", missing=None, review=None):
    # Invitation once per private link; reminder once per unchanged missing set.
    # Review notification once per meaningful summary (not every identical workflow rerun).
    context = token_hash if event == "invitation" else sorted(missing or []) if event == "missing_reminder" else {
        "analyzed": review["analyzed_documents"], "total": review["total_documents"],
        "differences": review["difference_count"], "missing": sorted(review["missing_mandatory"])
    }
    return digest([case_id, event, recipient.casefold(), context])

def preview_key(to, subject, body, cc=None):
    return digest([to, subject, body, cc] if cc else [to, subject, body])

def build_raw_email(to, subject, body, cc=None):
    msg = EmailMessage()
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg.set_content(body)
    return urlsafe_b64encode(msg.as_bytes()).decode("ascii")
# PHASE10_INTEGRATION
# PHASE13_INTEGRATION
# PHASE19_INTEGRATION
