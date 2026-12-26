"""Server-side company policy binding; caller must have authenticated and locked case."""
from fastapi import HTTPException
from backend.models.company_policy import CaseCompanyPolicy
from backend.utils.company_collection import derive_checklist, validate_collection, guard_existing_documents

def snapshot(db,case):
    row=db.get(CaseCompanyPolicy,case.case_id)
    return row.snapshot if row else {}

def save_company_data(db,case,submission,form,docs):
    policy=snapshot(db,case)
    schema=policy.get("form_schema")
    raw=form.company_data
    try:
        data=validate_collection(schema,raw)
        if schema:
            checklist=derive_checklist(policy["document_checklist"],schema,data)
            old=submission.form_data.get("company_data") if submission and submission.form_data else None
            guard_existing_documents(old,data,[d["document_type"] for d in docs],checklist)
            case.document_checklist=checklist
        values=form.model_dump(mode="json",exclude={"company_data"})
        if data is not None:
            values["company_data"]=data
            ed=data["education"]
            values["education_details"]=f"{ed['qualification']}; {ed['institution']}; Graduation year: {ed['graduation_year']}"
        return values
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None

def verify_company_data(db,case,submission):
    policy=snapshot(db,case)
    schema=policy.get("form_schema")
    if not schema:return
    try:
        data=validate_collection(schema,submission.form_data.get("company_data"))
        expected=derive_checklist(policy["document_checklist"],schema,data)
        if expected!=case.document_checklist:
            raise ValueError("Saved checklist is inconsistent. Save the company form again.")
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None

def include_company_form(db,case,sub,manifest):
    policy=snapshot(db,case)
    if policy.get("form_schema"):
        # Exact frozen synthetic form appears ONLY in approved private vendor package /
        # authorized staff manifest. Existing historical fingerprints remain unchanged.
        manifest={**manifest,"company_profile":policy["profile_id"],
                  "fictional_candidate_form":sub.form_data}
    return manifest
