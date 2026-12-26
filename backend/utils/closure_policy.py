"""Pure helpers; all outcomes entered by the fictional human vendor, never inferred by AI."""
import hashlib
import hmac
import re
from base64 import urlsafe_b64encode

STATES = ("Pending", "Passed", "Failed", "Needs clarification")
def vendor_token(secret, cid, grant):
    if len(secret) < 32:
        raise ValueError("Initialize the existing agent secret first.")
    return "vendor_" + urlsafe_b64encode(hmac.digest(secret, f"bgv-vendor:v1:{cid}:{grant}".encode(), "sha256")).decode().rstrip("=")

def digest_token(token):
    if not re.fullmatch(r"vendor_[A-Za-z0-9_-]{43}", token or ""):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def make_items(manifest, report):
    observations = {str(x["document_id"]): x for x in report.get("documents", [])}
    items = []
    for doc in manifest["documents"]:
        obs = observations[str(doc["document_id"])]
        items.append({"id":"doc:"+str(doc["document_id"]), "kind":"Document",
                      "label":doc["document_type"]+" — "+doc["filename"],
                      "provider":obs.get("provider","Unknown"),
                      "ai_observation": {
                          "suggested_type":obs.get("suggested_type"),
                          "label_differs":bool(obs.get("label_differs")),
                          "differing_fields":obs.get("differing_fields",[]),
                          "not_comparable":obs.get("not_comparable",[]),
                          "needs_inspection":bool(obs.get("needs_inspection")),
                          **({"field_status_counts":obs["field_status_counts"]}
                             if "field_status_counts" in obs else {})},
                      "state":"Pending","comment":""})
    for name in manifest["checks"]:
        items.append({"id":"check:"+name,"kind":"Verification check","label":name,
                      "provider":"Not an AI verification","ai_observation":None,
                      "state":"Pending","comment":""})
    ids = [x["id"] for x in items]
    if not manifest["documents"] or not manifest["checks"] or len(ids)!=len(set(ids)):
        raise ValueError("Invalid or empty verification inventory.")
    return items

def all_passed(items):
    return bool(items and any(i["kind"]=="Document" for i in items)
        and any(i["kind"]=="Verification check" for i in items)
        and all(i["state"]=="Passed" and i["comment"].strip() for i in items))

def updated_items(items, item_id, state, comment):
    comment=comment.strip()
    if state not in STATES or not any(i["id"]==item_id for i in items):
        raise ValueError("Unknown item or status.")
    if len(comment)>500 or (state!="Pending" and not comment):
        raise ValueError("Enter a fictional vendor comment for every non-pending status (up to 500 characters).")
    return [{**i,"state":state,"comment":comment} if i["id"]==item_id else i for i in items]
# PHASE15_INTEGRATION
