"""Staff-only display of the structured visual observation saved on a document."""
def visual_available(info):
    key = "visual_original_enabled" if info.get("original_pilot") else "visual_synthetic_enabled"
    return bool(info.get(key))

def visual_warning(pilot):
    return ("Raw document bytes are sent to the approved paid Gemini deployment. "
            "An approved processing arrangement and recorded notice or prior whole-file consent are required. The reference form is not transmitted separately; any selected form PDF is transmitted as a document."
            if pilot else
            "Only unchanged fictional files from phase21_2_samples are eligible for raw-byte Gemini analysis. "
            "Do not select original personal records. The saved reference form stays local.")

def label(key):
    return str(key).replace("_"," ").title()

def render_visual(st, result):
    data = result.get("multimodal_analysis")
    status = result.get("visual_status")
    if not data:
        if status:
            st.warning("Visual analysis: "+status+" — see analysis notes below.")
        return
    st.subheader("Gemini multimodal observations")
    st.caption("Model-read content, not verified facts. Inspect the original document.")
    a,b,c = st.columns(3)
    a.metric("Identified category", data.get("document_type") or "Unknown")
    b.metric("Category confidence", label(data.get("type_confidence","Unknown")))
    c.metric("Readability", label(data.get("readability","Unknown")))
    st.text(str(data.get("summary") or "No summary"))
    mismatch = data.get("uploaded_category_mismatch")
    if mismatch is True:
        st.warning("Gemini reports a category mismatch. Inspect the original before requesting a correction.")
    elif mismatch is False:
        st.caption("Gemini category agrees with the uploaded label; this is not verification.")
    else:
        st.warning("Gemini category mapping or confidence is uncertain.")
    fields = data.get("fields") or {}
    if fields:
        st.markdown("**Fields read by Gemini**")
        st.dataframe([{"Field":label(k),"Printed value":v if v is not None else "Not readable / unavailable"}
                      for k,v in fields.items()],hide_index=True,use_container_width=True)
    else:
        st.info("No values extracted by Gemini.")
    if data.get("employment_history"):
        st.markdown("**Employment records**")
        st.dataframe(data["employment_history"],hide_index=True,use_container_width=True)
    if data.get("expected_fields"):
        st.markdown("**Expected fields**")
        st.text(", ".join(label(k) for k in data["expected_fields"]))
    if data.get("missing_fields"):
        st.warning("Missing or unreadable fields: "+", ".join(label(k) for k in data["missing_fields"]))
    if data.get("page_note"):
        st.markdown("**Page observations**")
        st.text(str(data["page_note"]))
    if data.get("observations"):
        st.markdown("**Visual observations and evidence**")
        st.dataframe([{"Severity":x.get("severity"),"Description":x.get("description"),
                       "Visible evidence":x.get("evidence"),"Page":x.get("page_number")}
                      for x in data["observations"]],hide_index=True,use_container_width=True)
    if data.get("risk_indicators"):
        st.markdown("**Items for manual inspection**")
        for item in data["risk_indicators"]:
            st.text(str(item))
    st.caption("Compared values below use the saved BGV form and Gemini-read text. These observations require human inspection.")
