"""Persist versioned profiles and immutable snapshots without rewriting old cases."""
from backend.utils.company_policy import CATALOG
import copy
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from backend.models.company_policy import CompanyPolicyProfile, CaseCompanyPolicy
from backend.utils.company_policy import load_profiles, metadata, PREVIEW_MESSAGE
from backend.utils.checklist import generate_document_checklist, generate_verification_checklist

def definitions():
    return load_profiles(generate_document_checklist, generate_verification_checklist, CATALOG.with_name("company_policies_phase13.json"))

def seed_profiles(engine):
    # A version identifier never changes the policy attached to existing cases.
    # Resolve differing definitions by creating a new profile ID/version in the catalog.
    with engine.begin() as conn:
        for policy in definitions():
            pid = policy["profile_id"]
            conn.execute(insert(CompanyPolicyProfile).values(profile_id=pid, policy=policy)
                         .on_conflict_do_nothing(index_elements=["profile_id"]))
            saved = conn.execute(select(CompanyPolicyProfile.policy).where(CompanyPolicyProfile.profile_id == pid)).scalar_one()
            if saved != policy:
                raise RuntimeError("Company policy version differs for " + pid + "; keep its original definition or increment the version/profile ID.")

def active_profiles(db):
    # Catalog order and currently selected versions come from validated definitions.
    ids = [p["profile_id"] for p in definitions()]
    rows = db.scalars(select(CompanyPolicyProfile).where(CompanyPolicyProfile.profile_id.in_(ids))).all()
    by_id = {r.profile_id: r.policy for r in rows}
    if set(ids) != set(by_id):
        raise HTTPException(503, "Company policy catalog unavailable. Restart the backend after installation.")
    return [copy.deepcopy(by_id[pid]) for pid in ids]

def profile_for_creation(db, pid):
    row = next((p for p in active_profiles(db) if p["profile_id"] == pid), None)
    if row is None:
        raise HTTPException(400, "Choose a current company workflow from the catalog.")
    return row

def case_metadata(db, case):
    row = db.get(CaseCompanyPolicy, case.case_id)
    data = metadata(row.snapshot if row else None, case.bgv_type, case.vendor_name)
    # Prevent a Standard case lacking its snapshot from being treated as legacy ready.
    if not row and not str(case.case_id).startswith("PWC-BGV-"):
        data["collection_ready"] = False
        data["company_name"] = "Unknown / missing company snapshot"
    if row and (row.snapshot["workflow_type"] != case.bgv_type or
                row.snapshot["vendor_name"] != case.vendor_name):
        data["collection_ready"] = False
        data["notes"].append("Case header differs from its policy snapshot. Do not finalize.")
    return data

def require_collection_ready(db, case):
    if not case_metadata(db, case)["collection_ready"]:
        raise HTTPException(409, PREVIEW_MESSAGE)

def snapshot_row(case_id, policy):
    return CaseCompanyPolicy(case_id=case_id, profile_id=policy["profile_id"], snapshot=copy.deepcopy(policy))
# PHASE13_INTEGRATION
