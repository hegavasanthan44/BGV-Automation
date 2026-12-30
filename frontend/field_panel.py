"""Staff-only detailed text observations. No automatic case decision."""
def render_field_comparison(st,result):
    if not result.get("field_comparison_version"):
        st.caption("Historical document review. Phase 15 comparisons appear on newly analyzed documents.")
        return
    st.markdown("**Field-level text comparison — "+result.get("field_comparison_profile","Company")+"**")
    rows=result.get("comparisons",[])
    counts=result.get("field_status_counts",{})
    a,b,c=st.columns(3)
    a.metric("Text matches",counts.get("Text match",0))
    b.metric("Text differences",counts.get("Text differs",0))
    c.metric("Not comparable",sum(v for k,v in counts.items() if k not in ("Text match","Text differs")))
    if rows:
        table=[{"Field": row["field"].replace("_"," ").title(),
                "Saved form": row["form_value"] or "—",
                "Document text": row["document_value"] or "—",
                "Observation":row["status"],"Reason":row["reason"],
                "Evidence":row["evidence_source"]} for row in rows]
        # Values are plain text in Streamlit's dataframe, not HTML.
        st.dataframe(table,hide_index=True,use_container_width=True)
    else:
        st.info("No configured text comparison for this document category. Inspect the original.")
    st.caption("Text match/difference is not a verification result. Missing or ambiguous values may reflect document readability or extraction limits.")

def render_field_report(st,report):
    summary=report.get("field_comparison_summary")
    if not summary:
        st.caption("Historical workflow: no Phase 15 field summary. New analyses use the current comparison rules.")
        return
    counts=summary["counts"]
    with st.expander("Field-level comparison report",expanded=True):
        a,b,c,d=st.columns(4)
        a.metric("Documents with comparisons",summary["documents_with_phase15"])
        b.metric("Text matches",counts.get("Text match",0))
        c.metric("Text differences",counts.get("Text differs",0))
        d.metric("Not comparable",sum(v for k,v in counts.items() if k not in ("Text match","Text differs")))
        if summary["documents_without_phase15"]:
            st.info(str(summary["documents_without_phase15"])+" historical review(s) do not have field comparison counts.")
        rows=[]
        for doc in report.get("documents",[]):
            x=doc.get("field_status_counts")
            rows.append({"Document":doc["declared_type"],
                         "Matches":x.get("Text match",0) if x is not None else "—",
                         "Differences":x.get("Text differs",0) if x is not None else "—",
                         "Other observations":", ".join(k+": "+str(v) for k,v in x.items()
                                                        if v and k not in ("Text match","Text differs")) or "—" if x is not None else "Historical review",
                         "Differing fields":", ".join(doc.get("differing_fields",[])) or "—"})
        if rows:st.dataframe(rows,hide_index=True,use_container_width=True)
        st.caption("These are counts of field observations, not document or candidate pass rates. View an individual document for the saved form and extracted values.")
