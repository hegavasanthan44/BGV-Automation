"""Company-aware presentation only. No contact authorization, API calls or database writes."""
from datetime import timezone
from backend.utils.professional_email import clean, company as legacy_company, list_items, signoff
from backend.utils.role_email_policy import address

def header(case=None, metadata=None, manifest=None):
    info = metadata or {}
    saved = manifest or {}
    cid = getattr(case, "case_id", None) or saved.get("case_id")
    client = info.get("company_name") or legacy_company(cid)
    if client == "Legacy PwC workflow":
        client = "PwC"
    if not client:
        client = "Client company"
    bgv_type = getattr(case,"bgv_type",None) or saved.get("bgv_type")
    vendor = getattr(case,"vendor_name",None) or saved.get("vendor")
    lines = []
    if cid:
        lines.append("Case reference: "+clean(cid,100))
    lines.append("Client company: "+clean(client))
    if bgv_type:
        lines.append("BGV type: "+clean(bgv_type))
    if vendor:
        lines.append("Verification partner: "+clean(vendor))
    return clean(client), "\n".join(lines)

def label_list(items):
    # Preserve the actual order and labels, with no inference about missing records.
    return [clean(item,250) for item in (items or []) if isinstance(item,str) and item.strip()]

def section(title, items):
    items=label_list(items)
    return "\n\n"+title+":\n"+list_items(items) if items else ""

def collection_instructions(metadata, case):
    schema=(metadata or {}).get("form_schema")
    if schema == "dell-v1":
        return ("Complete the current and permanent addresses, bachelor's education details and "
                "the continuous five-year employment/non-employment timeline in the BGV form. "
                "Provide the bachelor's certificate if applicable and requested by your recruiter.")
    if schema == "adobe-v1":
        return ("Complete the highest qualification and up to four most recent employment records, "
                "using the applicable previous-employer reference email addresses. "
                "Declare no previous employment if applicable. After the form is saved, the portal "
                "generates the offer letter, payslip and service letter upload slots for each applicable employment. "
                "Ensure the educational certificate seal and signature are clearly visible where present.")
    if (metadata or {}).get("company_code") == "PWC" or legacy_company(getattr(case,"case_id","")) == "PwC":
        message = ("Complete the digital BGV form. If the portal provides a generated BGV form or "
                   "Letter of Authorization template, follow the portal instructions to download, sign "
                   "where required and submit the applicable files. ")
        if getattr(case,"bgv_type",None) == "Full":
            return message+"Complete education and applicable previous-employment details. Upload the mandatory graduation certificate and any applicable requested employment evidence."
        return message+"Complete the details and mandatory identity and UAN/PF service-history evidence shown in your checklist."
    return "Complete the BGV form and follow the document checklist displayed in your portal."

def portal_note(url, expiry=None, *, vendor=False):
    result=("Open the authorized vendor portal:\n" if vendor else "Open your private candidate portal:\n")+url
    if vendor:
        result+="\n\nObtain the separate access code directly from the authorized recruiter. Do not forward this link or share downloaded documents."
    else:
        result+="\n\nPlease keep this personal link confidential and do not forward it."
    if expiry is not None and getattr(expiry,"tzinfo",None) is not None:
        result+="\nAccess expires: "+expiry.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")+"."
    return result+"\nThe portal currently runs locally and is accessible only on the computer hosting the application. Do not send confidential documents by email."

def candidate_message(case,event,link,metadata=None,missing=None,expiry=None):
    if not link or not link.startswith("http://127.0.0.1:8502/?token="):
        raise ValueError("Current private candidate link required.")
    client,details=header(case,metadata)
    checklist=getattr(case,"document_checklist",{}) or {}
    greeting="Dear "+(clean(getattr(case,"candidate_name",None)) or "Candidate")+","
    if event=="original_candidate_invitation":
        title="Document Submission Required"
        body=(greeting+"\n\nTo proceed with your background verification for "+client+", please "
              "complete the BGV form and upload the required documents in the candidate portal."
              "\n\n"+details+
              section("Documents required",checklist.get("mandatory"))+
              section("Conditional documents — upload only if applicable/requested",checklist.get("conditional"))+
              section("Optional documents",checklist.get("optional"))+
              "\n\n"+collection_instructions(metadata,case))
    elif event=="original_candidate_reminder":
        pending=label_list(missing)
        if not pending:
            raise ValueError("No outstanding mandatory documents; no reminder needed.")
        title="Pending Documents Reminder"
        body=(greeting+"\n\nThe document collection for your background verification with "+client+
              " is still awaiting the mandatory documents listed below. Please upload the outstanding items and finalize your submission."
              "\n\n"+details+section("Pending mandatory documents",pending))
    else:
        raise ValueError("Unsupported candidate email event.")
    body+="\n\nPlease upload clear, complete PDF, JPG, JPEG or PNG files (up to 10 MB per file)."
    body+="\n\n"+portal_note(link,expiry)
    # The registered recruiter is an appropriate assistance contact for this candidate.
    try:
        recruiter=address(getattr(case,"recruiter_email",""))
        body+="\n\nFor case-related assistance, contact your recruiter at "+recruiter+"."
    except ValueError:
        pass
    return "Background Verification | "+client+" | "+title,body+"\n\n"+signoff()

def recruiter_message(case,event,metadata=None):
    client,details=header(case,metadata)
    notices={
        "original_invitation_recruiter_notice":("Candidate Invitation Sent",
            "The document submission invitation for this case has been accepted by the email provider for the registered candidate. You may monitor the candidate's submission progress in the recruiter portal."),
        "original_reminder_recruiter_notice":("Document Reminder Sent",
            "A pending-document reminder for this case has been accepted by the email provider for the registered candidate. Please refer to the current case checklist for the latest submission status."),
        "original_signed_request_notice":("Signed Report Request Sent",
            "The signed background verification report request has been accepted by the email provider for the registered verification partner. Please monitor the report submission in the recruiter portal."),
        "original_review_notice":("Document Review Ready",
            "The AI document analysis for this case is ready for your review. Please inspect the extracted information, discrepancies and applicable requirements before authorizing vendor sharing."),
        "original_vendor_handoff_notice":("Vendor Handoff Sent",
            "The approved vendor invitation has been accepted by the email provider. You may monitor the independent verification progress through the recruiter portal."),
        "original_signed_report_notice":("Signed Report Received",
            "The verification partner has submitted a signed background verification report. Kindly review the report and the recorded verification results, and complete the closure review."),
        "original_completion_notice":("Case Closure Recorded",
            "Recruiter closure has been recorded for this background verification case. The stored report and audit history are available to authorized staff. This message does not constitute a separate employment decision."),
    }
    if event not in notices:
        raise ValueError("Unsupported original case email event.")
    title,task=notices[event]
    return ("Background Verification | "+client+" | "+title,
            "Dear Recruiter,\n\n"+task+"\n\n"+details+
            "\n\nOpen the recruiter portal on the authorized workstation and sign in:\nhttp://127.0.0.1:8501"
            "\n\nNo confidential documents or private access links are attached.\n\n"+signoff())

def original_vendor_message(event,link,case=None,metadata=None,manifest=None,expiry=None):
    client,details=header(case,metadata,manifest)
    if event=="vendor_invitation":
        title="Verification Request"
        task=("An authorized document package is available for independent background verification. "
              "Kindly review the documents, perform the requested verification checks and record your findings and comments in the vendor portal. "
              "Report discrepancies and clarification requirements.")
    elif event=="signed_report_request":
        title="Signed Verification Report Request"
        task=("Thank you for completing the recorded verification checklist. Kindly submit the duly signed "
              "background verification report for final recruiter review.")
    else:
        raise ValueError("Unexpected vendor email event.")
    checks=section("Requested verification categories",(manifest or {}).get("checks")) if event=="vendor_invitation" else ""
    return ("Background Verification | "+client+" | "+title,
            "Dear Verification Team,\n\n"+task+"\n\n"+details+checks+
            "\n\n"+portal_note(link,expiry,vendor=True)+
            "\n\nIf you were not expecting this request, contact the recruiter without opening the package."
            "\n\nWe appreciate your cooperation.\n\n"+signoff())
