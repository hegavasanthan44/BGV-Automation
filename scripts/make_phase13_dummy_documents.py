"""Create distinct fictional evidence PDFs, without any personal data."""
from pathlib import Path
from scripts.make_dummy_documents import pdf_bytes
from backend.utils.company_collection import EVIDENCE_KINDS

def main():
    output=Path("dummy_documents")/"phase13"
    for group,labels in {
        "Adobe":["COI Screenshot","PAN Card","Aadhaar Card","Highest Educational Qualification Certificate",
                 *(f"Employment {i} - {kind}" for i in range(1,5) for kind in EVIDENCE_KINDS)],
        "Dell":["Aadhaar Card","PAN Card","Bachelor's Qualification Certificate"]
    }.items():
        folder=output/group;folder.mkdir(parents=True,exist_ok=True)
        for label in labels:
            filename=label.replace(" ","_").replace("'","")+".pdf"
            (folder/filename).write_bytes(pdf_bytes(label))
    print("Created 19 fictional test PDFs under",output)

if __name__=="__main__":main()
