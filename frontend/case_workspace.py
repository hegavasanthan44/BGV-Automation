"""Professional recruiter case workspace. Read-only; existing action pages are retained."""
import pandas as pd
import requests
import streamlit as st
from urllib.parse import quote
from staff_auth import staff_get
from api_client import error_message, get_case, regenerate_link
BASE="http://127.0.0.1:8000/case-workspace"

def fetch(path,**kwargs):
    r=staff_get(BASE+path,timeout=60,**kwargs);r.raise_for_status();return r

def color_status(value):
    if value in ("Text match","Passed","Sent","Succeeded","Background verification completed","Category match","Match — category only","Uploaded"):
        return "background-color:#DCFCE7;color:#14532D;font-weight:600"
    if value in ("Text differs","Mismatch","Failed","Closure record needs review","Unreadable"):
        return "background-color:#FEE2E2;color:#991B1B;font-weight:600"
    if value in ("Pending","Not assigned","Not analyzed","Not comparable","Needs clarification","Needs review","Requested","Uncertain - inspect Sent","Correction requested","Review required","Filename warning","Unknown — manual inspection required"):
        return "background-color:#FEF3C7;color:#854D0E;font-weight:600"
    return ""

def table(records,columns=None,status=None):
    if not records:st.info("No records available.");return
    df=pd.DataFrame(records)
    if columns:df=df.reindex(columns=list(columns)).rename(columns=columns)
    if status and status in df.columns:
        styler=df.style
        if hasattr(styler,"map"):styler=styler.map(color_status,subset=[status])
        else:styler=styler.applymap(color_status,subset=[status])
        st.dataframe(styler,hide_index=True,use_container_width=True)
    else:st.dataframe(df,hide_index=True,use_container_width=True)

def filter_cases(cases, prefix):
    a,b,c=st.columns([1,1,2])
    company=a.selectbox("Company",["All companies"]+sorted({x["company"] for x in cases}),key=prefix+"_company")
    stage=b.selectbox("Stage",["All stages"]+sorted({x["stage"] for x in cases}),key=prefix+"_stage")
    search=c.text_input("Search candidate or case ID",key=prefix+"_search").strip().casefold()
    return [x for x in cases if (company=="All companies" or x["company"]==company)
        and (stage=="All stages" or x["stage"]==stage)
        and (not search or search in (x["candidate"]+" "+x["case_id"]).casefold())]

def render_dashboard():
    st.title("Overview")
    st.caption("Case pipeline, document collection and verification progress")
    cases=fetch("/overview").json()["cases"]
    if not cases:
        st.info("No cases registered. Create your first BGV case.");return
    filtered=filter_cases(cases,"overview")
    a,b,c,d=st.columns(4)
    a.metric("Total cases",len(filtered));b.metric("Completed",sum(x["closed"] for x in filtered))
    c.metric("Open cases",sum(not x["closed"] for x in filtered))
    d.metric("Active corrections",sum(x["correction_pending"] for x in filtered))
    if not filtered:st.info("No matching cases.");return
    groups={}
    for x in filtered:
        g=groups.setdefault(x["company"],{"Completed":0,"Open":0})
        g["Completed" if x["closed"] else "Open"]+=1
    left,right=st.columns(2)
    with left:
        st.subheader("Company workload")
        st.bar_chart(pd.DataFrame.from_dict(groups,orient="index"),color=["#14957b","#3976bb"])
    with right:
        st.subheader("Case pipeline")
        st.bar_chart(pd.Series([x["stage"] for x in filtered]).value_counts(),color="#3976bb")
    st.subheader("Recent cases")
    table(filtered[:12],{"candidate":"Candidate","company":"Company","bgv_type":"BGV type","vendor":"Vendor",
        "stage":"Stage","documents":"Uploads","reviewed":"Reviewed"},status="Stage")
    options={x["case_id"]:x for x in filtered}
    cid=st.selectbox("Open a case",list(options),format_func=lambda x:options[x]["candidate"]+" | "+options[x]["company"],key="overview_open")
    if st.button("Open case workspace",type="primary",key="dashboard_open"):
        st.session_state["open_case_request"]=cid
        st.session_state["nav_request"]="BGV Cases"
        st.rerun()

@st.fragment(run_every="15s")
def sidebar_activity(cid):
    st.subheader("Case activity")
    try:
        p=fetch("/cases/"+quote(cid,safe="")).json()
    except requests.RequestException:
        st.caption("Case activity temporarily unavailable.");return
    case=p["case"]
    st.caption(case["candidate"]+" · "+case["company"])
    st.write("Agent: "+("Enabled" if p["agent_enabled"] else "Paused / not enrolled"))
    for event in p["timeline"][:8]:
        st.markdown("**"+event["module"]+" · "+event["status"]+"**")
        st.text(event["event"])
        st.caption(str(event["time"]))
    if not p["timeline"]:st.caption("No activity recorded.")

def render_case_workspace():
    st.title("BGV cases")
    st.caption("One workspace for every case — review, corrections, vendor actions and reporting.")
    try:
        cases=fetch("/overview").json()["cases"]
        if not cases:st.info("No registered cases.");return
        requested=st.session_state.pop("open_case_request",None)
        if requested:
            for key in ("cases_company","cases_stage","cases_search","workspace_case"):
                st.session_state.pop(key,None)
            st.session_state["workspace_case"]=requested
        filtered=filter_cases(cases,"cases")
        if not filtered:st.info("No matching cases.");return
        by_id={x["case_id"]:x for x in filtered}
        if st.session_state.get("workspace_case") not in by_id:
            st.session_state["workspace_case"]=next(iter(by_id))
        cid=st.selectbox("Select candidate",list(by_id),format_func=lambda x:by_id[x]["candidate"]+" | "+by_id[x]["company"]+" | "+x,key="workspace_case")
        with st.expander("Case register",expanded=False):
            table(filtered,{"candidate":"Candidate","company":"Company","vendor":"Vendor","stage":"Stage","registered":"Registered"},status="Stage")
        path="/cases/"+quote(cid,safe="")
        p=fetch(path).json();case=p["case"]
        st.divider();st.subheader(case["candidate"])
        st.write(case["company"],"·",case["bgv_type"],"·",case["vendor"])
        st.code(cid,language=None)
        if case["closed"]:st.success("Background verification completed — test record")
        elif case["stage"] in ("Closure record needs review","Correction requested","Vendor access revoked"):st.warning(case["stage"])
        else:st.info(case["stage"])
        if case["stored_status"]=="Completed" and not case["closed"]:st.warning("Stored completion and supporting records are inconsistent; inspect Vendor Closure.")
        a,b,c,d=st.columns(4)
        a.metric("Documents reviewed",f'{case["reviewed"]}/{case["documents"]}')
        b.metric("Missing mandatory labels",len(case["missing"]))
        c.metric("Vendor items passed",f'{case["vendor_passed"]}/{case["vendor_total"]}')
        d.metric("Workflow", "Current" if case["workflow_current"] else "Awaiting / stale")
        steps=[("Registered",True),("Form saved",case.get("form_saved",False)),("Submitted",case["submitted"]),("Workflow",case["workflow_current"]),
               ("Package",case["package_current"]),("Signed report",case["signed_report_recorded"]),("Closed",case["closed"])]
        cols=st.columns(len(steps))
        for col,(name,ok) in zip(cols,steps):
            with col:
                if ok:st.success("✓ "+name)
                else:st.caption("○ "+name)
        with st.sidebar:
            st.divider()
            sidebar_activity(cid)
        if case["missing"]:st.warning("Missing mandatory upload labels: "+", ".join(case["missing"]))
        st.caption("Each milestone is a saved activity, not a verification decision. Approved sharing and independent human checks still apply.")
        section=st.radio("Case sections",["Documents & AI","Corrections","Vendor & closure","Activity & email","Reports"],
                         horizontal=True,key="workspace_section_"+cid,label_visibility="collapsed")
        if section=="Documents & AI":
            docs=p["documents"]
            from ai_review_panel import render_ai_checklist
            render_ai_checklist(st,p,cid)
            st.divider()
            st.subheader("Inspect saved document observations")
            if docs:
                with st.expander("Technical analysis and upload observations"):
                    st.caption("Historical reviews may use earlier comparison rules.")
                    if not case["package_current"]:st.caption("Saved vendor entries are historical until the current package is verified.")
                    table(docs,{"category":"Document","filename":"File","provider":"Provider","category_observation":"Category","matches":"Text matches",
                               "differences":"Text differences","not_comparable":"Not comparable","vendor_state":"Vendor entry"},status="Category")
                    table(docs,{"category":"Upload slot","filename":"File","upload_detected":"Preflight detected",
                        "filename_hint":"Filename clue","upload_check":"Upload observation"},status="Upload observation")
                by_doc={x["document_id"]:x for x in docs}
                key=st.selectbox("Inspect document fields",list(by_doc),format_func=lambda x:by_doc[x]["category"]+" — "+by_doc[x]["filename"],key="p19_doc_"+cid)
                x=by_doc[key]
                st.write("Extraction method:",x["method"]," · Quality:",x["quality"])
                table(x["fields"],{"field":"Field","form":"Saved form","document":"Extracted value","observation":"Observation","reason":"Reason"},status="Observation")
                st.caption("Text matches do not establish authenticity or identity. Missing values may reflect extraction limitations.")
        elif section=="Corrections":
            from correction_panel import render_correction_panel
            render_correction_panel(case_id=cid)
        elif section=="Vendor & closure":
            st.write("Recorded vendor stage:",p["vendor_stage"])
            if not case["package_current"]:st.warning("Package is not current; any saved vendor results below must be treated as historical until reviewed.")
            table(p["vendor_items"],{"kind":"Type","label":"Item","status":"Human result","comment":"Vendor comment"},status="Human result")
            r=p["signed_report"]
            if r:
                st.write("Stored signed report:",r["filename"]);st.write("Stored:",r["stored_at"]);st.code(r["sha256"],language=None)
            elif p["signed_report_record_missing"]:st.warning("Signed report reference exists but matching report metadata is missing.")
            else:st.info("No signed report associated with current closure.")
            if p["closed_at"]:st.write("Recorded closure:",p["closed_at"]," · Staff:",p["closed_by"])
            st.divider()
            from closure_panel import render_closure_panel
            render_closure_panel(case_id=cid)
            if p["routing_mode"]=="legacy_test":
                with st.expander("Legacy manual vendor handoff"):
                    if st.checkbox("Show manual handoff controls",key="show_legacy_vendor_"+cid):
                        from vendor_panel import render_vendor_panel
                        render_vendor_panel(case_id=cid)
        elif section=="Activity & email":
            st.write("Routing mode:",p["routing_mode"].replace("_"," "))
            table(p["messages"],{"event":"Event","subject":"Subject","to":"To","cc":"CC","status":"Status","updated_at":"Updated (IST)"},status="Status")
            st.caption("Sent indicates Gmail acceptance, not confirmed delivery.")
            st.subheader("Agent execution")
            table(p.get("agent_jobs",[]),{"action":"Task","state":"State","attempts":"Attempts","detail":"Outcome","updated_at":"Updated (IST)"},status="State")
            if not p["agent_enrolled"]:st.warning("Legacy case has not been enrolled. Use advanced controls in Monitoring & Reports.")
            st.subheader("Activity timeline")

            table(p["timeline"],{"time":"Time (IST)","module":"Module","event":"Activity","status":"Recorded state"})
            st.caption("Most recent 200 recorded activity entries. This is not a complete immutable audit log.")
            with st.expander("Candidate access and manual communication"):
                st.caption("Automatic invitations use a managed private link. Rotating an existing link invalidates the previous one and may stop automatic reminders; only use for recovery.")
                if not case["submitted"]:
                    if p["agent_enrolled"]:
                        st.info("Managed case: use the invitation from the authorized test inbox. Avoid rotating the link during automation.")
                    elif st.button("Generate / replace private candidate link",key="rotate_"+cid):
                        st.session_state["rotated_link"]={"case_id":cid,**regenerate_link(cid)}
                    rotated=st.session_state.get("rotated_link",{})
                    if rotated.get("case_id")==cid:
                        st.code(rotated["candidate_link"],language=None)
                if st.checkbox("Show manual email controls",key="manual_email_"+cid):
                    from email_panel import render_email_panel
                    render_email_panel(case_id=cid)
        elif section=="Reports":
            st.subheader("Consolidated case report")
            st.write("Includes progress, document observations, corrections, vendor results, signed-report metadata, communication history and timeline.")
            detail=st.checkbox("Include candidate name, comparison values, filenames and free-text vendor comments",key="p19_details_"+cid)
            consent=st.checkbox("I confirm this report contains synthetic test data only and is authorized for local export.",key="p19_export_"+cid)
            st.caption("Email addresses, access links, document bytes and message bodies are not included. Default export omits detailed values.")
            if consent:
                if st.button("Prepare PDF report",key="p19_prepare_"+cid):
                    r=fetch(path+"/pdf",params={"confirm":True,"include_details":detail})
                    st.download_button("Download consolidated BGV report",data=r.content,file_name="BGV_Case_Summary_TEST.pdf",mime="application/pdf",key="p19_report_"+cid)
            st.caption("Export is a fresh saved snapshot; report generation does not change candidate or vendor records.")
        if any(p["limits"].get(k) for k in ("corrections_truncated","messages_truncated","reports_truncated")):
            st.warning("One or more history sections are limited to their latest 200 records.")
    except requests.RequestException as exc:
        st.error(error_message(exc))
