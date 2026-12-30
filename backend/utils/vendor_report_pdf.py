"""Unsigned BGV report generated only from the approved inventory and human vendor entries."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from functools import lru_cache
import os
import re
import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from backend.utils.closure_policy import all_passed
from backend.utils.vendor_handoff import fingerprint

IST = timezone(timedelta(hours=5, minutes=30), "IST")

def text(value):
    """Represent literal text safely; preserve line breaks, strip nonprinting controls."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(value or "")).strip().replace("\r","")

def report_snapshot(manifest, items, *, package_fingerprint, company, candidate_name, generated_at, original):
    """Use no live AI requests and no candidate fields other than the authorized name."""
    if not isinstance(manifest, dict) or fingerprint(manifest) != package_fingerprint:
        raise ValueError("Approved package fingerprint has changed.")
    if bool(manifest.get("sharing_mode") == "authorized_original") != bool(original):
        raise ValueError("Report mode does not match the approved package.")
    if not all_passed(items):
        raise ValueError("Complete all document and verification items with recorded results and remarks first.")
    expected = {}
    for d in manifest.get("documents", []):
        key = "doc:" + str(d["document_id"])
        if key in expected: raise ValueError("Duplicate approved document.")
        expected[key] = ("Document", d["document_type"] + " — " + d["filename"])
    for check in manifest.get("checks", []):
        key = "check:" + check
        if key in expected: raise ValueError("Duplicate approved check.")
        expected[key] = ("Verification check", check)
    if len(items) != len(expected) or {i["id"] for i in items} != set(expected):
        raise ValueError("Vendor checklist does not match the approved inventory.")
    records = []
    for i in items:
        if (i["kind"], i["label"]) != expected[i["id"]]:
            raise ValueError("Vendor checklist labels changed.")
        records.append({"id":i["id"],"kind":i["kind"],"label":i["label"],
                        "state":i["state"],"comment":i["comment"]})
    obs = manifest.get("observations") or {}
    ref = manifest.get("reference_form" if original else "fictional_candidate_form") or {}
    name = ref.get("full_name") or ("" if original else candidate_name)
    conditional = obs.get("conditional_for_human_review") or []
    if not isinstance(conditional, list):
        raise ValueError("Invalid conditional requirement list.")
    snapshot = {
        "case_id":manifest["case_id"], "company":company, "bgv_type":manifest["bgv_type"],
        "vendor":manifest["vendor"], "candidate_name":name or "Not recorded in approved reference",
        "generated_at":generated_at.astimezone(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "original":bool(original),"package_fingerprint":package_fingerprint,"items":records,
        "result_fingerprint":fingerprint({"package":package_fingerprint,"items":records}),
        "conditional":conditional,"reported_differences":obs.get("difference_count"),
        "category_exceptions":obs.get("category_exception_count"),
        "inspection_count":obs.get("inspection_count")
    }
    return snapshot

@lru_cache(maxsize=16)
def register_font(path):
    """Register local, not bundled third-party, TrueType font for readable Unicode."""
    name = "BGVVendor" + sha256(str(path).encode()).hexdigest()[:16]
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return name

def choose_font(snapshot):
    # Use installed fonts first for non-Latin names. No network or font downloads.
    packaged=Path(reportlab.__file__).parent/"fonts"
    win=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    candidates=[Path(os.environ["BGV_VENDOR_REPORT_FONT"])] if os.getenv("BGV_VENDOR_REPORT_FONT") else []
    candidates += [packaged/"Vera.ttf", win/"Nirmala.ttf",win/"NirmalaB.ttf",win/"arial.ttf",
                   Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                   Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf"),
                   Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf")]
    values=[snapshot[key] for key in ("case_id","company","bgv_type","vendor","candidate_name","generated_at")]
    values += snapshot["conditional"]
    values += [i[key] for i in snapshot["items"] for key in ("label","state","comment")]
    required={ord(c) for s in values for c in text(s) if not c.isspace()}
    for path in candidates:
        if not path.is_file():continue
        try:
            name=register_font(str(path.resolve()))
            cmap=pdfmetrics.getFont(name).face.charToGlyph
            if all(c in cmap and cmap[c] for c in required):
                return name
        except Exception:
            continue
    raise ValueError("Installed PDF fonts cannot display some report text. Install a suitable Unicode TrueType font and set BGV_VENDOR_REPORT_FONT if needed.")

def render_pdf(snapshot):
    """Build a local draft with blank signature fields; never manufacture a signature."""
    font=choose_font(snapshot)
    out=BytesIO();width,height=A4
    ink=colors.HexColor("#172B3A");navy=colors.HexColor("#164758")
    muted=colors.HexColor("#536575");border=colors.HexColor("#DEE6EB")
    soft=colors.HexColor("#F1F6F8");green=colors.HexColor("#146348")
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=38,rightMargin=38,topMargin=43,bottomMargin=45,
                 title="Background verification | Prepared for vendor signature",author="BGV Operations")
    usable=width-76
    styles={
        "title":ParagraphStyle("VRTitle",fontName=font,fontSize=24,leading=29,textColor=ink,spaceAfter=8),
        "subtitle":ParagraphStyle("VRSubtitle",fontName=font,fontSize=10,leading=14,textColor=muted,spaceAfter=7),
        "section":ParagraphStyle("VRSection",fontName=font,fontSize=14,leading=18,textColor=navy,spaceBefore=15,spaceAfter=7,keepWithNext=True),
        "body":ParagraphStyle("VRBody",fontName=font,fontSize=10,leading=14,textColor=ink,splitLongWords=1,spaceAfter=6),
        "cell":ParagraphStyle("VRCell",fontName=font,fontSize=9,leading=13,textColor=ink,splitLongWords=1),
        "head":ParagraphStyle("VRHead",fontName=font,fontSize=9,leading=12,textColor=colors.white),
        "badge":ParagraphStyle("VRBadge",fontName=font,fontSize=10,leading=14,textColor=green),
        "small":ParagraphStyle("VRSmall",fontName=font,fontSize=8,leading=11,textColor=muted,splitLongWords=1,spaceAfter=4),
        "signature":ParagraphStyle("VRSignature",fontName=font,fontSize=10,leading=15,textColor=ink,spaceAfter=6)
    }
    def p(s,style="body"):
        value=escape(text(s)).replace("\n","<br/>")
        return Paragraph(value or " ",styles[style])
    def table(headers,rows,widths,passed_col=None):
        body=[]
        for row in rows:
            body.append([p(x,"badge" if j==passed_col else "cell") for j,x in enumerate(row)])
        tbl=Table([[p(h,"head") for h in headers]]+body,colWidths=widths,repeatRows=1,hAlign="LEFT")
        tbl.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),navy),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,soft]),
            ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),7),
            ("BOTTOMPADDING",(0,0),(-1,-1),7),("LEFTPADDING",(0,0),(-1,-1),8),
            ("RIGHTPADDING",(0,0),(-1,-1),8),("LINEBELOW",(0,0),(-1,0),1,navy),
            ("LINEBELOW",(0,1),(-1,-1),0.35,border)]))
        return tbl
    test=not snapshot["original"]
    items=snapshot["items"]
    doc_items=[i for i in items if i["kind"]=="Document"]
    checks=[i for i in items if i["kind"]=="Verification check"]
    story=[p("Background verification report","title"),
           p("Prepared for vendor review and signature" + (" | FICTIONAL TEST ONLY" if test else ""), "subtitle"),
           p("Generated on "+snapshot["generated_at"],"small"),
           table(["Case details","Approved reference"],[
                ["Candidate name",snapshot["candidate_name"]],["Case reference",snapshot["case_id"]],
                ["Client company",snapshot["company"]],["BGV type",snapshot["bgv_type"]],
                ["Assigned vendor",snapshot["vendor"]]], [127,usable-127]),
           Spacer(1,10),
           p(f"Vendor-reported results: {len(items)}/{len(items)} items recorded as Passed.","badge"),
           p("These are recorded human vendor entries, not AI authentication or an employment decision. Confirm the evidence and entries before signing.")]
    def result_rows(rows):return [[i["label"],i["state"],i["comment"]] for i in rows]
    widths=[usable*0.36,usable*0.18,usable*0.46]
    story += [p("Document review results","section"),table(["Evidence item","Vendor result","Vendor remarks"],result_rows(doc_items),widths,1),
              p("Independent verification checks","section"),table(["Verification check","Vendor result","Vendor remarks"],result_rows(checks),widths,1),
              p("AI observations and conditional evidence","section")]
    def value(n):return str(n) if n is not None else "Not recorded"
    story += [p("Reported differences in the approved AI review: "+value(snapshot["reported_differences"])),
              p("Category exceptions: "+value(snapshot["category_exceptions"])+"; documents flagged for inspection: "+value(snapshot["inspection_count"])+"."),
              p("Conditional requirements flagged for HR/vendor review: "+(", ".join(map(str,snapshot["conditional"])) if snapshot["conditional"] else "None recorded")+"."),
              p("These are saved AI observations. The vendor must resolve applicable requirements and discrepancies before signing; a zero-difference count does not establish authenticity."),
              p("Report traceability","section"),
              p("Approved package SHA-256: "+snapshot["package_fingerprint"],"small"),
              p("Vendor result snapshot SHA-256: "+snapshot["result_fingerprint"],"small")]
    signature=[
        p("Vendor authorization and signature","section"),
        p("By signing, the authorized vendor representative confirms that the recorded results and remarks accurately reflect the independent checks performed. The system has not signed or certified this report."),
        Spacer(1,6),
        p("Authorized representative name: __________________________________________","signature"),
        p("Designation / organization: _______________________________________________","signature"),
        p("Actual verification completion date: ______________________________________","signature"),
        Spacer(1,18),
        p("Signature: ______________________________    Date: ________________________","signature"),
        p("Review, sign and upload the signed PDF to the existing vendor portal. HR must independently inspect the signed report and approve closure.","small")]
    story.append(KeepTogether(signature))
    def footer(canvas,document):
        canvas.saveState();canvas.setStrokeColor(border);canvas.line(38,34,width-38,34)
        canvas.setFont(font,8);canvas.setFillColor(muted)
        if document.page>1:
            canvas.drawString(38,height-26,"Case reference: "+text(snapshot["case_id"]))
        canvas.drawString(38,21,"FICTIONAL TEST | Generated unsigned" if test else "CONFIDENTIAL | Generated unsigned for vendor signature")
        canvas.drawRightString(width-38,21,"Page "+str(document.page))
        canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()
