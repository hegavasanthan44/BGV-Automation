"""Offline original-vs-replacement text review demonstration. Does not send email or change DB."""
from scripts.make_phase15_samples import ROOT as ORIGINAL,NAME,main as generate_original
from scripts.make_phase16_replacements import ROOT as REPLACEMENT,main as generate_replacement
from backend.utils.advanced_ocr import extract_document,add_diagnostics
from backend.utils.document_review import analyze_document
from backend.utils.field_comparison import compare_review
from backend.utils.discrepancy_policy import document_discrepancy,compare_snapshots

def observed(path,category,form):
    ex=extract_document(path.read_bytes(),path.suffix)
    result=analyze_document(ex.text,ex.method,ex.notes,category,[category],form)
    result=compare_review(add_diagnostics(result,ex),ex,form)
    return document_discrepancy(result,category)

def main():
    generate_original();generate_replacement()
    base={"full_name":NAME,"date_of_birth":"2000-01-01","current_address":"12 Fictional Current Street"}
    education={"qualification":"BSc","institution":"Fictional University","graduation_year":2022}
    dell={**base,"company_data":{"schema_id":"dell-v1","education":education,
                                 "permanent_address":"24 Fictional Permanent Street"}}
    adobe={**base,"company_data":{"schema_id":"adobe-v1","education":education,
         "jobs":[{"employer":"Fictional Alpha","role":"Analyst","start":"2024-01-01","end":"2025-06-30"}]}}
    pairs=[("Dell","02_PAN_Wrong_DOB.png","Corrected_PAN.pdf","PAN Card",dell),
           ("Dell","03_Bachelors_Wrong_University.pdf","Corrected_Bachelors.pdf","Bachelor's Qualification Certificate",dell),
           ("Adobe","06_Job1_Payslips_Wrong_Employer.pdf","Corrected_Job1_Payslips.pdf","Employment 1 - Payslips",adobe),
           ("Adobe","07_Job1_Service_Missing_Role.pdf","Corrected_Job1_Service.pdf","Employment 1 - Service Letter",adobe)]
    failed=False
    for group,old,new,category,form in pairs:
        a=observed(ORIGINAL/group/old,category,form)
        b=observed(REPLACEMENT/group/new,category,form)
        c=compare_snapshots(a,b)
        ok=a["kind"]=="Replacement candidate" and b["text_differences"]==0 and c["now_match"]==1 and b["not_comparable"]==0
        failed|=not ok
        print("PASS" if ok else "CHECK",category,"— original differences:",a["text_differences"],
              "| replacement differences:",b["text_differences"],"| differences now match:",c["now_match"])
    return int(failed)

if __name__=="__main__":raise SystemExit(main())
