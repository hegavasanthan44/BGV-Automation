"""Creates a visibly simulated signature, NOT a genuine or cryptographic signature."""
from pathlib import Path
import pymupdf as fitz
def main():
    path=Path("dummy_documents/Fictional_Signed_BGV_Report.pdf")
    path.parent.mkdir(exist_ok=True)
    with fitz.open() as d:
        p=d.new_page()
        p.insert_textbox(fitz.Rect(55,55,540,780),
            "FICTIONAL BGV REPORT - FOR LOCAL TEST ONLY\n\n"
            "Simulated vendor: Test Vendor\n"
            "This dummy PDF demonstrates the signed-report upload workflow.\n"
            "It contains no employee records and is not an official verification.\n\n"
            "Simulated signature: /s/ Fictional Test Vendor\n"
            "No actual or cryptographic signature. No clearance or hiring decision.",fontsize=12)
        d.save(str(path))
    print("Created:",path)
if __name__=="__main__":main()
