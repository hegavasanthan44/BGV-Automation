"""Bounded local preflight, deliberately no Gemini or external transmission."""
from uuid import uuid4
from fastapi import HTTPException
from backend.models.upload_check import UploadCheck
from backend.utils.advanced_ocr import extract_document
from backend.utils.candidate_security import allowed_documents
from backend.utils.upload_policy import preflight

def check_upload(db,case,document_type,filename,extension,data,doc_id):
    try:
        extracted = extract_document(data, extension)
        result = preflight(document_type,filename,extracted.text,extracted.quality,allowed_documents(case.document_checklist))
    except Exception:
        raise HTTPException(422,"Document text extraction failed. Upload a readable PDF or image and try again.") from None
    rejected = result["outcome"] in ("Mismatch","Unreadable")
    db.add(UploadCheck(check_id=str(uuid4()),case_id=case.case_id,document_id=None if rejected else doc_id,
            **{k:result[k] for k in ("expected","detected","filename_hint","outcome")}))
    if rejected:
        db.commit()
        raise HTTPException(422,result["message"])
    return result
