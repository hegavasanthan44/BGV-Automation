"""Targeted fictional reference-field edits. No identity decisions or arbitrary JSON paths."""
import copy
import hashlib
import json
import re
from backend.utils.field_comparison import line_field, normalized
from backend.utils.company_collection import Education
from backend.models.candidate_form import CandidateForm

LABELS={"institution":"Institution","qualification":"Qualification","graduation_year":"Graduation year",
        "date_of_birth":"Date of birth","current_address":"Current address","permanent_address":"Permanent address"}
EDU={"institution","qualification","graduation_year"}

def form_bytes(form):
    return json.dumps(form,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8")

def digest(form):
    return hashlib.sha256(form_bytes(form)).hexdigest()

def legacy_parts(form,field):
    parts=re.split(r"([;\n])",str(form.get("education_details") or ""))
    indices=[i for i in range(0,len(parts),2) if (line_field(parts[i]) or (None,))[0]==field]
    if len(indices)!=1:raise ValueError("Legacy education needs exactly one explicit labelled field.")
    return parts,indices[0]

def read_field(form,field):
    if field not in LABELS:raise ValueError("This field is not supported for targeted revision.")
    structured=form.get("company_data") or {}
    schema=structured.get("schema_id")
    if schema not in (None,"adobe-v1","dell-v1"):raise ValueError("Unsupported form schema.")
    if field in EDU:
        if schema:
            value=structured.get("education",{}).get(field)
        else:
            parts,i=legacy_parts(form,field);value=line_field(parts[i])[1]
    elif field=="permanent_address":
        if schema!="dell-v1":raise ValueError("Permanent address is not a separate field on this form.")
        value=structured.get(field)
    else:value=form.get(field)
    if value is None or not str(value).strip():raise ValueError("No saved value for this field.")
    return str(value)

def revise(form,field,value):
    old=read_field(form,field)
    if not isinstance(value,str):raise ValueError("Enter a text value.")
    value=value.strip()
    limit={"institution":200,"qualification":150,"graduation_year":4,"date_of_birth":10,
           "current_address":1000,"permanent_address":1000}[field]
    if not value or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError("Enter a valid single-line value.")
    if normalized(field,value) is None:raise ValueError("Invalid field format.")
    if value==old:raise ValueError("Enter a changed value.")
    if field=="date_of_birth" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):raise ValueError("Use YYYY-MM-DD.")
    updated=copy.deepcopy(form)
    structured=updated.get("company_data") or {}
    if field in EDU and structured.get("schema_id"):
        ed=structured["education"]
        ed[field]=int(value) if field=="graduation_year" else value
        ed=Education.model_validate(ed).model_dump(mode="json")
        structured["education"]=ed
        updated["education_details"]=f"{ed['qualification']}; {ed['institution']}; Graduation year: {ed['graduation_year']}"
    elif field in EDU:
        if ";" in value or ":" in value or "=" in value:raise ValueError("Do not add new labels in a legacy field.")
        parts,i=legacy_parts(updated,field)
        prefix=re.match(r"\s*[^:=]+[:=]\s*",parts[i]).group()
        parts[i]=prefix+value
        updated["education_details"]="".join(parts)
    elif field=="permanent_address":
        if len(value)<5:raise ValueError("Address must be at least five characters.")
        structured[field]=value
    else:
        # Keep all other submitted fields unchanged.
        updated[field]=value
    CandidateForm.model_validate(updated)
    if updated.get("consent") is not True:raise ValueError("Original consent is required.")
    return updated

def options(form,results):
    found={}
    for item in results:
        result=item.get("result") or {}
        if result.get("field_comparison_version") not in ("15.0","15.1-gemini"):continue
        for row in result.get("comparisons",[]):
            field=row.get("field")
            if row.get("status")!="Text differs" or field not in LABELS:continue
            try:value=read_field(form,field)
            except ValueError:continue
            if normalized(field,value)!=normalized(field,row.get("form_value")):continue
            entry=found.setdefault(field,{"field":field,"label":LABELS[field],"saved_value":value,"documents":[]})
            if item["document_type"] not in entry["documents"]:entry["documents"].append(item["document_type"])
    return list(found.values())
