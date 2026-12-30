"""Opt-in cloud extraction for explicitly approved cases or an approved deployment-wide scope.
No billing verification is possible from the developer API key alone.
"""
import os
import re

MAX_TEXT=8000
DEFAULT_LIMIT=3
NOTICE_VERSION = "automatic-gemini-original-v1"
NOTICE_FIELD = "gemini_automatic_notice_version"
NOTICE_TEXT = (
    "After final submission, your BGV documents (including original files and any generated form) "
    "will be sent to the organization's approved paid Google Gemini service for document "
    "classification, field extraction and comparison. Files can contain personal information, "
    "including identity details, photographs and signatures. AI observations are saved for "
    "authorized staff review, not used as an automatic verification decision. Contact your "
    "recruiter if you have questions about the processing or need another submission arrangement."
)

def flag(name):
    return os.getenv(name,"").strip().lower()=="true"

def listed(case_id):
    ids={x.strip() for x in os.getenv("BGV_GEMINI_ORIGINAL_CASE_IDS","").split(",")}
    return bool(isinstance(case_id,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,50}",case_id) and case_id in ids)

def in_scope(case_id):
    # A deployment administrator may opt into all valid case IDs once.
    # This controls eligibility only; it never grants consent or enables billing.
    valid = isinstance(case_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,50}", case_id)
    return bool(valid and (flag("BGV_GEMINI_ORIGINAL_ALL_CASES") or listed(case_id)))

def configured(case_id):
    return (in_scope(case_id) and flag("BGV_GEMINI_ORIGINAL_APPROVED_PAID")
            and flag("AGENT_ALLOW_GEMINI") and not flag("BGV_LOCAL_AI_ENABLED")
            and bool(os.getenv("BGV_GEMINI_ORIGINAL_API_KEY","").strip()))

def consented(form):
    return (form or {}).get("gemini_original_consent") is True

def approved(case_id,form):
    return configured(case_id) and consented(form)

def visual_configured(case_id):
    """Whole-file cloud processing must have its own explicit configuration."""
    return bool(configured(case_id) and flag("BGV_GEMINI_VISUAL_APPROVED")
                and os.getenv("GEMINI_MODEL", "").strip())

def visual_consented(form):
    """Legacy text consent never implies permission to send the original file."""
    return (form or {}).get("gemini_visual_consent") is True

def automatic_configured(case_id):
    """Deployment-level authorization, separate from candidate consent."""
    return bool(visual_configured(case_id)
                and flag("BGV_GEMINI_AUTOMATIC_ORIGINAL")
                and flag("BGV_GEMINI_ORGANIZATION_AUTHORIZED"))

def has_automatic_notice(form):
    return (form or {}).get(NOTICE_FIELD) == NOTICE_VERSION

def automatic_approved(case_id, form):
    return automatic_configured(case_id) and has_automatic_notice(form)

def visual_approved(case_id, form):
    return visual_configured(case_id) and (
        automatic_approved(case_id, form) or
        (consented(form) and visual_consented(form))
    )

def validate_visual_consent(case_id, text_consent, visual_consent):
    if visual_consent and (text_consent is not True or not visual_configured(case_id)):
        raise ValueError("Whole-file Gemini processing requires the approved paid deployment and separate text and whole-file consent.")

def visual_requirements(case_id, form):
    """Staff-facing booleans only; no keys, form values or document contents."""
    return {
        "case_authorized": in_scope(case_id),
        "paid_deployment_confirmed": flag("BGV_GEMINI_ORIGINAL_APPROVED_PAID"),
        "original_api_key_configured": bool(os.getenv("BGV_GEMINI_ORIGINAL_API_KEY", "").strip()),
        "gemini_model_configured": bool(os.getenv("GEMINI_MODEL", "").strip()),
        "gemini_enabled": flag("AGENT_ALLOW_GEMINI"),
        "local_only_disabled": not flag("BGV_LOCAL_AI_ENABLED"),
        "whole_file_processing_enabled": flag("BGV_GEMINI_VISUAL_APPROVED"),
        "candidate_text_consent": consented(form),
        "candidate_whole_file_consent": visual_consented(form),
        "automatic_original_configured": automatic_configured(case_id),
        "automatic_notice_recorded": has_automatic_notice(form),
    }

def original_case(case_id,form):
    # A previously opted-in case cannot silently fall back to synthetic processing.
    return in_scope(case_id) or has_automatic_notice(form) or consented(form) or visual_consented(form) or (form or {}).get("original_document_pilot") is True

def limit(case_id,form):
    if not (approved(case_id,form) or automatic_approved(case_id,form)):return DEFAULT_LIMIT
    try:return min(20,max(1,int(os.getenv("BGV_GEMINI_ORIGINAL_MAX_DOCUMENTS","3"))))
    except ValueError:return DEFAULT_LIMIT

def minimize(text):
    """Best-effort masking, NOT anonymization.
    Name, DOB, education/employment and other personal text can remain.
    Never use unpaid Gemini for these inputs.
    """
    text=str(text or "")[:MAX_TEXT]
    # Keep distinctive category headings, but remove common ID/account/contact values.
    text=re.sub(r"(?i)\b[A-Z]{5}\d{4}[A-Z]\b","[identifier omitted]",text)
    text=re.sub(r"(?i)\b[A-Z]\d{7}\b","[identifier omitted]",text)
    text=re.sub(r"\b\d{4}[ \-]+\d{4}[ \-]+\d{4}\b","[identifier omitted]",text)
    text=re.sub(r"\b\d{9,}\b","[identifier omitted]",text)
    text=re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b","[email omitted]",text)
    text=re.sub(r"(?im)^(\s*(?:account(?: number| no\.?)?|bank account(?: number)?|aadhaar(?: number| no\.?)?|pan(?: number| no\.?)?|uan(?: number| no\.?)?|passport(?: number| no\.?)?|phone(?: number)?|mobile(?: number)?|ifsc|salary|gross pay|net pay)\s*[:=]\s*).+$",r"\1[value omitted]",text)
    return text
