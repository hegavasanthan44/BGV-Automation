"""Pure role routing for fictional cases; exactly three distinct owned test inboxes."""
import hashlib
import json
import re

EVENT_ROLES={
    "invitation":("candidate","recruiter"),
    "missing_reminder":("candidate","recruiter"),
    "review_notice":("recruiter",None),
    "document_correction":("candidate","recruiter"),
    "form_correction":("candidate","recruiter"),
    "vendor_invitation":("vendor","recruiter"),
    "signed_report_request":("vendor","recruiter"),
    "completion_notice":("recruiter",None),
}
ROLES=("candidate","recruiter","vendor")

def address(value):
    if not isinstance(value,str) or not value.strip() or any(c in value for c in "\r\n"):
        raise ValueError("Enter exactly one owned test email address.")
    # Deliberately narrow ASCII addr-spec subset for owned test inboxes. No display
    # names, quoted strings, IDN, multiple recipients or header syntax.
    value=value.strip()
    if len(value)>254 or value.count("@")!=1:
        raise ValueError("Invalid test email address.")
    local,domain=value.rsplit("@",1)
    if (len(local)>64 or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+",local)
            or local.startswith(".") or local.endswith(".") or ".." in local):
        raise ValueError("Invalid test email address.")
    labels=domain.split(".")
    if (len(labels)<2 or not re.fullmatch(r"[A-Za-z]{2,63}",labels[-1])
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?",x) for x in labels)):
        raise ValueError("Invalid test email domain.")
    return local+"@"+domain.lower()

def allowed_addresses(raw):
    if not raw.strip():return set()
    return {address(x).casefold() for x in raw.split(",")}

def normalized_routes(values):
    if set(values)!=set(ROLES):raise ValueError("All three role addresses are required.")
    routes={k:address(values[k]) for k in ROLES}
    if len({x.casefold() for x in routes.values()})!=3:raise ValueError("Use three distinct owned test inboxes.")
    return routes

def route_digest(routes):
    return hashlib.sha256(json.dumps(normalized_routes(routes),sort_keys=True,separators=(",",":")).encode()).hexdigest()

def validate_routes(values,allowlist):
    routes=normalized_routes(values)
    if not all(x.casefold() in allowlist for x in routes.values()):
        raise ValueError("Every role inbox must be explicitly listed in BGV_ROLE_TEST_INBOXES.")
    return routes

def select_route(routes,event):
    if event not in EVENT_ROLES:raise ValueError("Unsupported role email event.")
    to,cc=EVENT_ROLES[event]
    return routes[to],routes[cc] if cc else None
