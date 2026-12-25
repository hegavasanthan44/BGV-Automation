"""Safe local exports of the sanitized dashboard snapshot."""
import io
from xml.sax.saxutils import escape

CAVEAT = ("Fictional test data only. Document observations and vendor responses are not official verification decisions. "
          "Gmail acceptance does not prove delivery. Filters select cases by registration date in IST; related records are current/all-time.")
SUMMARY_LABELS={
 "total_cases":"Total cases","submitted_cases":"Submitted cases","collecting_cases":"Collecting documents",
 "current_workflow_cases":"Current workflow reports","awaiting_package_approval":"Awaiting test package approval",
 "documents_uploaded":"Uploaded documents","documents_reviewed":"Reviewed documents",
 "documents_with_differences":"Documents with reported differences","missing_mandatory_labels":"Missing mandatory labels",
 "jobs_succeeded":"Succeeded jobs","jobs_attention":"Jobs requiring attention","job_success_rate_pct":"Job success rate (%)",
 "emails_accepted":"Gmail accepted messages","email_attention":"Reserved / uncertain emails",
 "handoffs_recorded":"Recorded handoffs","vendor_response_cases":"Cases with vendor response","completed_cases":"Completed fictional BGV cases","correction_cases":"Correction requested",
 "vendor_reports":"Stored vendor reports","avg_submission_to_first_report_min":"Mean submission to first report (min)",
 "avg_successful_job_turnaround_min":"Mean succeeded job turnaround (min)"}

def value(x):
    if x is None:return "N/A"
    if isinstance(x,(list,dict)):return ", ".join(map(str,x)) if isinstance(x,list) else str(x)
    return x

def excel_bytes(report):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb=Workbook()
    wb.remove(wb.active)
    def sheet(name, headers, records):
        ws=wb.create_sheet(name)
        for row in [headers,*records]:
            ws.append([value(x) for x in row])
            # Force text even if a vendor label begins with a spreadsheet formula prefix.
            for cell in ws[ws.max_row]:
                if isinstance(cell.value,str):cell.data_type="s"
        for cell in ws[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="17365D")
            cell.alignment=Alignment(wrap_text=True,vertical="center")
        ws.row_dimensions[1].height=30
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for i,col in enumerate(ws.columns,1):
            maximum=max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[get_column_letter(i)].width=min(max(maximum+2,13),55)
        return ws
    sheet("Summary",["Metric","Value"],[["Generated (IST)",report["generated_at"]],
        ["Scope",CAVEAT],*[[f"Filter: {k}",v or "All"] for k,v in report["filters"].items()],
        *[[SUMMARY_LABELS.get(k,k),v] for k,v in report["summary"].items()]])
    cols=["case_id","bgv_type","vendor","created_at","stage","stored_case_status","submitted_at",
          "documents","reviewed","differences","missing_mandatory","missing_labels","workflow_runs",
          "workflow_current","workflow_latest","first_review_minutes","vendor_stage","handoff_review_current",
          "open_vendor_checks","vendor_reports","agent_enrolled","agent_enabled","jobs_succeeded","jobs_attention",
          "emails_accepted","emails_attention"]
    sheet("Cases",cols,[[c.get(k) for k in cols] for c in report["cases"]])
    for key,title in [("pipeline","Pipeline"),("bgv_types","BGV Types"),("vendors","Vendors"),("providers","AI Providers"),
                      ("job_states","Job States"),("email_states","Email States")]:
        sheet(title,["Category","Count"],[[k,v] for k,v in report[key].items()])
    for key,title,first in [("jobs_by_action","Jobs by Action","action"),("emails_by_event","Emails by Event","event")]:
        records=report[key]; cols2=[first,*sorted({k for row in records for k in row if k!=first})]
        sheet(title,cols2,[[r.get(k,0) for k in cols2] for r in records])
    daycols=["date","registrations","submissions","workflow_runs","accepted_emails","succeeded_jobs"]
    sheet("Daily Activity",daycols,[[r.get(k,0) for k in daycols] for r in report["daily_activity"]])
    out=io.BytesIO();wb.save(out);return out.getvalue()

def pdf_bytes(report):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    out=io.BytesIO()
    doc=SimpleDocTemplate(out,pagesize=landscape(A4),rightMargin=30,leftMargin=30,topMargin=32,bottomMargin=36,
                         title="BGV Monitoring Summary")
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle("Cell",fontName="Helvetica",fontSize=8,leading=10,wordWrap="CJK"))
    styles.add(ParagraphStyle("HeadCell",parent=styles["Cell"],fontName="Helvetica-Bold",textColor=colors.white))
    story=[]
    def p(txt,style="BodyText"):return Paragraph(escape(str(value(txt))),styles[style])
    def table(headers, records, widths):
        t=Table([[p(h,"HeadCell") for h in headers]]+[[p(x,"Cell") for x in r] for r in records],
                colWidths=widths,repeatRows=1,hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#17365D")),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#EEF3F8")]),
            ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),5),
            ("BOTTOMPADDING",(0,0),(-1,-1),5),("LINEBELOW",(0,0),(-1,0),0.5,colors.HexColor("#17365D"))]))
        story.append(t)
    story.extend([p("BGV Automation | Monitoring Summary","Title"),p("Generated (IST): "+report["generated_at"]),
        p(CAVEAT),p("Filters: "+"; ".join(f"{k}={v or 'All'}" for k,v in report["filters"].items())),Spacer(1,10)])
    items=[[SUMMARY_LABELS.get(k,k),v] for k,v in report["summary"].items()]
    half=(len(items)+1)//2
    pairs=[items[i]+(items[i+half] if i+half<len(items) else ["",""]) for i in range(half)]
    table(["Metric","Value","Metric","Value"],pairs,[285,90,285,90])
    for key,title in [("pipeline","Current case stages"),("providers","Current document analysis providers"),
                      ("job_states","Agent job states"),("email_states","Email states")]:
        story.extend([Spacer(1,10),p(title,"Heading2")])
        table(["Category","Count"],[[k,v] for k,v in report[key].items()] or [["No records",0]],[300,100])
    story.extend([Spacer(1,10),p("Case register (fictional identifiers only)","Heading2")])
    cols=["case_id","bgv_type","vendor","stage","documents","reviewed","missing_mandatory","differences"]
    table(["Case ID","BGV type","Vendor","Monitoring stage","Docs","Reviewed","Missing","Differences"],
        [[c.get(k) for k in cols] for c in report["cases"]] or [["No matching cases","","","","","","",""]],
        [218,75,80,145,55,58,55,64])
    def footer(canvas,document):
        canvas.saveState();canvas.setFont("Helvetica",8);canvas.setFillColor(colors.HexColor("#526475"))
        canvas.drawString(30,21,"Fictional local prototype | Not an official verification report")
        canvas.drawRightString(landscape(A4)[0]-30,21,f"Page {document.page}");canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
