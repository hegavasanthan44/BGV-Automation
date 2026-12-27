"""Staff-only discrepancy view and draft authorization UI."""
import csv
import io

def csv_report(cid,documents):
    # Quote all cells and neutralize spreadsheet formula starters.
    def safe(value):
        text=str(value if value is not None else "")
        return "'"+text if text.lstrip().startswith(("=","+","-","@")) or text.startswith(("\t","\r","\n")) else text
    out=io.StringIO(newline="")
    writer=csv.writer(out,quoting=csv.QUOTE_ALL)
    writer.writerow(["Case ID (test environment)","Document category","Filename","Category observation",
                     "Field","Field observation","Suggested action","Purpose"])
    for doc in documents:
        s=doc.get("discrepancy") or {}
        fields=s.get("fields") or {"—":"No configured field comparison"}
        for key,status in fields.items():
            writer.writerow([safe(v) for v in (cid,doc.get("type"),doc.get("filename"),s.get("category"),
                key.replace("_"," "),status,s.get("kind"),"Test environment; human inspection required")])
    return out.getvalue().encode("utf-8-sig")

def render_discrepancies(st,p,cid):
    docs=p.get("documents",[])
    if not docs:return
    summaries=[d.get("discrepancy") or {} for d in docs]
    st.subheader("Discrepancy report")
    a,b,c=st.columns(3)
    a.metric("Replacement candidates",sum(x.get("kind")=="Replacement candidate" for x in summaries))
    b.metric("Review first",sum(x.get("kind")=="Review first" for x in summaries))
    c.metric("Reported text differences",sum(x.get("text_differences",0) for x in summaries))
    st.dataframe([{"Document":d["type"],"Filename":d["filename"],"Text differences":s.get("text_differences",0),
        "Not comparable":s.get("not_comparable",0),"Suggested action":s.get("kind","Unavailable")}
        for d,s in zip(docs,summaries)],hide_index=True,use_container_width=True)
    st.caption("Drafts use saved AI observations. Check whether the reference form or the document is wrong before requesting replacement. No automatic rejection or email.")
    export=st.checkbox("Confirm test-data discrepancy report export",key="p16_export_"+cid)
    st.download_button("Download discrepancy CSV",csv_report(cid,docs),
        file_name="BGV_Discrepancy_Report_TEST.csv",mime="text/csv",disabled=not export,key="p16_csv_"+cid)

def render_correction_authorization(st,p,cid,path,staff_post):
    documents={d["document_id"]:d for d in p["documents"]}
    order={"Replacement candidate":0,"Review first":1,"No reported text difference":2}
    options=sorted(documents,key=lambda x:order.get(documents[x].get("discrepancy",{}).get("kind"),3))
    doc=st.selectbox("Document requiring replacement",options,
        format_func=lambda x:documents[x]["type"]+" — "+documents[x]["filename"],
        key="p16_document_"+cid)
    summary=documents[doc].get("discrepancy") or {}
    if not summary.get("review_digest"):
        st.warning("Refresh the current review before authorizing correction.");return
    st.markdown("**Suggested action: "+summary.get("kind","Review first")+"**")
    if summary.get("fields"):
        st.dataframe([{"Field":k.replace("_"," ").title(),"Observation":v}
                      for k,v in summary["fields"].items()],hide_index=True,use_container_width=True)
    if summary.get("kind")=="No reported text difference":
        st.info("No automated text difference was reported. Only request replacement if you have independently inspected the original and identified a reason.")
    else:
        st.caption("The prefilled reason is a draft. Verify the original and edit it as needed. If the saved form is wrong, do not ask the candidate to alter valid evidence.")
    version=summary["review_digest"]+str(p.get("fingerprint") or "")
    with st.form("p16_form_"+cid+"_"+doc+"_"+version):
        reason=st.text_area("Correction Reason Shown to Candidate",value=summary.get("draft",""),
            max_chars=500,key="p16_reason_"+cid+"_"+doc+"_"+version)
        ok=st.checkbox("I inspected the exact document and saved form, confirmed a replacement is appropriate, and authorize this test correction. Revoke old vendor access and require fresh approval.")
        submit=st.form_submit_button("Approve Correction Request",type="primary")
    if submit:
        if not ok or not reason.strip():
            st.error("Confirm human authorization and a specific reason.")
        else:
            response=staff_post(path+"/request",json={"synthetic_only":True,"human_reviewed":True,
                "document_id":doc,"fingerprint":p["fingerprint"],"review_digest":summary["review_digest"],
                "reason":reason},timeout=30)
            response.raise_for_status()
            st.rerun()

def render_correction_history(st,p,cid):
    history=p.get("history",[])
    if not history:return
    st.markdown("**Original vs. replacement review**")
    by_id={r["request_id"]:r for r in history}
    selected=st.selectbox("Correction request",list(by_id),format_func=lambda x:by_id[x]["document_type"]+" — "+by_id[x]["state"],
                          key="p16_history_"+cid)
    item=by_id[selected];comparison=item.get("comparison") or {}
    st.write(comparison.get("snapshot","Historical request"))
    if comparison.get("reviewed_at"):st.caption("First replacement review: "+comparison["reviewed_at"]+" · "+str(comparison.get("source")))
    if not comparison.get("rows"):
        st.caption(comparison.get("state","No comparison available yet."))
    else:
        st.write("Category:",str(comparison.get("before_category"))+" → "+str(comparison.get("after_category")))
        a,b,c=st.columns(3)
        a.metric("Differences now match",comparison.get("now_match") if comparison.get("now_match") is not None else "N/A")
        b.metric("New text differences",comparison.get("new_differences") if comparison.get("new_differences") is not None else "N/A")
        c.metric("Remaining text differences",comparison.get("remaining_differences",0))
        st.dataframe(comparison["rows"],hide_index=True,use_container_width=True)
        st.caption(comparison.get("state",""))
    if comparison.get("current_review"):
        x=comparison["current_review"]
        st.caption("Current replacement review (may differ from the retained first review): "+
                   str(x.get("text_differences",0))+" text differences, "+str(x.get("not_comparable",0))+" not comparable.")
    st.caption("Text changes are observations only. The new vendor package still requires human approval and independent verification.")
# PHASE19_INTEGRATION
