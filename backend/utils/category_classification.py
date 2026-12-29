"""Versioned category observations. Category match is not proof of authenticity."""
import re

CATEGORY_CLASSIFIER_VERSION="11.2"
CATEGORY_COUNTERS=("category_match_count","category_mismatch_count",
                   "category_unknown_count","category_exception_count","field_difference_count")

def normalize(value):
    return " ".join(str(value).casefold().split())

def catalog_type(text,catalog,preferred=()):
    """Recognize literal document labels across the full BGV vocabulary.
    Standalone labels take priority; ambiguous independent labels remain Unknown.
    A shorter label inside a longer label is not a second category.
    """
    if not text:return "Unknown"
    labels=list(dict.fromkeys(x for x in catalog if x and normalize(x)!="unknown"))
    by_norm={normalize(x):x for x in labels}
    exact={by_norm[normalize(line)] for line in str(text).splitlines() if normalize(line) in by_norm}
    if len(exact)==1:return next(iter(exact))
    if len(exact)>1:return "Unknown"
    normalized=normalize(text)
    spans=[]
    for label in sorted(labels,key=lambda x:len(normalize(x)),reverse=True):
        for match in re.finditer(r"(?<!\w)"+re.escape(normalize(label))+r"(?!\w)",normalized):
            start,end=match.span()
            if any(start>=a and end<=b for a,b,_ in spans):
                continue
            spans.append((start,end,label))
    found={label for _,_,label in spans}
    if found:
        return next(iter(found)) if len(found)==1 else "Unknown"
    from backend.utils.document_layout import layout_category
    return layout_category(text,labels,preferred)

def category_state(row):
    suggested=row.get("suggested_type")
    if not suggested or normalize(suggested) in ("unknown","not analyzed","none"):
        return "Unknown"
    declared=row.get("declared_type")
    if row.get("label_differs") or (declared and normalize(declared)!=normalize(suggested)):
        return "Mismatch"
    return "Match"

def category_counts(rows):
    states=[category_state(row) for row in rows]
    mismatch=states.count("Mismatch")
    unknown=states.count("Unknown")
    return {"category_match_count":states.count("Match"),
            "category_mismatch_count":mismatch,
            "category_unknown_count":unknown,
            "category_exception_count":mismatch+unknown,
            "field_difference_count":sum(bool(r.get("differing_fields")) for r in rows)}

def current_review(result):
    return bool(result and result.get("category_classifier_version")==CATEGORY_CLASSIFIER_VERSION)

def optional_manifest_counts(report):
    """Only add keys actually stored in newer workflow reports.
    Earlier manifest contents/fingerprints must remain unchanged.
    """
    return {key:report[key] for key in CATEGORY_COUNTERS if key in report}
