"""Structured fictional collection, not verification. Pure validation and checklist helpers."""
import copy
import re
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

SCHEMAS = {"adobe-standard-v2": "adobe-v1", "dell-standard-v2": "dell-v1"}
EVIDENCE_KINDS = ("Offer Letter", "Payslips", "Service Letter")
SLOT = re.compile(r"Employment [1-4] - (Offer Letter|Payslips|Service Letter)$")
DELL_CERT = "Bachelor's Qualification Certificate"
CATEGORY_ALIASES = {"Previous Employment Offer Letter": "Offer Letter",
                    "Last 3 Months Payslips": "Payslips",
                    "Experience / Relieving Letter": "Service Letter"}

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Education(StrictModel):
    qualification: str = Field(min_length=2,max_length=150)
    institution: str = Field(min_length=2,max_length=200)
    graduation_year: int = Field(ge=1900,le=2100)
    @model_validator(mode="after")
    def valid_year(self):
        if self.graduation_year > date.today().year:
            raise ValueError("Graduation year cannot be in the future.")
        return self

class AdobeJob(StrictModel):
    employer: str = Field(min_length=2,max_length=200)
    role: str = Field(min_length=2,max_length=150)
    start: date
    end: date | None = None
    reference_email: str = Field(min_length=3,max_length=254)
    @field_validator("reference_email")
    @classmethod
    def email_format(cls,value):
        # Syntax only. No network or proof of employer domain ownership.
        if not re.fullmatch(r"[^\s@]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",value):
            raise ValueError("Enter a reference email in name@domain format.")
        return value
    @model_validator(mode="after")
    def dates(self):
        if self.start > date.today() or (self.end is not None and not self.start <= self.end <= date.today()):
            raise ValueError("Employment dates must be chronological and not in the future.")
        return self

class AdobeForm(StrictModel):
    schema_id: Literal["adobe-v1"]
    education: Education
    no_previous_employment: bool
    jobs: list[AdobeJob] = Field(max_length=4)
    history_confirmed: Literal[True]
    @model_validator(mode="after")
    def history(self):
        if self.no_previous_employment != (not self.jobs):
            raise ValueError("Declare no employment OR enter up to four most recent employments.")
        if any(a.start < b.start for a,b in zip(self.jobs,self.jobs[1:])):
            raise ValueError("Enter jobs from most recent start date to oldest.")
        return self

def month_index(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",value):
        raise ValueError("Use YYYY-MM for employment timeline months.")
    year,month=map(int,value.split("-"))
    if year < 1900: raise ValueError("Invalid year.")
    return year*12+month-1

def month_label(index):
    year,month=divmod(index,12)
    return f"{year:04d}-{month+1:02d}"

def five_year_window(today=None):
    today=today or date.today()
    end=today.year*12+today.month-1
    return end-59,end

class DellPeriod(StrictModel):
    kind: Literal["Employment","Not employed"]
    start_month: str
    end_month: str
    employer: str = Field(default="",max_length=200)
    role: str = Field(default="",max_length=150)
    note: str = Field(default="",max_length=300)
    @model_validator(mode="after")
    def period(self):
        if month_index(self.start_month)>month_index(self.end_month):
            raise ValueError("Timeline start must be before or equal to end.")
        if self.kind=="Employment" and (not self.employer or not self.role):
            raise ValueError("Employment periods need employer and role.")
        if self.kind=="Not employed" and (self.employer or self.role):
            raise ValueError("Do not enter employer or role for a non-employment period.")
        return self

class DellForm(StrictModel):
    schema_id: Literal["dell-v1"]
    permanent_address: str = Field(min_length=5,max_length=1000)
    education: Education
    periods: list[DellPeriod] = Field(min_length=1,max_length=30)
    history_confirmed: Literal[True]

def validate_collection(schema, raw, today=None):
    """Reject missing structured form and schema mismatch. Return JSON-safe normalized form."""
    if schema is None:
        if raw is not None: raise ValueError("Structured form is not configured for this case.")
        return None
    try:
        if schema=="adobe-v1":
            return AdobeForm.model_validate(raw).model_dump(mode="json")
        if schema!="dell-v1":
            raise ValueError("Unsupported company form schema.")
        parsed=DellForm.model_validate(raw)
    except ValidationError as exc:
        errors = [".".join(map(str,e["loc"]))+": "+e["msg"] for e in exc.errors(include_input=False,include_context=False,include_url=False)]
        raise ValueError("; ".join(errors)) from None
    first,last=five_year_window(today)
    covered=set()
    for period in parsed.periods:
        start,end=month_index(period.start_month),month_index(period.end_month)
        if start<first or end>last:
            raise ValueError(f"Timeline must be within {month_label(first)} to {month_label(last)}.")
        covered.update(range(start,end+1))
    missing=set(range(first,last+1))-covered
    if missing:
        raise ValueError("Timeline has uncovered months; include non-employment periods. First missing: "+month_label(min(missing)))
    # Simultaneous jobs are allowed, but non-employment may not overlap employment.
    worked=set(); gaps=set()
    for p in parsed.periods:
        (worked if p.kind=="Employment" else gaps).update(range(month_index(p.start_month),month_index(p.end_month)+1))
    if worked & gaps:
        raise ValueError("Non-employment periods cannot overlap employment.")
    return parsed.model_dump(mode="json")

def derive_checklist(base,schema,data):
    result=copy.deepcopy(base)
    if schema=="adobe-v1" and data is not None:
        for idx,_ in enumerate(data["jobs"],1):
            result["mandatory"].extend(f"Employment {idx} - {kind}" for kind in EVIDENCE_KINDS)
    return result

def guard_existing_documents(old,new,uploaded,checklist):
    """Do not silently orphan or reassign previously uploaded employment files."""
    allowed={v for values in checklist.values() for v in values}
    if any(label not in allowed for label in uploaded):
        raise ValueError("Remove obsolete uploaded employment evidence before changing the form.")
    if new and new.get("schema_id")=="adobe-v1":
        for label in uploaded:
            if SLOT.fullmatch(label):
                idx=int(label.split()[1])-1
                old_jobs=(old or {}).get("jobs",[])
                if idx>=len(old_jobs) or old_jobs[idx]!=new["jobs"][idx]:
                    raise ValueError("Remove the affected employment evidence before changing that employment record.")

def classification_catalog(labels):
    """Use evidence kind for repeated slots; association to employer still needs review."""
    return list(dict.fromkeys([*(SLOT.fullmatch(x).group(1) if SLOT.fullmatch(x) else x for x in labels), *EVIDENCE_KINDS, DELL_CERT, "COI Screenshot","Highest Educational Qualification Certificate"]))

def slot_observation(declared,detected):
    match=SLOT.fullmatch(declared)
    if match and CATEGORY_ALIASES.get(detected,detected)==match.group(1):
        return declared
    return detected
