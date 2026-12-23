"""Creates valid, distinct PDFs containing only fictional test labels."""
from pathlib import Path

SAMPLES = {
    "BGV_Form.pdf": "BGV Form",
    "Letter_of_Authorization.pdf": "Letter of Authorization",
    "Aadhaar_Card.pdf": "Aadhaar Card",
    "PAN_Card.pdf": "PAN Card",
    "UAN_PF_Service_History.pdf": "UAN Number / PF Service History",
    "Graduation_Certificate.pdf": "Graduation Certificate",
    "Passport.pdf": "Passport",
    "Post_Graduation_Certificate.pdf": "Post-Graduation Certificate",
    "Offer_Letter.pdf": "Previous Employment Offer Letter",
    "Appointment_Letter.pdf": "Appointment Letter",
    "Experience_Relieving_Letter.pdf": "Experience / Relieving Letter",
    "Payslips.pdf": "Last 3 Months Payslips",
    "Bank_Statement.pdf": "Bank Statement",
    "Form_16.pdf": "Form 16",
}


def pdf_bytes(label):
    content = ("BT /F1 20 Tf 55 750 Td (SYNTHETIC TEST DOCUMENT) Tj "
               "0 -38 Td /F1 14 Tf (" + label + ") Tj "
               "0 -26 Td (No real personal information. Not official.) Tj ET").encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    result = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref_offset = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \n".encode())
    result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode())
    return bytes(result)


if __name__ == "__main__":
    output = Path("dummy_documents")
    output.mkdir(exist_ok=True)
    for filename, label in SAMPLES.items():
        (output / filename).write_bytes(pdf_bytes(label))
    print(f"Created {len(SAMPLES)} fictional test PDFs in {output.resolve()}")
