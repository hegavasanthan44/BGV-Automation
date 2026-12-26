"""Generate clearly marked fictional OCR fixtures. No authentic certificate or ID."""
from pathlib import Path
import io
import fitz
from PIL import Image, ImageFilter

OUTPUT = Path("dummy_documents") / "phase14"
MARKER = "SYNTHETIC TEST DOCUMENT"
DISCLAIMER = "No real personal information. Not official."
NAME = "OCR Test Candidate"
DOB = "2000-01-01"
YEAR = "2022"

def text_page(label, *, marker=True, fields=True):
    doc = fitz.open()
    page = doc.new_page(width=595, height=420)
    lines = ([MARKER] if marker else []) + [label]
    if fields:
        lines += [f"Full Name: {NAME}",f"Date of Birth: {DOB}",f"Graduation Year: {YEAR}"]
    if "Qualification" in label:
        lines += ["Degree: BSc","Institution: Fictional University"]
    if marker:
        lines += [DISCLAIMER]
    for index,line in enumerate(lines):
        page.insert_text((40,45+40*index),line,fontsize=18,fontname="hebo" if index==0 else "helv")
    return doc

def image_of(label, *, marker=True, fields=True):
    with text_page(label,marker=marker,fields=fields) as doc:
        pix=doc[0].get_pixmap(matrix=fitz.Matrix(2.8,2.8),alpha=False)
        return Image.frombytes("RGB",(pix.width,pix.height),pix.samples)

def image_bytes(image,fmt="PNG"):
    data=io.BytesIO();image.save(data,format=fmt);return data.getvalue()

def scanned_pdf(label):
    image=image_of(label)
    with fitz.open() as doc:
        page=doc.new_page(width=595,height=420)
        page.insert_image(page.rect,stream=image_bytes(image))
        return doc.tobytes()

def mixed_pdf():
    # Only source-format markers are native text. The category and name/DOB/year
    # are genuinely in a raster image, not selectable text.
    image=image_of("Bachelor's Qualification Certificate",marker=False)
    with fitz.open() as doc:
        page=doc.new_page(width=595,height=510)
        page.insert_text((40,30),MARKER,fontsize=18,fontname="hebo")
        page.insert_text((40,58),DISCLAIMER,fontsize=14)
        page.insert_image(fitz.Rect(0,80,595,500),stream=image_bytes(image))
        return doc.tobytes()

def main():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    with text_page("Aadhaar Card") as native:
        (OUTPUT/"01_Native_Aadhaar.pdf").write_bytes(native.tobytes())
    (OUTPUT/"02_Scanned_Aadhaar.pdf").write_bytes(scanned_pdf("Aadhaar Card"))
    (OUTPUT/"03_PAN_Image.jpg").write_bytes(image_bytes(image_of("PAN Card"),"JPEG"))
    (OUTPUT/"04_Mixed_Bachelors.pdf").write_bytes(mixed_pdf())
    (OUTPUT/"05_PAN_Image.png").write_bytes(image_bytes(image_of("PAN Card")))
    Image.new("RGB",(1000,700),"white").save(OUTPUT/"06_Blank_Image.png")
    (OUTPUT/"07_Blurred_PAN.png").write_bytes(image_bytes(image_of("PAN Card").filter(ImageFilter.GaussianBlur(8))))
    print("Created 7 fictional OCR samples in",OUTPUT)

if __name__=="__main__":main()
