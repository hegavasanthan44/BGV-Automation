"""Staff report routes; read-only PostgreSQL transaction and no external actions."""
from fastapi import APIRouter,Depends,HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.routes.monitoring import read_only
from backend.utils.case_workspace_service import overview,detail
from backend.utils.case_workspace_pdf import pdf_bytes

router=APIRouter(prefix="/case-workspace",tags=["BGV case workspace (test environment)"])
@router.get("/overview")
def get_overview(db:Session=Depends(get_db)):
    read_only(db)
    return overview(db)
@router.get("/cases/{cid}")
def get_case(cid:str,db:Session=Depends(get_db)):
    read_only(db)
    return detail(db,cid)
@router.get("/cases/{cid}/pdf")
def case_pdf(cid:str,confirm:bool=False,include_details:bool=False,db:Session=Depends(get_db)):
    if not confirm:raise HTTPException(400,"Confirm that the report contains synthetic test data only.")
    read_only(db)
    data=detail(db,cid)
    return Response(pdf_bytes(data,include_details),media_type="application/pdf",
                   headers={"Content-Disposition":'attachment; filename="BGV_Case_Summary_TEST.pdf"',"Cache-Control":"no-store"})
