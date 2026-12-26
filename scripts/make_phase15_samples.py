"""Create unmistakably fictional evidence with intentional matches/differences."""
from pathlib import Path
import fitz

ROOT=Path("dummy_documents")/"phase15"
NAME="Phase15 Test Candidate"
MARK="SYNTHETIC TEST DOCUMENT"
DISCLAIMER="No real personal information. Not official."

def page_doc(lines):
    doc=fitz.open()
    page=doc.new_page(width=595,height=620)
    for i,line in enumerate(lines):
        page.insert_text((38,40+34*i),line,fontsize=15,fontname="helv")
    return doc

def save(folder,filename,label,fields=(),mode="native"):
    folder.mkdir(parents=True,exist_ok=True)
    lines=[MARK,label,*fields,DISCLAIMER]
    if mode=="native":
        with page_doc(lines) as doc:(folder/filename).write_bytes(doc.tobytes())
    elif mode=="image":
        with page_doc(lines) as doc:
            (folder/filename).write_bytes(doc[0].get_pixmap(matrix=fitz.Matrix(3,3),alpha=False).tobytes("png"))
    elif mode=="scan":
        with page_doc(lines) as doc:
            image=doc[0].get_pixmap(matrix=fitz.Matrix(3,3),alpha=False).tobytes("png")
        with fitz.open() as doc:
            page=doc.new_page(width=595,height=620);page.insert_image(page.rect,stream=image)
            (folder/filename).write_bytes(doc.tobytes())
    elif mode=="mixed":
        with page_doc([label,*fields]) as doc:
            image=doc[0].get_pixmap(matrix=fitz.Matrix(3,3),alpha=False).tobytes("png")
        with fitz.open() as doc:
            page=doc.new_page(width=595,height=700)
            page.insert_text((38,30),MARK,fontsize=15)
            page.insert_text((38,55),DISCLAIMER,fontsize=13)
            page.insert_image(fitz.Rect(0,75,595,695),stream=image)
            (folder/filename).write_bytes(doc.tobytes())

def main():
    name="Full Name: "+NAME
    dob="Date of Birth: 2000-01-01"
    edu=["Degree: BSc","Institution: Fictional University","Graduation Year: 2022"]
    dell=ROOT/"Dell"
    save(dell,"01_Aadhaar_Scanned.pdf","Aadhaar Card",[name,dob,
         "Current Address: 12 Fictional Current Street","Permanent Address: 24 Fictional Permanent Street"],"scan")
    save(dell,"02_PAN_Wrong_DOB.png","PAN Card",[name,"Date of Birth: 2001-01-01"],"image")
    save(dell,"03_Bachelors_Wrong_University.pdf","Bachelor's Qualification Certificate",
         [name,"Degree: BSc","Institution: Fictional Other University","Graduation Year: 2022"],"mixed")
    adobe=ROOT/"Adobe"
    save(adobe,"01_COI.png","COI Screenshot",[],"image")
    save(adobe,"02_PAN.pdf","PAN Card",[name,dob])
    save(adobe,"03_Aadhaar.pdf","Aadhaar Card",[name,dob])
    save(adobe,"04_Highest_Qualification.pdf","Highest Educational Qualification Certificate",[name,*edu])
    save(adobe,"05_Job1_Offer.pdf","Offer Letter",[name,"Employer: Fictional Alpha","Designation: Analyst","Joining Date: 2024-01-01"])
    save(adobe,"06_Job1_Payslips_Wrong_Employer.pdf","Payslips",[name,"Employer: Fictional Beta","Designation: Analyst"])
    save(adobe,"07_Job1_Service_Missing_Role.pdf","Service Letter",[name,"Employer: Fictional Alpha",
            "Employment Start Date: 2024-02-01","Employment End Date: 2025-06-30"])
    extra=ROOT/"Extra"
    save(extra,"01_Conflicting_DOB.pdf","PAN Card",[name,dob,"Date of Birth: 2001-01-01"])
    save(extra,"02_Untyped_Address.pdf","Aadhaar Card",[name,dob,"Address: 24 Fictional Permanent Street"])
    save(extra,"03_Wrong_Category.pdf","Form 16",[name,dob])
    print("Created 13 marked fictional fixtures in",ROOT)

if __name__=="__main__":main()
