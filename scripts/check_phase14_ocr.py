"""Offline diagnostic; only reads its own built-in/generated fictional samples."""
import subprocess
from backend.utils.advanced_ocr import tesseract_executable,extract_document
from scripts.make_phase14_ocr_samples import OUTPUT,main

def check():
    executable=tesseract_executable()
    print("Tesseract executable found:",bool(executable))
    if not executable:
        print("Install Tesseract OCR, add it to PATH or set TESSERACT_CMD.")
        return 1
    try:
        p=subprocess.run([executable,"--list-langs"],capture_output=True,text=True,timeout=10)
        english=p.returncode==0 and "eng" in p.stdout.split()
    except (OSError,subprocess.TimeoutExpired):
        english=False
    print("English OCR language available:",english)
    if not english:return 1
    main()
    expected={"01_Native_Aadhaar.pdf":"PDF text","02_Scanned_Aadhaar.pdf":"Tesseract OCR",
              "03_PAN_Image.jpg":"Tesseract OCR","04_Mixed_Bachelors.pdf":"PDF text + Tesseract OCR",
              "05_PAN_Image.png":"Tesseract OCR"}
    failed=False
    for name,method in expected.items():
        path=OUTPUT/name
        data=extract_document(path.read_bytes(),path.suffix)
        passed=(data.method==method and "OCR Test Candidate" in data.text and not data.quality["partial"])
        failed|=not passed
        print(("PASS" if passed else "CHECK"),name,"|",data.method,"|",data.quality["observation"])
    path=OUTPUT/"06_Blank_Image.png"
    data=extract_document(path.read_bytes(),path.suffix)
    passed=not data.text and data.quality["observation"]=="No readable text"
    failed|=not passed
    print("PASS" if passed else "CHECK",path.name,"|",data.quality["observation"])
    return int(failed)

if __name__=="__main__":raise SystemExit(check())
