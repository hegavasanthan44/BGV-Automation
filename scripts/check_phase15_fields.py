"""Offline end-to-end extraction + category + field comparison on generated samples."""
from backend.utils.advanced_ocr import extract_document,add_diagnostics
from backend.utils.document_review import analyze_document
from backend.utils.field_comparison import compare_review
from scripts.make_phase15_samples import ROOT,NAME,main as generate

def main():
    generate()
    base={"full_name":NAME,"date_of_birth":"2000-01-01","current_address":"12 Fictional Current Street"}
    education={"qualification":"BSc","institution":"Fictional University","graduation_year":2022}
    dell={**base,"company_data":{"schema_id":"dell-v1","education":education,
                                 "permanent_address":"24 Fictional Permanent Street"}}
    adobe={**base,"company_data":{"schema_id":"adobe-v1","education":education,
              "jobs":[{"employer":"Fictional Alpha","role":"Analyst","start":"2024-01-01","end":"2025-06-30"}]}}
    cases=[
        ("Dell","01_Aadhaar_Scanned.pdf","Aadhaar Card",dell,{"full_name":"Text match","permanent_address":"Text match"}),
        ("Dell","02_PAN_Wrong_DOB.png","PAN Card",dell,{"date_of_birth":"Text differs"}),
        ("Dell","03_Bachelors_Wrong_University.pdf","Bachelor's Qualification Certificate",dell,
         {"qualification":"Text match","institution":"Text differs","graduation_year":"Text match"}),
        ("Adobe","05_Job1_Offer.pdf","Employment 1 - Offer Letter",adobe,{"employer":"Text match","employment_start":"Text match"}),
        ("Adobe","06_Job1_Payslips_Wrong_Employer.pdf","Employment 1 - Payslips",adobe,{"employer":"Text differs"}),
        ("Adobe","07_Job1_Service_Missing_Role.pdf","Employment 1 - Service Letter",adobe,
         {"employment_start":"Text differs","role":"Missing in document","employment_end":"Text match"}),
        ("Extra","01_Conflicting_DOB.pdf","PAN Card",dell,{"date_of_birth":"Conflicting document values"}),
        ("Extra","02_Untyped_Address.pdf","Aadhaar Card",dell,{"address_unspecified":"Ambiguous address"}),
        ("Extra","03_Wrong_Category.pdf","PAN Card",dell,{"full_name":"Category needs review"}),
    ]
    failed=False
    for group,name,label,form,expected in cases:
        path=ROOT/group/name
        ex=extract_document(path.read_bytes(),path.suffix)
        result=analyze_document(ex.text,ex.method,ex.notes,label,[label],form)
        result=compare_review(add_diagnostics(result,ex),ex,form)
        rows={r["field"]:r["status"] for r in result["comparisons"]}
        ok=all(rows.get(key)==value for key,value in expected.items())
        failed|=not ok
        print("PASS" if ok else "CHECK",name,"—",", ".join(key+": "+str(rows.get(key)) for key in expected))
    return int(failed)

if __name__=="__main__":raise SystemExit(main())
