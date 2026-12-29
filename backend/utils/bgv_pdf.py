"""Local sample PDFs, never official company forms."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

FIELDS = [('full_name','Full name'),('date_of_birth','Date of birth'),('phone','Phone'),('current_address','Current address'),('previous_addresses','Previous addresses'),('education_details','Education details'),('employment_details','Employment details'),('uan','UAN'),('reference_details','Reference details')]

def eligible(cid, kind, checklist):
    return str(cid).startswith('PWC-BGV-') and kind in ('Full','Intermittent') and 'BGV Form' in checklist.get('mandatory',[])

def pdf(title, rows):
    out=BytesIO(); styles=getSampleStyleSheet(); story=[]
    def add(value,style='BodyText'):
        story.append(Paragraph(escape(str(value)).replace('\n','<br/>'),styles[style]))
    add(title,'Title'); add('SAMPLE - fictional test use only. Not an official PwC or Matrix template.'); story.append(Spacer(1,10))
    for label,value in rows:
        add(label,'Heading3'); add(value if value not in ('',None) else 'Not provided')
    def footer(c,d):
        c.setFont('Helvetica',9); c.drawString(18*mm,12*mm,'Local BGV prototype | Sample only'); c.drawRightString(192*mm,12*mm,str(d.page))
    SimpleDocTemplate(out,pagesize=A4,leftMargin=18*mm,rightMargin=18*mm,topMargin=18*mm,bottomMargin=20*mm).build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()

def bgv_pdf(cid,kind,form):
    return pdf('BGV Form',[('Case reference',cid),('BGV type',kind)]+[(label,form.get(key)) for key,label in FIELDS]+[('Prototype form consent','Confirmed' if form.get('consent') else 'Not confirmed')])

def loa_pdf(cid,kind):
    return pdf('Letter of Authorization',[('Case reference',cid),('BGV type',kind),('Purpose','Demonstration of consent to the listed background verification checks using fictional information only.'),('Scope','Identity, database, criminal and UAN checks.'+(' Education and employment checks.' if kind=='Full' else '')),('Declaration','I have read this sample and agree to participate in the fictional BGV demonstration. This is not authorization for actual background checks or disclosure of real personal information.'),('Candidate name','________________________________'),('Signature','________________________________'),('Date','________________________________')])
