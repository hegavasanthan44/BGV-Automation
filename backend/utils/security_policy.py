"""Pure staff authentication primitives and deny-by-default HTTP policy."""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

ROLES = ("admin","recruiter","reviewer")
ALL = frozenset(ROLES)
OPS = frozenset(("admin","recruiter"))
REVIEW = frozenset(("admin","reviewer"))
ADMIN = frozenset(("admin",))
SALT_BYTES=16
ABSOLUTE_TTL=timedelta(hours=8)
IDLE_TTL=timedelta(minutes=30)
# OWASP scrypt alternative: N=2^15, r=8, p=3.
def _derive(password,salt):
    return hashlib.scrypt(password.encode("utf-8"),salt=salt,n=32768,r=8,p=3,dklen=32,maxmem=128*1024*1024)

def password_hash(password):
    if not 14<=len(password)<=128 or len(password.encode("utf-8"))>512:
        raise ValueError("Use a password of 14–128 characters (maximum 512 UTF-8 bytes).")
    salt=secrets.token_bytes(SALT_BYTES)
    return "scrypt-v1$"+salt.hex()+"$"+_derive(password,salt).hex()

def password_matches(password,encoded):
    if len(password)>128 or len(password.encode("utf-8"))>512:return False
    try:
        version,salt,digest=encoded.split("$")
        raw=bytes.fromhex(salt); expected=bytes.fromhex(digest)
        if version!="scrypt-v1" or len(raw)!=16 or len(expected)!=32:return False
        return hmac.compare_digest(_derive(password,raw),expected)
    except (ValueError,TypeError,AttributeError):return False

def new_session():
    return "staff_"+secrets.token_urlsafe(32)

def staff_digest(token):
    if not re.fullmatch(r"staff_[A-Za-z0-9_-]{43}",token or ""):return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def bearer(value):
    chunks=(value or "").split()
    return chunks[1] if len(chunks)==2 and chunks[0].lower()=="bearer" else ""

def valid_session(now,expires,last_seen,revoked,active):
    return bool(active and not revoked and now<expires and now<last_seen+IDLE_TTL)

# Each route is explicit; an added endpoint is denied until reviewed.
ID=r"[^/]+"
RULES=[
 ("GET",r"/","public","home"),("GET",r"/health","public","health"),
 ("POST",r"/auth/login","public","login"),
 ("GET",r"/auth/me",ALL,"session_check"),("POST",r"/auth/logout",ALL,"logout"),
 ("GET",r"/auth/audit",ADMIN,"security_audit"),
 ("GET",r"/candidate/portal","candidate","candidate_portal"),
 ("PUT",r"/candidate/form","candidate","candidate_form"),
 ("POST",r"/candidate/documents","candidate","candidate_upload"),
 ("DELETE",rf"/candidate/documents/{ID}","candidate","candidate_remove"),
 ("POST",r"/candidate/submit","candidate","candidate_submit"),
 ("GET",r"/recruiter/cases",ALL,"case_list"),
 ("GET",rf"/recruiter/cases/{ID}",ALL,"case_detail"),
 ("POST",r"/recruiter/create-case",OPS,"case_create"),
 ("POST",rf"/recruiter/cases/{ID}/candidate-link",OPS,"rotate_candidate_link"),
 ("GET",rf"/review/cases/{ID}",ALL,"review_read"),
 ("POST",rf"/review/cases/{ID}/documents/{ID}",REVIEW,"review_analyze"),
 ("GET",rf"/review/cases/{ID}/documents/{ID}/hr-comparison",ALL,"hr_comparison_read"),
 ("POST",rf"/review/cases/{ID}/documents/{ID}/hr-comparison",ALL,"hr_comparison_record"),
 ("GET",rf"/review/cases/{ID}/documents/{ID}/original",ALL,"hr_original_inspection"),
 ("GET",rf"/workflow/cases/{ID}/runs",ALL,"workflow_read"),
 ("POST",rf"/workflow/cases/{ID}/run",REVIEW,"workflow_run"),
 ("GET",r"/email/config",OPS,"email_config"),
 ("GET",rf"/email/cases/{ID}/logs",OPS,"email_logs"),
 ("POST",rf"/email/cases/{ID}/preview",OPS,"email_preview"),
 ("POST",rf"/email/cases/{ID}/send",OPS,"email_send"),
 ("GET",rf"/vendor/cases/{ID}",OPS,"vendor_read"),
 *[("POST",rf"/vendor/cases/{ID}/"+suffix,OPS,"vendor_"+suffix.replace("-","_"))
   for suffix in ("prepare","approve","package","record-handoff","check","reports")],
 ("POST",rf"/vendor/cases/{ID}/reports/{ID}/download",OPS,"vendor_report_download"),
 ("GET",r"/agent/(?:status|jobs)",OPS,"agent_read"),
 ("POST",r"/agent/control",OPS,"agent_control"),
 ("POST",rf"/agent/cases/{ID}/(?:enroll|toggle)",OPS,"agent_case_control"),
 ("GET",r"/monitoring/(?:options|overview)",OPS,"monitoring_read"),
 ("GET",rf"/monitoring/cases/{ID}/timeline",OPS,"monitoring_timeline"),
 ("GET",r"/monitoring/export",OPS,"report_export")
]
def policy(method,path):
    for verb,pattern,roles,action in RULES:
        if verb==method.upper() and re.fullmatch(pattern,path):
            return roles,action
    return None,"unmapped_route"

RULES += [

 ("GET",rf"/closure/cases/{ID}",OPS,"closure_read"),
 *[("POST",rf"/closure/cases/{ID}/"+suffix,OPS,"closure_"+suffix)
   for suffix in ("enable","approve","revoke","close")],
 ("GET",rf"/closure/cases/{ID}/report",OPS,"closure_report"),
 ("GET",r"/vendor-portal/session","vendor","vendor_session"),
 ("GET",r"/vendor-portal/package","vendor","vendor_package"),
 ("GET",r"/vendor-portal/generated-report","vendor","vendor_generate_report"),
 ("POST",r"/vendor-portal/item","vendor","vendor_item"),
 ("POST",r"/vendor-portal/signed-report","vendor","vendor_signed_report"),
]
# PHASE10_INTEGRATION

RULES += [
 ("GET",rf"/corrections/cases/{ID}",OPS,"correction_read"),
 ("POST",rf"/corrections/cases/{ID}/request",OPS,"correction_request"),
 ("GET",r"/correction-portal/session","correction","correction_session"),
 ("POST",r"/correction-portal/replacement","correction","correction_replacement"),
]
# PHASE11_INTEGRATION

RULES += [
 ("GET", r"/company/policies", OPS, "company_catalog"),
 ("POST", r"/company/cases", OPS, "company_case_create"),
]
# PHASE12_INTEGRATION
RULES += [
 ("GET",r"/case-workspace/overview",OPS,"case_workspace_overview"),
 ("GET",rf"/case-workspace/cases/{ID}",OPS,"case_workspace_detail"),
 ("GET",rf"/case-workspace/cases/{ID}/pdf",OPS,"case_workspace_export"),
]
# PHASE19_INTEGRATION

RULES += [
 ("GET",rf"/original-vendor/cases/{ID}",OPS,"original_vendor_status"),
 *[("POST",rf"/original-vendor/cases/{ID}/"+suffix,OPS,"original_vendor_"+suffix)
   for suffix in ("prepare","approve","revoke","close")],
 ("GET",rf"/original-vendor/cases/{ID}/access-code",OPS,"original_vendor_access_code"),
 ("GET",rf"/original-vendor/cases/{ID}/report",OPS,"original_vendor_report"),
]
