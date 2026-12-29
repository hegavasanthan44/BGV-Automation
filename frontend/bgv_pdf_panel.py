import base64

def render(st,portal):
    data=portal.get('sample_pdf_downloads') or {}
    if not data:return
    st.caption('Sample templates for fictional testing only; not official company forms.')
    if data.get('bgv'):
        st.download_button('Download BGV Form',base64.b64decode(data['bgv']),file_name='BGV_Form.pdf',mime='application/pdf',key='candidate_generated_bgv')
        st.success('System-generated BGV Form attached to your checklist.')
    else:
        st.info('Save the digital form to generate the PDF. Existing manually uploaded forms are retained.')
    st.download_button('Download Letter of Authorization',base64.b64decode(data['loa']),file_name='Sample_Letter_of_Authorization.pdf',mime='application/pdf',key='candidate_sample_loa')
    st.caption('Read, sign for the fictional demonstration, and upload under Letter of Authorization. Downloading alone does not complete the requirement.')
