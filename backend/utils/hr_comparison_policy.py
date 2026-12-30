"""Reviewed text interpretations only. No AI overwrite, identity or hiring decision."""
import hashlib
import json
import re
from backend.utils.field_comparison import normalized
from backend.utils.visual_comparison import date_candidates, NUMERIC_DATE

SUPPORTED = ("full_name","date_of_birth")
LABELS = {"full_name":"Full name","date_of_birth":"Date of birth"}
DECISIONS = {
    "initial_expansion":"Confirm initial expansion",
    "date_dmy":"Confirm DD/MM/YYYY",
    "date_mdy":"Confirm MM/DD/YYYY",
    "difference":"Record observed text difference",
    "unclear":"Leave unresolved / needs clarification",
}

def evidence_key(case_id, document_id, sha256, form, result, reviewed_at):
    """Bind notes to the exact original document, form and saved AI review."""
    data=[case_id,document_id,sha256,form,result,str(reviewed_at)]
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def initial_variant(a,b):
    # Same token order; at least one shared full token and an actual expansion.
    # Never resolve arbitrary spelling differences or just two matching initials.
    if any(c.isdigit() for c in str(a)+str(b)):
        return False
    x=re.findall(r"[^\W\d_]+",str(a).casefold())
    y=re.findall(r"[^\W\d_]+",str(b).casefold())
    if len(x)!=len(y) or not x:
        return False
    shared=False; expanded=False
    for u,v in zip(x,y):
        if u==v:
            shared |= len(u)>2
        elif min(len(u),len(v))==1 and u[0]==v[0]:
            expanded=True
        else:
            return False
    return shared and expanded

def supported_fields(result,form):
    """Only offer controlled choices for reliable, current, name/date observations."""
    if not isinstance(result,dict):
        return []
    data=result.get("multimodal_analysis") or {}
    if not (result.get("provider")=="Gemini multimodal"
            and result.get("analysis_status")=="completed"
            and result.get("field_comparison_version")=="15.1-gemini"
            and result.get("type_observation")=="Same label"
            and data.get("type_confidence")=="high"
            and data.get("readability")=="good"
            and (result.get("extraction_quality") or {}).get("partial") is False):
        return []
    rows=[r for r in result.get("comparisons",[]) if isinstance(r,dict)]
    options=[]
    for field in SUPPORTED:
        found=[r for r in rows if r.get("field")==field]
        if len(found)!=1:
            continue
        r=found[0]
        a=r.get("form_value");b=r.get("document_value")
        if not isinstance(a,str) or not isinstance(b,str) or not a.strip() or not b.strip():
            continue
        if "|" in a or "|" in b:
            continue
        # The saved comparison must still use the current reference form.
        # Do not attach fresh HR findings to a stale AI comparison.
        ref=normalized(field,form.get(field))
        if ref is None or normalized(field,a)!=ref:
            continue
        status=r.get("status")
        choices=[]
        if field=="full_name":
            if status=="Extraction needs review" and initial_variant(a,b):
                choices=["initial_expansion","difference","unclear"]
            elif status=="Text differs":
                choices=["difference","unclear"]
        elif field=="date_of_birth":
            if status=="Unclear format" and NUMERIC_DATE.fullmatch(b.strip()):
                dates=date_candidates(b)
                choices=[choice for choice,order in (("date_dmy","DMY"),("date_mdy","MDY")) if order in dates]
                if choices: choices.append("unclear")
            elif status=="Text differs":
                choices=["difference","unclear"]
        if choices:
            options.append({"field":field,"label":LABELS[field],
                "form_value":a,"document_value":b,"ai_observation":status,
                "ai_reason":str(r.get("reason") or ""),
                "choices":[{"id":c,"label":DECISIONS[c]} for c in choices]})
    return options

def interpret(option,decision):
    if decision not in {x["id"] for x in option.get("choices",[])}:
        raise ValueError("This review choice is not available for the saved comparison.")
    if decision=="initial_expansion":
        if option["field"]!="full_name" or not initial_variant(option["form_value"],option["document_value"]):
            raise ValueError("The two names are not an eligible initial variation.")
        return "HR-reviewed name variation consistent"
    if decision in ("date_dmy","date_mdy"):
        if option["field"]!="date_of_birth":
            raise ValueError("Date format can only be applied to a date field.")
        order="DMY" if decision=="date_dmy" else "MDY"
        actual=date_candidates(option["document_value"]).get(order)
        reference=normalized("date_of_birth",option["form_value"])
        if not actual or not reference:
            raise ValueError("The selected date format is not valid for this field.")
        return "HR-reviewed text match" if actual==reference else "HR-reviewed text differs"
    if decision=="difference":
        return "HR-reviewed text differs"
    return "HR review unresolved"

def clean_comment(comment):
    if not isinstance(comment,str):
        raise ValueError("Enter a brief evidence-based reviewer comment.")
    value=comment.strip()
    if not 5<=len(value)<=1000 or any(ord(c)<32 and c not in "\n\t\r" for c in value):
        raise ValueError("Reviewer comment must contain 5–1000 characters.")
    return value
