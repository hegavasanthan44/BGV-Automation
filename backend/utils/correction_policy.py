"""Phase 11 pure policy. Unknown is neither a match nor a confirmed mismatch."""
import hashlib
import hmac
import re
from base64 import urlsafe_b64encode

def classification_state(suggested, label_differs=False, declared=None):
    if not suggested or str(suggested).strip().casefold() in ("unknown","not analyzed","none"):
        return "Unknown — manual inspection required"
    if label_differs or (declared is not None and str(suggested).strip().casefold()!=str(declared).strip().casefold()):
        return "Mismatch"
    return "Match — category only"

def correction_token(secret,cid,rid):
    if len(secret)<32:
        raise ValueError("Agent link key is missing or too short.")
    return "correction_"+urlsafe_b64encode(hmac.digest(secret,f"bgv-correction:v1:{cid}:{rid}".encode(),"sha256")).decode().rstrip("=")

def digest_token(token):
    if not re.fullmatch(r"correction_[A-Za-z0-9_-]{43}",token or ""):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def replacement_allowed(original_sha, new_sha, existing_hashes):
    return bool(new_sha and new_sha!=original_sha and new_sha not in set(existing_hashes))

def may_request(closed, signed_report, signed_request, active, revoked):
    return not any((closed,signed_report,signed_request,active,revoked))
