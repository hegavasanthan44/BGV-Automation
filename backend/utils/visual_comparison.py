"""Comparison of saved Gemini model-read text, never identity verification."""
from copy import deepcopy
from datetime import date
import re
from backend.utils.field_comparison import (
    assess_field, catalog_scope, count_status, normalized, plain
)
from backend.utils.name_variation import name_variation

VERSION = "15.1-gemini"
ALIASES = {
    "name":"full_name","holder_name":"full_name","name_of_holder":"full_name",
    "candidate_name":"full_name","student_name":"full_name","employee_name":"full_name",
    "dob":"date_of_birth","birth_date":"date_of_birth","passing_year":"graduation_year",
    "year_of_passing":"graduation_year","university":"institution","college":"institution",
    "degree":"qualification","company":"employer","company_name":"employer",
    "designation":"role","joining_date":"employment_start","date_of_joining":"employment_start",
    "exit_date":"employment_end","last_working_date":"employment_end",
    "address":"address_unspecified",
}
DATES = {"date_of_birth","employment_start","employment_end"}
NUMERIC_DATE = re.compile(r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})")
PRINTED_FORMAT = re.compile(r"(?<![A-Z])(?:DD[/.-]MM[/.-]YYYY|MM[/.-]DD[/.-]YYYY)(?![A-Z])")

def field_key(value):
    key = re.sub(r"[^a-z0-9]+","_",str(value).casefold()).strip("_")
    return ALIASES.get(key,key)

def extract_values(fields):
    values = {}
    for key,value in fields.items():
        if isinstance(value,str) and value.strip():
            target = field_key(key)
            if value not in values.setdefault(target,[]):
                values[target].append(value)
    return values

def date_candidates(value):
    """Return only calendrically valid possible ISO values; never guess order."""
    match = NUMERIC_DATE.fullmatch(str(value).strip())
    if not match:
        value = normalized("date_of_birth",value)
        return {"unambiguous":value} if value else {}
    a,b,y=map(int,match.groups())
    result={}
    for order,day,month in (("DMY",a,b),("MDY",b,a)):
        try:
            d=date(y,month,day)
            if 1900 <= y and d <= date.today():
                result[order]=d.isoformat()
        except ValueError:
            pass
    return result

def printed_date_order(field,values):
    """Use a format only when the document explicitly prints it, per model evidence.

    Format must be supplied separately from the raw value; never inferred from
    the saved form or a document category. All model evidence remains unverified.
    """
    formats=values.get(field+"_format",[])
    evidence=values.get(field+"_format_evidence",[])
    if len(formats)!=1 or len(evidence)!=1:
        return None
    fmt=str(formats[0]).strip().upper()
    tokens=PRINTED_FORMAT.findall(str(evidence[0]).upper())
    if not PRINTED_FORMAT.fullmatch(fmt) or tokens!=[fmt]:
        return None
    return "DMY" if fmt.startswith("DD") else "MDY"

def visual_row(field,observed,expected,quality_bad,category_bad,values):
    row=assess_field(field,observed,expected,quality_bad,category_bad,[])
    if observed:
        row["evidence_source"]="Gemini model-read text (unverified)"
    if quality_bad or category_bad:
        return row
    if field=="full_name" and row["status"]=="Text differs":
        # A similar spelling, rearranged name or initial is only a hint.
        if len(observed)==len(expected)==1:
            hint=name_variation(observed[0],expected[0])
            if hint:
                row.update(status="Extraction needs review",observation="Not comparable",
                           reason=hint+"; not an exact text match. Inspect the original and saved form.")
                return row
    if field in DATES and len(observed)==len(expected)==1 and isinstance(observed[0],str):
        ref=normalized(field,expected[0])
        options=date_candidates(observed[0])
        order=printed_date_order(field,values)
        answer=None
        if order:
            # A model-reported printed format must agree with the actual numeric value.
            answer=options.get(order)
        elif len(set(options.values()))==1:
            answer=next(iter(options.values()))
        if ref is not None and answer is not None:
            same=ref==answer
            row.update(status="Text match" if same else "Text differs",
                       observation="Same text value" if same else "Value differs",
                       reason=("Normalized date using the model-reported printed format; " if order else
                               "Normalized unambiguous date; ")+"human inspection required.")
            return row
        if ref is not None and len(set(options.values()))>1 and not order:
            matching=[k for k,v in options.items() if v==ref]
            hint=("Possible text match if "+("DD/MM/YYYY" if matching[0]=="DMY" else "MM/DD/YYYY")+
                  " is confirmed. " if matching else "")
            row.update(status="Unclear format",observation="Not comparable",
                       reason=hint+"Numeric date order is ambiguous; do not infer it from the saved form.")
            return row
        # Preserve normal field comparison behavior for non-numeric statuses
        # such as a present/ongoing employment end date.
        if NUMERIC_DATE.fullmatch(observed[0].strip()) and order and answer is None:
            row.update(status="Unclear format",observation="Not comparable",
                       reason="The indicated printed format conflicts with the extracted date. Inspect source.")
            return row
    if row["status"] in ("Text match","Text differs") and observed:
        row["reason"]="Normalized comparison of Gemini-read text and saved form; human inspection required."
    return row

def apply_saved_visual_comparison(result,declared,form):
    """Recompare the saved model output; does not access files, network or consent."""
    result=deepcopy(result)
    data=result.get("multimodal_analysis") or {}
    fields=data.get("fields") or {}
    if not isinstance(fields,dict):fields={}
    values=extract_values(fields)
    # Require successful extraction, good readability and no reported uncertainty.
    category_bad=result.get("type_observation")!="Same label"
    quality_bad=not (result.get("analysis_status")=="completed"
                    and data.get("type_confidence")=="high"
                    and data.get("readability")=="good"
                    and values
                    and not (data.get("missing_fields") or data.get("observations")
                             or data.get("risk_indicators") or data.get("page_note")))
    profile,scope,expected=catalog_scope(declared,form,values)
    rows=[visual_row(f,values.get(f,[]),expected.get(f,[]),quality_bad,category_bad,values)
          for f in scope]
    result.update(comparisons=rows,field_comparison_version=VERSION,field_comparison_profile=profile,
        field_status_counts=count_status(rows),
        field_observations=[{"field":f,"values":values[f],"observation":"Gemini model-read text (unverified)"}
                            for f in scope if f in values])
    quality=dict(result.get("extraction_quality") or {})
    quality.update(version="gemini-visual-2",observation=(
        "Analysis unavailable / inspect" if result.get("analysis_status")!="completed" else
        "Gemini visual review / inspect" if quality_bad else "Gemini text available / inspect"),
        partial=quality_bad,model_readability=data.get("readability"))
    result["extraction_quality"]=quality
    return result
