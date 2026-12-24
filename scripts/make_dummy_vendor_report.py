"""Generate a fictional PDF for local Phase 6 tests (uses Phase 3 PyMuPDF)."""
from pathlib import Path
import fitz

def main():
    path = Path("dummy_documents") / "Fictional_Vendor_Response.pdf"
    path.parent.mkdir(exist_ok=True)
    text = (
        "FICTIONAL TEST DOCUMENT - NOT AN OFFICIAL VENDOR REPORT\n\n"
        "Reference: MATRIX-TEST-001\n"
        "Response: simulated receipt of document package.\n"
        "ID Check: response received for demonstration.\n"
        "Other checks: pending human inspection.\n\n"
        "No real employee data, identity verification, clearance or hiring decision.\n"
    )
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(55, 55, 540, 780), text, fontsize=12)
        doc.save(str(path))
    print("Fictional PDF created:", path)

if __name__ == "__main__":
    main()
