"""Create replacement fixtures for the Phase 15 intentional differences."""
from pathlib import Path
from scripts.make_phase15_samples import save,NAME

ROOT=Path("dummy_documents")/"phase16"

def main():
    name="Full Name: "+NAME
    save(ROOT/"Dell","Corrected_PAN.pdf","PAN Card",[name,"Date of Birth: 2000-01-01"])
    save(ROOT/"Dell","Corrected_Bachelors.pdf","Bachelor's Qualification Certificate",
        [name,"Degree: BSc","Institution: Fictional University","Graduation Year: 2022"])
    save(ROOT/"Adobe","Corrected_Job1_Payslips.pdf","Payslips",[name,"Employer: Fictional Alpha","Designation: Analyst"])
    save(ROOT/"Adobe","Corrected_Job1_Service.pdf","Service Letter",
        [name,"Employer: Fictional Alpha","Designation: Analyst","Employment Start Date: 2024-01-01",
         "Employment End Date: 2025-06-30"])
    print("Created 4 marked fictional replacement PDFs in",ROOT)

if __name__=="__main__":main()
