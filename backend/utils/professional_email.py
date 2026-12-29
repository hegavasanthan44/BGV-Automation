"""Presentation-only email templates. Routing, consent and send guards stay unchanged."""
import os
from datetime import timezone
import re

def professional_enabled():
    return os.getenv("BGV_EMAIL_STYLE","").strip().lower()=="professional"

def clean(value, limit=150):
    return " ".join(str(value or "").split())[:limit]

def company(case_id):
    return {"PWC":"PwC","DELL":"Dell","ADOBE":"Adobe"}.get(str(case_id).split("-")[0].upper())

def signoff():
    organization=clean(os.getenv("BGV_MAIL_ORGANIZATION")) or "BGV Operations"
    support=clean(os.getenv("BGV_MAIL_SUPPORT_EMAIL"))
    footer=("For assistance, contact "+support+".\n\n") if re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+",support) else ""
    return footer+"Regards,\nBGV Operations Team\n"+organization

def list_items(items):
    return "\n".join(f"{i}. {clean(item,250)}" for i,item in enumerate(items,1))

def details(case_id,bgv_type=None,vendor=None):
    rows=[f"Case reference: {clean(case_id)}"]
    if company(case_id): rows.append("Company: "+company(case_id))
    if bgv_type: rows.append("BGV type: "+clean(bgv_type))
    if vendor: rows.append("Verification partner: "+clean(vendor))
    return "\n".join(rows)

def portal_notice(link,expiry=None):
    result="Open your private portal:\n"+link+"\n\nPlease keep this personal link confidential and do not forward it."
    if expiry is not None and getattr(expiry,"tzinfo",None) is not None:
        result+="\nAccess expires: "+expiry.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")+"."
    return result+"\nThis is a local development workspace: the link works only on the computer hosting the application. Do not send identity documents by email."

def compose_professional(event,case_id,bgv_type,mandatory,missing,link,review,*,name=None,expiry=None):
    greeting="Dear "+(clean(name) or "Candidate")+","
    client=company(case_id)
    if event=="invitation":
        subject="Background Verification | Document Submission Required"
        body=(greeting+"\n\nTo proceed with the background verification process"+(" for "+client if client else "")+
              ", please complete your BGV form and submit the required documents in the candidate portal."
              "\n\n"+details(case_id,bgv_type)+"\n\nDocuments required:\n"+list_items(mandatory)+
              "\n\nPlease upload clear, complete PDF, JPG, JPEG or PNG files (up to 10 MB per file).")
    elif event=="missing_reminder":
        if not missing: raise ValueError("There are no missing mandatory document categories.")
        subject="Background Verification | Pending Documents"
        body=(greeting+"\n\nOur records indicate that the following required documents are still pending. "
              "Please open the portal and complete your submission.\n\n"+details(case_id,bgv_type)+
              "\n\nPending documents:\n"+list_items(missing))
    elif event=="review_notice":
        if review is None: raise ValueError("Run the LangGraph workflow before creating a review notice.")
        subject="Background Verification | AI Document Review Summary"
        body=("Dear Recruiter,\n\nThe document extraction and comparison review is ready for your inspection.\n\n"+
              details(case_id,bgv_type)+
              f"\n\nDocuments analyzed: {review['analyzed_documents']}/{review['total_documents']}"+
              f"\nDocuments with reported differences: {review['difference_count']}"+
              f"\nMissing mandatory categories: {len(review['missing_mandatory'])}"+
              (f"\nCategory exceptions: {review['category_exception_count']}" if "category_exception_count" in review else "")+
              "\n\nPlease inspect the saved observations in the recruiter workspace: http://127.0.0.1:8501."
              "\nThese observations are not verification or hiring decisions. Independent review and authorized vendor checks remain required.")
        return subject,body+"\n\n"+signoff()
    else: raise ValueError("Unsupported communication event.")
    if event=="invitation":
        if client=="Adobe" and bgv_type=="Standard":
            body+="\n\nComplete your highest qualification and applicable employment records; the portal generates the associated document slots."
        elif client=="Dell" and bgv_type=="Standard":
            body+="\n\nComplete your current and permanent addresses, bachelor's education and the last five years of employment/non-employment periods."
    return subject,body+"\n\n"+portal_notice(link,expiry)+"\n\n"+signoff()

def vendor_message(case_id,event,link,expiry=None,bgv_type=None,vendor=None):
    ref=details(case_id,bgv_type,vendor)
    if event=="vendor_invitation":
        subject="Background Verification | Vendor Verification Request"
        body=("Dear Verification Team,\n\nAn approved document package is available for review. Please inspect the submitted documents, "
              "perform the requested verification checks and record your findings and comments in the vendor portal. "
              "Flag any discrepancies or clarification required.\n\n"+ref)
    elif event=="signed_report_request":
        subject="Background Verification | Signed Report Required"
        body=("Dear Verification Team,\n\nAll checklist items currently have a recorded Passed result. Please upload the signed "
              "BGV report through the vendor portal so the recruiter can inspect it and complete the closure review.\n\n"+ref)
    else: raise ValueError("Unsupported vendor communication event.")
    return subject,body+"\n\n"+portal_notice(link,expiry)+"\n\n"+signoff()

def correction_message(case_id,form_revision,link,expiry=None,name=None):
    if form_revision:
        subject="Background Verification | Form Correction Required"
        action="Please review the identified field in your BGV form and confirm or correct the information."
    else:
        subject="Background Verification | Document Correction Required"
        action="Please review the requested correction and upload the correct, readable replacement document."
    body=("Dear "+(clean(name) or "Candidate")+",\n\nDuring the document review, an item was identified that requires your attention. "
          +action+"\n\n"+details(case_id)+"\n\nThe reason and applicable item are available in your private portal. "
          "Do not modify valid evidence to match incorrect form information.\n\n"+portal_notice(link,expiry))
    return subject,body+"\n\n"+signoff()

def completion_message(case_id,bgv_type=None):
    subject="Background Verification | Closure Recorded"
    body=("Dear Recruiter,\n\nRecruiter closure has been recorded following review of the vendor checklist and signed report.\n\n"+
          details(case_id,bgv_type)+"\n\nThe case record and final report are available in the recruiter workspace: http://127.0.0.1:8501."
          "\nThis message records the workflow status; it does not constitute a separate employment decision.\n\n"+signoff())
    return subject,body

def handoff_draft(manifest):
    subject="Background Verification | Vendor Handoff"
    body=("Dear Verification Team,\n\nPlease review the approved document inventory and record findings against the requested checks.\n\n"
          +details(manifest["case_id"],manifest.get("bgv_type"),manifest.get("vendor"))+
          "\n\nRequested verification categories:\n"+list_items(manifest["checks"])+
          "\n\nDocument inventory:\n"+list_items(sorted({d["document_type"] for d in manifest["documents"]}))+
          "\n\nUse the authorized case workspace to exchange documents. Do not attach identity records to ordinary email. "
          "This draft does not authorize sharing.\n\n"+signoff())
    return {"subject":subject,"body":body}
