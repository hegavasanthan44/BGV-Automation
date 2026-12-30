"""Display direct Gemini diagnostics and preserve historical extraction metadata."""
from field_panel import render_field_comparison
def render_document_ocr(st, result):
    render_field_comparison(st,result)
    q = result.get("extraction_quality")
    if result.get("provider") == "Gemini multimodal" or str(result.get("extraction_method","")).startswith("Direct Gemini"):
        q = q or {}
        st.markdown("**Gemini document analysis**")
        data = result.get("multimodal_analysis") or {}
        a,b,c=st.columns(3)
        a.metric("Pages / items inspected",f"{q.get('units_processed',0)}/{q.get('units_total',0)}")
        b.metric("Readability",str(data.get("readability") or "Unavailable").title())
        c.metric("Fields read",sum(isinstance(v,str) and bool(v.strip()) for v in (data.get("fields") or {}).values()))
        st.caption("Gemini reads the supplied original pages directly. These are model observations, not verification results.")
        return
    if not q:
        st.caption("Historical extraction: no Phase 14 quality record. Reanalyze only an eligible, unapproved fictional case if needed.")
        return
    st.markdown("**Extraction quality — local OCR**")
    if q.get("partial") or q.get("observation","").startswith(("OCR caution","No readable")):
        st.warning(q.get("observation","Manual inspection"))
    else:
        st.info(q.get("observation","Manual inspection"))
    a,b,c = st.columns(3)
    a.metric("Pages / items inspected",f"{q.get('units_processed',0)}/{q.get('units_total',0)}")
    count=q.get("ocr_mean_confidence")
    b.metric("OCR mean word confidence",f"{count:.1f}%" if count is not None else "N/A")
    c.metric("Low-confidence OCR words",q.get("low_confidence_words",0))
    with st.expander("Page-by-page extraction",expanded=False):
        rows=[]
        for item in q.get("page_details",[]):
            score=item.get("ocr_mean_confidence")
            rows.append({"Page / item":item["page"],"Mode":item["mode"],
                         "Native characters":item["native_characters"],
                         "OCR characters":item["ocr_characters"],
                         "OCR status":item["ocr_status"],
                         "Mean confidence":f"{score:.1f}%" if score is not None else "N/A",
                         "Low-confidence words":item["low_confidence_words"]})
        if rows:st.dataframe(rows,hide_index=True,use_container_width=True)
    if result.get("field_observations"):
        with st.expander("Literal fields extracted from document",expanded=True):
            st.dataframe([{"Field":item["field"].replace("_"," ").title(),
                           "Extracted value(s)":" | ".join(item["values"]) or "—",
                           "Observation":item["observation"]}
                           for item in result["field_observations"]],
                           hide_index=True,use_container_width=True)
            st.caption("Literal OCR observations; see the Phase 15 panel for applicable text comparisons.")
    st.caption("Confidence estimates OCR character/word recognition only. It is not a probability of identity, authenticity, correct document details or passing BGV.")

def render_workflow_ocr(st, report):
    rows=[]
    for doc in report.get("documents",[]):
        q=doc.get("extraction_quality")
        if not q:
            rows.append({"Document":doc.get("declared_type"),"Extraction":"Historical / no Phase 14 record",
                         "Method":"—","Pages/items":"—","Historical OCR confidence":"—"})
            continue
        score=q.get("ocr_mean_confidence")
        rows.append({"Document":doc.get("declared_type"),"Extraction":q.get("observation"),
                     "Method":doc.get("extraction_method","—"),
                     "Pages/items":f"{q.get('units_processed',0)}/{q.get('units_total',0)}",
                     "Historical OCR confidence":f"{score:.1f}%" if score is not None and not str(doc.get("extraction_method","")).startswith("Direct Gemini") else "—"})
    if rows:
        with st.expander("Document analysis details",expanded=True):
            if all(row["Historical OCR confidence"]=="—" for row in rows):
                for row in rows:row.pop("Historical OCR confidence",None)
            st.dataframe(rows,hide_index=True,use_container_width=True)
            st.caption("Direct Gemini processes original pages. Historical extraction metrics, where present, are not verification results.")
# PHASE15_INTEGRATION
