import base64, hashlib
from uuid import uuid5,NAMESPACE_URL
from sqlalchemy import select
from fastapi import HTTPException
from backend.models.candidate_models import CandidateDocument
from backend.utils.bgv_pdf import eligible,bgv_pdf,loa_pdf
from backend.models.candidate_models import utcnow

NAME='System_Generated_BGV_Form.pdf'
def applies(case):
    return eligible(case.case_id,case.bgv_type,case.document_checklist)
def generated_id(case):
    return str(uuid5(NAMESPACE_URL,'bgv-prototype-generated:'+case.case_id))
def rows(db,case):
    return list(db.scalars(select(CandidateDocument).where(CandidateDocument.case_id==case.case_id,CandidateDocument.document_type=='BGV Form')))
def managed(doc,case):
    return doc.document_id==generated_id(case) and doc.filename==NAME

def sync_form(db,case,form,revision=False):
    if not applies(case):return None
    docs=rows(db,case)
    # Never overwrite a manually supplied form or historical submission.
    if any(not managed(d,case) for d in docs):return None
    if revision and not docs:return None
    if not docs:
        from backend.utils.candidate_security import MAX_FILES
        from sqlalchemy import func
        count=db.scalar(select(func.count()).select_from(CandidateDocument).where(CandidateDocument.case_id==case.case_id))
        if count>=MAX_FILES:raise HTTPException(409,"Remove an unnecessary file before generating the BGV form.")
    data=bgv_pdf(case.case_id,case.bgv_type,form)
    if len(data)>10*1024*1024:raise HTTPException(400,'Generated form exceeds size limit.')
    digest=hashlib.sha256(data).hexdigest()
    old=None
    if docs:
        doc=docs[0]
        if revision:old={'filename':doc.filename,'sha256':doc.sha256,'content_base64':base64.b64encode(doc.content).decode('ascii')}
        doc.content=data;doc.sha256=digest;doc.size_bytes=len(data);doc.uploaded_at=utcnow()
    else:
        db.add(CandidateDocument(document_id=generated_id(case),case_id=case.case_id,document_type='BGV Form',filename=NAME,extension='.pdf',size_bytes=len(data),sha256=digest,content=data))
    return old

def downloads(db,case):
    if not applies(case):return {}
    result={'loa':base64.b64encode(loa_pdf(case.case_id,case.bgv_type)).decode('ascii')}
    for doc in rows(db,case):
        if managed(doc,case):result['bgv']=base64.b64encode(doc.content).decode('ascii');break
    return result
