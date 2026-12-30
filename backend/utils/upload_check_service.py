"""Bounded local preflight, deliberately no Gemini or external transmission."""
from uuid import uuid4
from fastapi import HTTPException
from backend.models.upload_check import UploadCheck
from backend.utils.visual_document import MIMES, validate_file
from backend.utils.candidate_security import allowed_documents
from backend.utils.upload_policy import detect

def check_upload(db,case,document_type,filename,extension,data,doc_id):
    try:
        mime=MIMES.get(extension.lower().lstrip('.'))
        if not mime: raise ValueError('Unsupported format')
        validate_file(data,mime)
        result={'expected':document_type,'detected':'Unknown',
                'filename_hint':detect(filename,allowed_documents(case.document_checklist),filename=True),
                'outcome':'Review required','message':'File validated. Category and readability await approved Gemini review after submission.'}
    except Exception:
        raise HTTPException(422,'Upload a valid, unencrypted PDF, JPG, JPEG or PNG within size limits.') from None
    rejected = result["outcome"] in ("Mismatch","Unreadable")
    db.add(UploadCheck(check_id=str(uuid4()),case_id=case.case_id,document_id=None if rejected else doc_id,
            **{k:result[k] for k in ("expected","detected","filename_hint","outcome")}))
    if rejected:
        db.commit()
        raise HTTPException(422,result["message"])
    return result
