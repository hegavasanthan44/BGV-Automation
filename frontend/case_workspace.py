"""Case-level journey and focused sections; existing authorized actions are retained."""
import pandas as pd
import requests
import streamlit as st
from urllib.parse import quote
from staff_auth import staff_get
from api_client import error_message, get_case, regenerate_link
from journey_panel import render_journey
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
        st.divider()
        left,right=st.columns([3,2])
        with left:
            st.subheader(case["candidate"])
            st.caption(cid+" · "+case["company"]+" · "+case["bgv_type"])
        with right:
            st.caption("Recorded case status")
            if case["closed"]:st.success("Background verification completed — test record")
            elif case["stage"] in ("Closure record needs review","Correction requested","Vendor access revoked","Policy review required"):
                st.warning(case["stage"])
            else:st.info(case["stage"])
        if case["stored_status"]=="Completed" and not case["closed"]:
            st.warning("Stored completion and supporting records are inconsistent; inspect Reports & closure.")
        render_journey(st,p)
        with st.sidebar:
            st.divider()
            sidebar_activity(cid)
        tabs=["Documents","Case details","Vendor","Discrepancies","Reports & closure","Email","Audit history"]
        nav_key="journey_section_"+cid
        destination=st.session_state.pop("journey_destination_"+cid,None)
        if destination in tabs:st.session_state[nav_key]=destination
        if hasattr(st,"segmented_control"):
            section=st.segmented_control("Case sections",tabs,default="Documents",
                key=nav_key,label_visibility="collapsed") or "Documents"
        else:
            section=st.radio("Case sections",tabs,horizontal=True,key=nav_key,label_visibility="collapsed")
        def go_to(destination):
            st.session_state["journey_destination_"+cid]=destination
        if section=="Documents":
            # Policy-assigned vendor is not an editable routing address. The existing
            # backend remains responsible for package approval and dispatch.
            with st.container(border=True):
                a,b,c=st.columns([1.5,2.4,1.4])
                with a:
                    st.caption("Assigned vendor")
                    st.markdown("**"+case["vendor"]+"**")
                    st.caption("From company policy")
                with b:
                    st.caption("Handoff readiness")
                    if case["missing"]:st.warning(f'{len(case["missing"])} mandatory document(s) outstanding')
                    elif not case["submitted"]:st.info("Awaiting candidate submission")
                    elif not case["workflow_current"]:st.info("Awaiting current AI workflow")
                    elif not case["package_current"]:st.info("Awaiting current handoff package")
                    else:st.write(case["stage"])
                with c:
                    st.caption("Next action")
                    st.button("Review vendor handoff",key="goto_vendor_"+cid,use_container_width=True,
                              type="primary",on_click=go_to,args=("Vendor",))
            if case["missing"]:
                st.caption("Missing mandatory labels: "+", ".join(case["missing"]))
            docs=p["documents"]
            from ai_review_panel import render_ai_checklist
            render_ai_checklist(st,p,cid)
            st.divider()
            st.subheader("Inspect a document")
            if docs:
                by_doc={x["document_id"]:x for x in docs}
                key=st.selectbox("Select file to inspect",list(by_doc),
                    format_func=lambda x:by_doc[x]["category"]+" — "+by_doc[x]["filename"],key="p19_doc_"+cid)
                x=by_doc[key]
                st.caption("Extraction: "+x["method"]+" · "+x["quality"])
                table(x["fields"],{"field":"Field","form":"Saved form","document":"Document text",
                    "observation":"Observation","reason":"Reason"},status="Observation")
                if case["submitted"]:
                    from hr_comparison_panel import render_hr_comparison
                    render_hr_comparison(st,cid,key,prefix="case_workspace",expanded=True)
                else:st.info("Private document review becomes available after the candidate finalizes the submission.")
                with st.expander("Technical analysis and upload observations"):
                    st.caption("Historical reviews may use earlier comparison rules.")
                    table(docs,{"category":"Document","filename":"File","provider":"Provider",
                        "category_observation":"Category","matches":"Text matches","differences":"Text differences",
                        "not_comparable":"Not comparable"},status="Category")
                    table(docs,{"category":"Upload slot","filename":"File","upload_detected":"Preflight detected",
                        "filename_hint":"Filename clue","upload_check":"Upload observation"},status="Upload observation")
            else:st.info("No documents uploaded yet.")
        elif section=="Case details":
            st.subheader("Case information")
            registration=get_case(cid)
            submission=registration.get("candidate_submission",{})
            table([{"Field":"Candidate","Value":case["candidate"]},
                   {"Field":"Case reference","Value":cid},{"Field":"Company","Value":case["company"]},
                   {"Field":"BGV type","Value":case["bgv_type"]},{"Field":"Assigned vendor","Value":case["vendor"]},
                   {"Field":"Registered","Value":case["registered"]},
                   {"Field":"Candidate email","Value":registration.get("candidate_email","—")},
                   {"Field":"Recruiter email","Value":registration.get("recruiter_email","—")},
                   {"Field":"Vendor email (registered)","Value":registration.get("vendor_email","—")},
                   {"Field":"Digital form","Value":"Saved" if case.get("form_saved") else "Not saved"},
                   {"Field":"Final submission","Value":submission.get("submitted_at") or "Not submitted"}])
            st.caption("Registered email addresses are not necessarily the approved email route; check Email for actual recipients.")
            a,b,c,d=st.columns(4)
            a.metric("Documents reviewed",f'{case["reviewed"]}/{case["documents"]}')
            b.metric("Missing mandatory labels",len(case["missing"]))
            c.metric("Vendor items passed",f'{case["vendor_passed"]}/{case["vendor_total"]}')
            d.metric("Workflow","Current" if case["workflow_current"] else "Awaiting / stale")
            st.write("Latest workflow:",p.get("workflow",{}).get("saved_at") or "Not recorded")
            st.write("Current case stage:",case["stage"])
        elif section=="Discrepancies":
            from correction_panel import render_correction_panel
            render_correction_panel(case_id=cid)
        elif section=="Vendor":
            st.subheader("Assigned vendor")
            st.write(case["vendor"],"·",case["company"],"·",p["vendor_stage"])
            if not case["package_current"]:
                st.warning("A current package is required. Any earlier vendor results are historical.")
            table(p["vendor_items"],{"kind":"Type","label":"Item","status":"Human result","comment":"Vendor comment"},status="Human result")
            from closure_panel import render_closure_panel
            render_closure_panel(case_id=cid,section="vendor")
            if p["routing_mode"]=="legacy_test" and not p.get("original_vendor_mode"):
                if st.checkbox("Show legacy manual handoff controls",key="show_legacy_vendor_"+cid):
                    from vendor_panel import render_vendor_panel
                    render_vendor_panel(case_id=cid)
            st.button("Open reports & closure",key="goto_reports_"+cid,on_click=go_to,args=("Reports & closure",))
        elif section=="Email":
            st.subheader("Case communication")
            if p.get("original_vendor_mode"):
                st.write("Candidate/recruiter routing:",p["routing_mode"].replace("_"," "))
                if p["routing_mode"].startswith("original_case"):
                    st.caption("Private candidate invitations, reminders, vendor handoffs and signed-report requests go only to their authorized recipients. The registered recruiter receives separate status emails. CC is intentionally blank; look for the recruiter notification rows below.")
                else:
                    st.caption("Original vendor invitation and signed-report request use the HR-approved registered vendor email, with no CC.")
            else:
                st.write("Routing mode:",p["routing_mode"].replace("_"," "))
            table(p["messages"],{"event":"Event","subject":"Subject","to":"To","cc":"CC","status":"Status","updated_at":"Updated (IST)"},status="Status")
            st.caption("Sent indicates Gmail acceptance, not confirmed delivery.")
            with st.expander("Candidate access and manual communication"):
                st.caption("Rotating a private link invalidates the previous one. Only use for recovery.")
                if not case["submitted"]:
                    if p["agent_enrolled"]:
                        st.info("Managed case: use the invitation sent to the authorized registered inbox. Avoid rotating the link during automation.")
                    elif st.button("Generate / replace private candidate link",key="rotate_"+cid):
                        st.session_state["rotated_link"]={"case_id":cid,**regenerate_link(cid)}
                    rotated=st.session_state.get("rotated_link",{})
                    if rotated.get("case_id")==cid:st.code(rotated["candidate_link"],language=None)
                if not p["routing_mode"].startswith("original_case") and st.checkbox("Show manual email controls",key="manual_email_"+cid):
                    from email_panel import render_email_panel
                    render_email_panel(case_id=cid)
        elif section=="Audit history":
            st.subheader("Case activity")
            table(p["timeline"],{"time":"Time (IST)","module":"Module","event":"Activity","status":"Recorded state","actor":"Recorded by"})
            st.caption("Most recent 200 saved activities, including HR notes. This is not a complete immutable audit log.")
            st.subheader("Agent execution")
            table(p.get("agent_jobs",[]),{"action":"Task","state":"State","attempts":"Attempts","detail":"Outcome","updated_at":"Updated (IST)"},status="State")
            if not p["agent_enrolled"]:
                st.warning("Legacy case has not been enrolled. Use advanced controls in Monitoring & Reports.")
        elif section=="Reports & closure":
            r=p["signed_report"]
            if r:
                st.write("Stored signed report:",r["filename"])
                st.caption("Stored: "+str(r["stored_at"]))
            elif p["signed_report_record_missing"]:
                st.warning("Signed report reference exists but matching metadata is missing.")
            from closure_panel import render_closure_panel
            render_closure_panel(case_id=cid,section="reports")
            st.divider()
            st.subheader("Consolidated case report")
            st.caption("Includes saved progress, document observations, corrections, vendor results, signed-report metadata, communication and timeline.")
            detail=st.checkbox("Include candidate name, comparison values, filenames and free-text vendor comments",key="p19_details_"+cid)
            consent=st.checkbox("I confirm this report contains synthetic test data only and is authorized for local export.",key="p19_export_"+cid)
            st.caption("Email addresses, access links, document bytes and message bodies are excluded. Default export omits detailed values.")
            if consent:
                if st.button("Prepare PDF report",key="p19_prepare_"+cid):
                    r=fetch(path+"/pdf",params={"confirm":True,"include_details":detail})
                    st.download_button("Download consolidated BGV report",data=r.content,file_name="BGV_Case_Summary_TEST.pdf",mime="application/pdf",key="p19_report_"+cid)
            st.caption("Report generation does not change candidate or vendor records.")
        if any(p["limits"].get(k) for k in ("corrections_truncated","messages_truncated","reports_truncated")):
            st.warning("One or more history sections are limited to their latest 200 records.")
    except requests.RequestException as exc:
        st.error(error_message(exc))
