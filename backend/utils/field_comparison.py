"""Evidence-bound text comparison for the local fictional BGV prototype.

No identity/authenticity, eligibility, employment, or clearance decisions.
The document never determines which candidate record or employment slot is used.
"""
from datetime import date, datetime
import re
import unicodedata

VERSION = "15.0"
MAX_VALUE = 1000
# Whole explicitly labelled lines only. No fuzzy guessing or generic address binding.
ALIASES = {
    "full_name": ("full name","candidate name","name","name of candidate","name of student","student name","name of holder","holder name","employee name","name of employee"),
    "date_of_birth": ("date of birth","dob","d.o.b.","d.o.b","birth date"),
    "qualification": ("degree","qualification","educational qualification","degree awarded","course"),
    "institution": ("institution","university","college","university name","institution name","name of institution","name of university","name of college"),
    "graduation_year": ("graduation year","year of graduation","passing year","year of passing","year of completion"),
    "employer": ("employer","employer name","company name","previous employer"),
    "role": ("designation","job title","role","position","previous designation"),
    "employment_start": ("employment start date","joining date","date of joining","start date","previous employment start date"),
    "employment_end": ("employment end date","last working date","relieving date","end date","previous employment end date"),
    "current_address": ("current address","present address"),
    "permanent_address": ("permanent address",),
    "address_unspecified": ("address",),
}
LABELS = {alias:field for field,aliases in ALIASES.items() for alias in aliases}
EDUCATION = ("qualification","institution","graduation_year")
EMPLOYMENT = ("employer","role","employment_start","employment_end")
EDUCATION_LABELS = {"Graduation Certificate","Post-Graduation Certificate",
                    "Highest Educational Qualification Certificate","Bachelor's Qualification Certificate"}
PWC_JOB_LABELS = {"Previous Employment Offer Letter","Experience / Relieving Letter",
                  "Last 3 Months Payslips","Appointment Letter","Form 16","Bank Statement"}
SLOT_RE = re.compile(r"Employment ([1-4]) - (Offer Letter|Payslips|Service Letter)$")
STATUSES = ("Text match","Text differs","Missing in document","No saved reference",
            "Conflicting document values","Conflicting form values","Unclear format",
            "Extraction needs review","Category needs review","Ambiguous address")

def plain(value):
    return " ".join(unicodedata.normalize("NFC",str(value)).casefold().split())

def normalized(field,value):
    if value is None or isinstance(value,(dict,list,bool)):return None
    value=str(value).strip()
    if not value or len(value)>MAX_VALUE or plain(value) in ("n/a","na","unknown","unreadable","not available","not applicable","-"):
        return None
    if field in ("date_of_birth","employment_start","employment_end"):
        if field=="employment_end" and plain(value) in ("present","current","ongoing"):
            return "present"
        # Ambiguous numeric dates such as 04/05/2022 are not guessed.
        m=re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})",value)
        if m and int(m[1])<=12 and int(m[2])<=12 and m[1].lstrip("0")!=m[2].lstrip("0"):
            return None
        for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y","%d.%m.%Y","%d %B %Y","%d %b %Y"):
            try:
                parsed=datetime.strptime(value,fmt).date()
                if parsed.year<1900 or parsed>date.today():return None
                return parsed.isoformat()
            except ValueError:pass
        return None
    if field=="graduation_year":
        if not re.fullmatch(r"\d{4}",value) or not 1900<=int(value)<=date.today().year:return None
        return value
    # Strict text normalization; no fuzzy-name, address, employer, or degree equivalence.
    return plain(value)

def line_field(line):
    """Return a known field and full literal value, or None; never truncate."""
    m=re.fullmatch(r"\s*([^:=]{1,70})\s*[:=]\s*(.*?)\s*",line)
    if not m:return None
    field=LABELS.get(plain(m[1]))
    value=m[2].strip()
    if not field or not value or len(value)>MAX_VALUE:return None
    return field,value

def extract_fields(text):
    values={}
    for line in str(text).splitlines():
        parsed=line_field(line)
        if parsed:
            field,value=parsed
            bucket=values.setdefault(field,[])
            if value not in bucket and len(bucket)<8:bucket.append(value)
    return values

def extract_document_fields(text):
    """Explicit labels with colon, whitespace or value on the next line.
    Do not use this relaxed parser for legacy saved form references."""
    aliases=sorted(LABELS,key=len,reverse=True)
    # PDF tables sometimes place several labelled cells on one extracted line.
    separator=r"(?:[ \t]{2,}|\s*\|\s*)(?=(?:"+ "|".join(map(re.escape,aliases))+r")\s*[:=])"
    lines=[part.strip() for line in str(text).splitlines() for part in re.split(separator,line,flags=re.I) if part.strip()]
    values=extract_fields("\n".join(lines))
    def add(field,value):
        value=value.strip()
        if not value or len(value)>MAX_VALUE:return
        # Do not consume another label or heading as a field value.
        if plain(value).rstrip(":=") in LABELS or re.match(r"(?i)^(?:of (?:father|mother|guardian|husband|wife)|father|mother|guardian|gender|sex|signature|government of india|income tax department)\b",value):return
        if field=="full_name" and (re.search(r"[:=\d]",value) or re.search(r"(?i)\b(?:father|mother|guardian|husband|wife|birth|department|authority|signature)\b",value)):
            return
        if field in ("date_of_birth","graduation_year","employment_start","employment_end") and normalized(field,value) is None:
            # Preserve labelled ambiguous dates for inspection, not arbitrary prose.
            if not re.search(r"\d",value):return
        bucket=values.setdefault(field,[])
        if value not in bucket and len(bucket)<8:bucket.append(value)
    for i,line in enumerate(lines):
        if line_field(line):continue
        for alias in aliases:
            if plain(line).rstrip(":=").strip()==alias:
                if i+1<len(lines) and not line_field(lines[i+1]):
                    add(LABELS[alias],lines[i+1])
                break
            match=re.match(r"^"+re.escape(alias)+r"(?:\s+|\s*[:=]\s*)(.+)$",line,re.I)
            if match:
                # An issuer heading such as "University of ..." is not a labelled value.
                if alias in ("university","college","degree","course","institution") and not re.match(r"^"+re.escape(alias)+r"\s*[:=]",line,re.I):
                    break
                add(LABELS[alias],match[1])
                break
    return values


def validated_gemini_fields(text, items):
    """Model must cite the exact full labelled line and exact literal value.
    It cannot supply form values, status, or guessed/unlabelled values.
    """
    lines={line.strip() for line in text.splitlines()}
    verified={}
    for item in list(items or [])[:32]:
        if hasattr(item,"model_dump"):item=item.model_dump()
        if not isinstance(item,dict):continue
        field,value,quote=item.get("field"),item.get("value"),item.get("quote")
        if not all(isinstance(x,str) for x in (field,value,quote)):continue
        if quote not in lines or line_field(quote)!=(field,value):continue
        if len(value)<=MAX_VALUE:
            bucket=verified.setdefault(field,[])
            if value not in bucket and len(bucket)<8:bucket.append(value)
    return verified

def catalog_scope(declared, form, actual):
    structured=form.get("company_data") or {}
    schema=structured.get("schema_id")
    profile="Adobe" if schema=="adobe-v1" else "Dell" if schema=="dell-v1" else "PwC / legacy"
    expected={"full_name":[form.get("full_name")],"date_of_birth":[form.get("date_of_birth")],
              "current_address":[form.get("current_address")]}
    if schema=="dell-v1":expected["permanent_address"]=[structured.get("permanent_address")]
    edu=structured.get("education") or {}
    # Legacy education text only supports explicitly labelled fields.
    legacy=extract_fields(str(form.get("education_details") or "").replace(";","\n"))
    for field in EDUCATION:
        expected[field]=[edu.get(field)] if schema in ("adobe-v1","dell-v1") else legacy.get(field,[])
    if declared in ("Aadhaar Card","Passport"):
        scope=["full_name","date_of_birth"]
        # Only typed addresses are comparable; generic addresses are ambiguous.
        scope += [field for field in ("current_address","permanent_address","address_unspecified") if actual.get(field)]
    elif declared=="PAN Card":scope=["full_name","date_of_birth"]
    elif declared in EDUCATION_LABELS:
        scope=["full_name",*EDUCATION]
        if declared=="Post-Graduation Certificate" and profile=="PwC / legacy":
            # Graduation and post-graduation are distinct; no unsafe generic binding.
            for field in EDUCATION:expected[field]=[]
    elif (slot:=SLOT_RE.fullmatch(declared)) and schema=="adobe-v1":
        idx=int(slot[1])-1
        jobs=structured.get("jobs") or []
        job=jobs[idx] if idx<len(jobs) else {}
        expected.update(employer=[job.get("employer")],role=[job.get("role")],
                        employment_start=[job.get("start")],
                        employment_end=[job.get("end") or ("Present" if job.get("start") else None)])
        scope=["full_name","employer","role"]
        if slot[2] in ("Offer Letter","Service Letter"):scope.append("employment_start")
        if slot[2]=="Service Letter" or actual.get("employment_end"):scope.append("employment_end")
    elif declared in PWC_JOB_LABELS and profile=="PwC / legacy":
        scope=["full_name"]
        # Only an explicitly declared *previous* employer is compared on unambiguous previous job labels.
        if declared in ("Previous Employment Offer Letter","Experience / Relieving Letter"):
            previous={}
            for line in str(form.get("employment_details") or "").replace(";","\n").splitlines():
                if plain(line).startswith("previous "):
                    parsed=line_field(line)
                    if parsed and parsed[0] in EMPLOYMENT:
                        previous.setdefault(parsed[0],[]).append(parsed[1])
            if previous.get("employer") and all(len(vals)==1 for vals in previous.values()):
                expected.update(previous)
            scope.extend(("employer","role","employment_start"))
            if declared=="Experience / Relieving Letter" or actual.get("employment_end"):scope.append("employment_end")
    elif declared=="BGV Form":
        scope=["full_name","date_of_birth","current_address"]
        if actual.get("permanent_address"):scope.append("permanent_address")
        if any(actual.get(k) for k in EDUCATION):scope.extend(EDUCATION)
    else:
        # COI does not assert identity from arbitrary screenshot text; other known
        # document categories can only report explicit name observations.
        scope=[] if declared=="COI Screenshot" else ["full_name"]
    return profile,list(dict.fromkeys(scope)),expected

def collect_values(field, values):
    raw=[str(v).strip() for v in values if v is not None and str(v).strip()]
    distinct={}
    invalid=False
    for value in raw:
        key=normalized(field,value)
        if key is None:
            invalid=True
            distinct.setdefault(("invalid",plain(value)),value)
        else:distinct.setdefault(("valid",key),value)
    return list(distinct.values()),invalid

def assess_field(field, observed, expected, quality_bad, category_bad, confirmed):
    doc,doc_invalid=collect_values(field,observed)
    ref,ref_invalid=collect_values(field,expected)
    if category_bad:status="Category needs review";reason="Resolve the document category before comparing fields."
    elif quality_bad:status="Extraction needs review";reason="Partial, unclear or unavailable extraction may omit or distort text."
    elif field=="address_unspecified":status="Ambiguous address";reason="Document does not identify the address as current or permanent."
    elif len(doc)>1:status="Conflicting document values";reason="Multiple distinct labelled values; inspect source."
    elif len(ref)>1:status="Conflicting form values";reason="Multiple distinct saved reference values; inspect form."
    elif not ref:status="No saved reference";reason="No applicable unambiguous saved form value."
    elif not doc:status="Missing in document";reason="No explicit labelled value extracted; this is not proof of an absent document field."
    elif doc_invalid or ref_invalid:status="Unclear format";reason="Unsupported, ambiguous or unreadable value format."
    else:
        same=normalized(field,doc[0])==normalized(field,ref[0])
        status="Text match" if same else "Text differs"
        reason="Conservative normalization; human review required."
    legacy="Same text value" if status=="Text match" else "Value differs" if status=="Text differs" else "Not comparable"
    return {"field":field,"form_value":" | ".join(ref),"document_value":" | ".join(doc),
            "observation":legacy,"status":status,"reason":reason,
            "evidence_source":"Local label + Gemini cited same value" if len(doc)==1 and doc[0] in confirmed else "Local labelled text" if doc else "None"}

def compare_review(result,extracted,form):
    """Apply to newly analyzed records only. Keep legacy observation keys compatible."""
    from backend.utils.document_layout import layout_candidates
    from backend.utils import local_document_ai
    actual=extract_document_fields(extracted.text)
    tentative={}
    # Only use contextual layout hints if category is independently identified.
    category=result.get("suggested_type") if result.get("type_observation")=="Same label" else None
    for field,values in layout_candidates(extracted.text,category).items():
        if not actual.get(field):
            actual[field]=values
            tentative[field]="Local document layout suggestion"
    visual=result.pop("_visual_suggestions",{})
    for field,values in visual.items():
        if not values:
            continue
        local_values=actual.get(field,[])
        if not local_values:
            actual[field]=list(dict.fromkeys(values))
            tentative[field]="Gemini visual suggestion (unverified)"
        elif any(normalized(field,v) is None or normalized(field,v) not in
                 {normalized(field,x) for x in local_values} for v in values):
            actual[field]=list(dict.fromkeys([*local_values,*values]))
            tentative[field]="Local and Gemini visual values differ; inspect original"
    profile,scope,expected=catalog_scope(result["declared_type"],form,actual)
    cloud=result.pop("_original_gemini_evidence",{})
    if isinstance(cloud,dict):
        for f,vals in cloud.items():
            if f in scope and not actual.get(f) and isinstance(vals,list):
                verified=[v for v in vals if isinstance(v,str) and v in extracted.text and "omitted" not in v.casefold()]
                if verified:
                    actual[f]=verified
                    tentative[f]="Gemini cited text suggestion"
    missing=[f for f in scope if not actual.get(f)]
    if missing and extracted.text and local_document_ai.enabled():
        try:
            suggestions=local_document_ai.suggest(extracted.text,missing)
            for field,values in suggestions.items():
                if field in missing and values:
                    actual[field]=values
                    tentative[field]="Local AI cited text"
            if suggestions:
                result["provider"]=(result.get("provider","Local rules")+" + local AI")
                result["notes"]=result.get("notes",[])+["Local AI supplied literal field suggestions; inspect original layout."]
        except Exception:
            result["notes"]=result.get("notes",[])+["Local AI unavailable; local extraction retained."]
    result["layout_extraction_version"]="1.0"
    model={}  # empty unless existing guarded call supplied evidence
    raw_model=result.pop("_phase15_gemini_evidence",{})
    if isinstance(raw_model,dict):
        model={k:[v for v in vals if v in actual.get(k,[])]
               for k,vals in raw_model.items() if isinstance(vals,list)}
    profile,scope,expected=catalog_scope(result["declared_type"],form,actual)
    quality=extracted.quality
    quality_bad=not extracted.text or quality.get("partial",True) or quality.get("observation","").startswith(("OCR caution","No readable"))
    category_bad=result.get("type_observation")!="Same label"
    visual_details=result.get("multimodal_analysis") or {}
    if visual_details:
        # Keep model-only classifications tentative; disputed or incomplete visual evidence
        # must not accidentally lead to a green first-look status.
        category_bad=category_bad or visual_details.get("uploaded_category_mismatch") is not False
        quality_bad=quality_bad or visual_details.get("readability")!="good" or bool(
            visual_details.get("missing_fields") or visual_details.get("risk_indicators") or
            visual_details.get("observations") or visual_details.get("page_note"))
    rows=[assess_field(f,actual.get(f,[]),expected.get(f,[]),quality_bad,category_bad,model.get(f,[])) for f in scope]
    for row in rows:
        field=row["field"]
        if field in tentative:
            row["evidence_source"]=tentative[field]
            if not category_bad:
                row["status"]="Extraction needs review"
                row["reason"]="Contextual text suggestion; confirm the field belongs to the document holder."
                # Keep tentative suggestions orange, but make disagreement visible.
                doc_vals=actual.get(field,[])
                ref_vals=expected.get(field,[])
                if len(doc_vals)==1 and len(ref_vals)==1:
                    a,b=normalized(field,doc_vals[0]),normalized(field,ref_vals[0])
                    if a is not None and b is not None:
                        row["reason"]+= " Suggested text agrees with the saved form." if a==b else " Suggested text differs from the saved form."
                row["observation"]="Not comparable"
        if field=="full_name" and len(actual.get(field,[]))==1 and len(expected.get(field,[]))==1:
            from backend.utils.name_variation import name_variation
            hint=name_variation(actual[field][0],expected[field][0])
            if hint:
                row["reason"]+=" "+hint+"; inspect original."
                if row["status"]=="Text differs":
                    row["status"]="Extraction needs review"
                    row["observation"]="Not comparable"
    result["comparisons"]=rows
    if "field_observations" in result:
        # Keep the OCR details panel in sync with the current document parser.
        # Existing field scope only; no raw OCR dump, no sensitive identifier extraction.
        diagnostics=[]
        for field in dict.fromkeys(["full_name","date_of_birth","graduation_year","qualification","institution",*scope]):
            values=actual.get(field,[])
            observation=("Multiple values / inspect" if len(values)>1 else
                         tentative.get(field,"Literal text observed") if values else "Not extracted")
            diagnostics.append({"field":field,"values":values,"observation":observation})
        result["field_observations"]=diagnostics
    result["field_comparison_version"]=VERSION
    result["field_comparison_profile"]=profile
    result["field_status_counts"]=count_status(rows)
    result["notes"]=list(dict.fromkeys([*result.get("notes",[]),
        "Field comparison is limited to literal text in the applicable document category; human inspection is required."]))
    return result

def count_status(rows):
    return {status:sum(row.get("status")==status for row in rows) for status in STATUSES}

def field_report_summary(documents):
    """No values in workflow report; details remain in authorized review records."""
    counts={status:0 for status in STATUSES}
    known=0
    for doc in documents:
        values=doc.get("field_status_counts")
        if not isinstance(values,dict):continue
        known+=1
        for k in counts:counts[k]+=values.get(k,0)
    if not known:return {}
    return {"field_comparison_summary":{"documents_with_phase15":known,
        "documents_without_phase15":len(documents)-known,"counts":counts}}
