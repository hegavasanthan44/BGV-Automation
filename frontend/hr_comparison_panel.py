"""Staff-only comparison interpretations; separate from the AI report."""
import requests
from staff_auth import staff_request
from api_client import error_message

BASE="http://127.0.0.1:8000"

def render_hr_comparison(st,cid,did,*,prefix="hr",expanded=False):
    path=f"/review/cases/{cid}/documents/{did}"
    key=f"{prefix}_hr_{cid}_{did}"
    cache_key=f"_{prefix}_hr_original"
    notice_key=f"_{prefix}_hr_notice"
    with st.expander("HR Comparison Review",expanded=expanded):
        st.caption("Record how the evidence is interpreted after inspection. This does not change Gemini's original observations, AI colors, or the BGV decision.")
        try:
            r=staff_request("GET",BASE+path+"/hr-comparison",timeout=30)
            r.raise_for_status();state=r.json()
        except requests.RequestException as exc:
            st.warning(error_message(exc));return
        notice=st.session_state.get(notice_key)
        if notice and notice[0:2]==(cid,did):
            st.success(notice[2])
            st.session_state.pop(notice_key,None)
        token=state.get("evidence_key")
        cache_identity=(cid,did,token)
        cached=st.session_state.get(cache_key)
        if cached and cached["identity"]!=cache_identity:
            st.session_state.pop(cache_key,None);cached=None
        if state.get("original_available"):
            st.caption("Inspect the original privately. Download only on an authorized device; do not forward the document or add ID numbers to comments.")
            if st.button("Load original document",key=key+"_load"):
                try:
                    raw=staff_request("GET",BASE+path+"/original",timeout=60)
                    raw.raise_for_status()
                    # The server supplies a fixed safe extension, never the candidate's filename.
                    disposition=raw.headers.get("Content-Disposition","")
                    extension=next((ext for ext in (".pdf",".png",".jpg",".jpeg") if disposition.endswith("original"+ext)),None)
                    if extension is None:
                        st.error("Unexpected document format.");return
                    cached={"identity":cache_identity,"filename":"original"+extension,"data":raw.content}
                    st.session_state[cache_key]=cached
                except requests.RequestException as exc:
                    st.error(error_message(exc))
            if cached:
                st.download_button("Download original for inspection",data=cached["data"],
                                   file_name=cached["filename"],mime="application/octet-stream",
                                   key=key+"_download")
                if st.button("Clear loaded file",key=key+"_clear"):
                    st.session_state.pop(cache_key,None);st.rerun()
        current=state.get("current_reviews",[])
        if current:
            st.markdown("**Current HR interpretations**")
            st.dataframe([{"Field":x["field"].replace("_"," ").title(),"HR observation":x["outcome"],
                           "Reviewer":x["reviewer"],"Recorded":x["created_at"],"Comment":x["comment"]}
                          for x in current],hide_index=True,use_container_width=True)
            if any(x["outcome"]=="HR-reviewed text differs" for x in current):
                st.warning("An HR-reviewed text difference is recorded. Use Document Corrections only if a correction is actually appropriate; no email is sent here.")
        if not state.get("can_record"):
            st.info(state.get("read_only_reason") or "HR review is read-only for this case.")
        elif not state.get("fields"):
            st.info("No eligible name or date ambiguity is available under the current comparison rules. Other findings require ordinary human inspection.")
        else:
            lookup={x["field"]:x for x in state["fields"]}
            field=st.selectbox("Field to review",list(lookup),format_func=lambda f:lookup[f]["label"],key=key+"_field")
            opt=lookup[field]
            st.dataframe([{"Saved BGV form":opt["form_value"],"Gemini-read text":opt["document_value"],
                           "AI observation":opt["ai_observation"],"Reason":opt["ai_reason"]}],
                         hide_index=True,use_container_width=True)
            choices={x["id"]:x["label"] for x in opt["choices"]}
            with st.form(key+f"_{field}_{str(token)[:12]}_{opt.get('prior_event_id') or 'first'}"):
                decision=st.radio("HR interpretation",list(choices),format_func=choices.get,index=None)
                comment=st.text_area("Review comment (required)",max_chars=1000,
                                     placeholder="What evidence supports your interpretation? Do not enter identity numbers.")
                inspected=st.checkbox("I inspected the original document and the saved BGV form and confirm this interpretation.")
                submit=st.form_submit_button("Save HR observation",type="primary")
            if submit:
                if not decision or not inspected or len(comment.strip())<5:
                    st.warning("Choose an interpretation, inspect both sources, confirm your review and enter a brief evidence-based comment.")
                else:
                    try:
                        response=staff_request("POST",BASE+path+"/hr-comparison",timeout=30,json={
                            "evidence_key":token,"prior_event_id":opt.get("prior_event_id"),
                            "field":field,"decision":decision,"comment":comment,
                            "inspected":bool(inspected)})
                        response.raise_for_status()
                        st.session_state[notice_key]=(cid,did,response.json()["message"])
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(error_message(exc))
        if state.get("history"):
            st.markdown("**Recent HR review history**")
            st.dataframe([{"Field":h["field"].replace("_"," ").title(),
                        "Interpretation":h["decision_label"],"Observation":h["outcome"],
                        "Reviewer":h["reviewer"],"Recorded":h["created_at"],
                        "Evidence":"Current version" if h["evidence_current"] else "Historical — evidence changed",
                        "Comment":h["comment"]} for h in state["history"]],
                        hide_index=True,use_container_width=True)
            st.caption("The journal retains earlier observations. A new document, form revision or AI reanalysis does not inherit old interpretations.")
