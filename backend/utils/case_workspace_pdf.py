"""Local consolidated case report, opt-in details, no access links or email body."""
import io,re
from xml.sax.saxutils import escape
from backend.utils.case_workspace_policy import safe_text

def printable(value,limit=1000):
    text=safe_text(value,limit)
    # No email addresses even in optional free-text report fields.
    return re.sub(r"[^\s<>@]+@[^\s<>@]+","[email omitted]",text) or "—"

def pdf_bytes(data,include_details=False):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    out=io.BytesIO()
    width,height=landscape(A4)
    doc=SimpleDocTemplate(out,pagesize=(width,height),leftMargin=32,rightMargin=32,topMargin=32,bottomMargin=38,
                          title="Background Verification | Case Summary",author="BGV Automation Agent")
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle("WCell",fontName="Helvetica",fontSize=8.5,leading=11,wordWrap="CJK",textColor=colors.HexColor("#172B40")))
    styles.add(ParagraphStyle("WHead",parent=styles["WCell"],fontName="Helvetica-Bold",textColor=colors.white))
    styles["Title"].textColor=colors.HexColor("#17365D")
    styles["Heading2"].textColor=colors.HexColor("#17365D")
    styles["BodyText"].fontSize=9
    story=[]
    def p(value,style="BodyText"):return Paragraph(escape(printable(value)),styles[style])
    def heading(title):
        story.extend([Spacer(1,12),p(title,"Heading2")])
    def table(headers,records,widths,status_col=None):
        records=list(records) or [["No records"]+[""]*(len(headers)-1)]
        t=Table([[p(h,"WHead") for h in headers]]+[[p(v,"WCell") for v in r] for r in records],colWidths=widths,repeatRows=1,hAlign="LEFT")
        rules=[("BACKGROUND",(0,0),(-1,0),colors.HexColor("#17365D")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F0F5FA")]),
               ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
               ("LINEBELOW",(0,0),(-1,0),0.7,colors.HexColor("#17365D"))]
        if status_col is not None:
            for idx,row in enumerate(records,1):
                value=row[status_col]
                color="#DCFCE7" if value in ("Text match","Passed","Sent","Succeeded") else "#FEE2E2" if value in ("Text differs","Mismatch","Failed") else "#FEF3C7"
                rules.append(("BACKGROUND",(status_col,idx),(status_col,idx),colors.HexColor(color)))
        t.setStyle(TableStyle(rules));story.append(t)
    c=data["case"]
    story.extend([p("Background Verification | Case Summary","Title"),
                  p("TEST ENVIRONMENT — synthetic data only; not an official verification report."),
                  p("Generated (IST): "+data["generated_at"]),
                  p("Document text agreement is not proof of identity, authenticity or employment eligibility. Vendor entries and recruiter closure are separate recorded human actions."),
                  p("Detailed values and free-text comments included." if include_details else "Privacy-reduced export: candidate name, comparison values, filenames and free-text comments omitted.")])
    heading("Case overview")
    info=[["Case reference",c["case_id"]],["Company",c["company"]],["BGV type",c["bgv_type"]],
          ["Vendor",c["vendor"]],["Current stage",c["stage"]],["Recorded case status",c["stored_status"]],
          ["Registered (IST)",c["registered"]],["Current workflow","Yes" if c["workflow_current"] else "No"],
          ["Current package","Yes" if c["package_current"] else "No"],["Missing mandatory labels",", ".join(c["missing"]) or "None"],
          ["Documents reviewed",f'{c["reviewed"]}/{c["documents"]}'],["Human vendor items passed",f'{c["vendor_passed"]}/{c["vendor_total"]}'],
          ["Routing mode",data["routing_mode"]]]
    if include_details:info.insert(1,["Candidate",c["candidate"]])
    table(["Attribute","Recorded information"],info,[200,560])
    heading("Document observations")
    table(["Document","Provider / extraction","Category observation","Text matches","Text differences","Not comparable","Vendor entry"],
        [[x["category"],x["provider"]+" / "+x["method"],x["category_observation"],x["matches"],x["differences"],x["not_comparable"],x["vendor_state"]] for x in data["documents"]],
        [175,142,160,65,76,70,72],6)
    heading("Field-level comparison")
    fields=[]
    for x in data["documents"]:
        for f in x["fields"]:
            if include_details:fields.append([x["category"],f["field"],printable(f["form"],420),printable(f["document"],420),f["observation"]])
            else:fields.append([x["category"],f["field"],f["observation"]])
    if include_details:table(["Document","Field","Saved form value","Extracted value","Observation"],fields,[160,105,175,175,145],4)
    else:table(["Document","Field","Observation"],fields,[300,225,235],2)
    heading("Correction history")
    if include_details:
        table(["Target field / document","State","Original value / file","Revised value / file","Completed (IST)"],
            [[x["field"],x["state"],printable(x["original"],420),printable(x["revised"],420),x["completed_at"]] for x in data["corrections"]],[160,90,185,185,140])
    else:
        table(["Target field / document","State","Requested (IST)","Completed (IST)"],
            [[x["field"],x["state"],x["requested_at"],x["completed_at"]] for x in data["corrections"]],[280,110,185,185])
    changes=[[x["field"],r["document"],r["field"],r["before"],r["after"]] for x in data["corrections"] for r in x["comparisons"]]
    if changes:
        heading("Retained before / after text observations")
        table(["Correction target","Document","Field","Before","First review after correction"],changes,[140,180,120,150,170],4)
    heading("Human vendor results")
    if not c["package_current"]:story.append(p("Current package is not fresh. Saved vendor entries are historical and must not be treated as current verification."))
    if include_details:table(["Type","Item","Recorded result","Vendor comment"],[[x["kind"],x["label"],x["status"],x["comment"]] for x in data["vendor_items"]],[100,220,115,325],2)
    else:table(["Type","Item","Recorded result"],[[x["kind"],x["label"] if x["kind"]!="Document" else x["label"].split(" — ",1)[0],x["status"]] for x in data["vendor_items"]],[150,440,170],2)
    heading("Signed report and closure")
    report=data.get("signed_report")
    records=[["Signed report stored","Yes" if report else "No"],["Closure recorded (IST)",data.get("closed_at")],
             ["Closure status",c["stage"]]]
    if report:records.extend([["Stored (IST)",report["stored_at"]],["SHA-256",report["sha256"]]])
    if include_details and report:records.append(["Filename",report["filename"]])
    table(["Attribute","Information"],records,[200,560])
    heading("Communication history")
    story.append(p("Gmail acceptance is not confirmation of delivery or reading. Recipient addresses and message bodies are omitted."))
    table(["Event","Subject","Status","Updated (IST)"],[[x["event"],x["subject"],x["status"],x["updated_at"]] for x in data["messages"]],[140,305,150,165],2)
    heading("Recorded activity timeline")
    story.append(p("Up to 200 latest activity entries; not an immutable or complete audit log. Older records may be omitted."))
    table(["Time (IST)","Module","Activity","Status"],[[x["time"],x["module"],x["event"],x["status"]] for x in data["timeline"]],[160,125,325,150])
    if any(data["limits"].get(k) for k in ("corrections_truncated","messages_truncated","reports_truncated")):
        story.append(p("One or more history sections have been limited to the most recent 200 records."))
    def footer(canvas,document):
        canvas.saveState();canvas.setFont("Helvetica",8);canvas.setFillColor(colors.HexColor("#526475"))
        canvas.drawString(32,21,"TEST ENVIRONMENT | Not an official BGV report")
        canvas.drawRightString(width-32,21,"Page "+str(document.page));canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer);return out.getvalue()
