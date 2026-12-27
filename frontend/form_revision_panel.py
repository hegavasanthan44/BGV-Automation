"""Staff form revision controls; no candidate identity resolution or clearance."""
def render_form_revision(st,p,cid,path,staff_post):
    data=p.get("form_revision") or {}
    fields={x["field"]:x for x in data.get("fields",[])}
    st.subheader("BGV form field correction")
    st.caption("Use this only if the submitted form is wrong, not to make a valid document agree with incorrect information.")
    if p.get("can_request") and fields:
        field=st.selectbox("Field requiring form correction",list(fields),format_func=lambda x:fields[x]["label"],key="p17_field_"+cid)
        detail=fields[field]
        st.write("Saved form value:",detail["saved_value"])
        st.write("Reported differences in:",", ".join(detail["documents"]))
        key=cid+field+data["form_digest"]+str(p.get("fingerprint"))
        with st.form("p17_form_"+key):
            reason=st.text_area("Form Correction Reason",
                value="Please inspect the saved "+detail["label"]+" and correct it only if the submitted form is wrong.",max_chars=500)
            ok=st.checkbox("I inspected the source and saved form, confirmed this field needs correction, and authorize a test correction notice and revocation of prior vendor access.")
            send=st.form_submit_button("Approve Form Correction",type="primary")
        if send:
            if not ok or not reason.strip():st.error("Confirm authorization and a specific reason.")
            else:
                response=staff_post(path+"/request",json={"synthetic_only":True,"human_reviewed":True,
                    "form_field":field,"form_digest":data["form_digest"],"fingerprint":p["fingerprint"],"reason":reason},timeout=30)
                response.raise_for_status();st.rerun()
    elif not fields:st.info("No supported current field differences available for form revision.")
    else:st.info("Wait for an eligible fresh package and confirm test email automation.")
    history=[x for x in p.get("history",[]) if x.get("form_revision")]
    if history:
        st.markdown("**Form revision history**")
        by_id={x["request_id"]:x for x in history}
        selected=st.selectbox("Form revision",list(by_id),format_func=lambda x:by_id[x]["form_revision"]["field"]+" — "+by_id[x]["state"],key="p17_history_"+cid)
        item=by_id[selected];m=item["form_revision"]
        st.write("Original value:",m["old_value"])
        st.write("Revised value:",m["new_value"] or "Awaiting candidate")
        st.write("Test notification:",item.get("email_status"))
        if m["first_run"]:
            st.caption("First workflow retained: "+m["first_run"]+" · "+m["first_run_at"])
            rows=[{"Document":c["document"],**r} for c in m["comparisons"] for r in c["rows"]]
            if rows:st.dataframe(rows,hide_index=True,use_container_width=True)
            st.caption("Historical text observations only. Current package needs fresh approval.")
        else:st.info("Waiting for the first post-revision workflow.")
# PHASE19_INTEGRATION
