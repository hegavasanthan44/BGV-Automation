"""Unified read-only dashboard for the existing Streamlit recruiter app."""
from staff_auth import staff_get
from datetime import date, timedelta
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from api_client import error_message

API="http://127.0.0.1:8000/monitoring"
PALETTE=["#1D4ED8","#0F766E","#D97706","#64748B","#7C3AED","#B91C1C"]
def api(path,params=None,binary=False):
    r=staff_get(API+path,params=params,timeout=90);r.raise_for_status()
    return r.content if binary else r.json()

def plot_counts(data,title,horizontal=False):
    st.subheader(title)
    if not data or not any(data.values()):
        st.caption("No matching records.")
        return
    df=pd.DataFrame({"Category":list(data),"Count":list(data.values())})
    fig=px.bar(df,x="Count" if horizontal else "Category",y="Category" if horizontal else "Count",
        color="Category",orientation="h" if horizontal else "v",color_discrete_sequence=PALETTE,text="Count")
    fig.update_layout(showlegend=False,margin=dict(l=10,r=20,t=10,b=15),height=320,
                      xaxis_title=None,yaxis_title=None)
    fig.update_traces(textposition="auto")
    st.plotly_chart(fig,use_container_width=True)

def show_rows(rows,cols=None):
    if not rows:
        st.info("No matching records.")
        return
    df=pd.DataFrame(rows)
    if cols:
        df=df[[c for c in cols if c in df.columns]]
    st.dataframe(df,use_container_width=True,hide_index=True)

def metric(area,label,value):
    area.metric(label,"N/A" if value is None else value)

def render_monitoring_panel():
    st.header("BGV Automation Control Center")
    st.caption("Management Reporting · Test environment · IST timestamps")
    st.warning("Document observations, Gmail acceptance and vendor responses do not indicate candidate clearance. No workflow is triggered from this page.")
    try:
        opts=api("/options")
        st.button("Refresh dashboard",key="monitor_refresh")
        f1,f2,f3=st.columns(3)
        bgv=f1.selectbox("BGV type",["All"]+opts["bgv_types"],key="monitor_type")
        vendor=f2.selectbox("Vendor",["All"]+opts["vendors"],key="monitor_vendor")
        stage=f3.selectbox("Monitoring stage",["All"]+opts["stages"],key="monitor_stage")
        params={k:v for k,v in [("bgv_type",bgv),("vendor",vendor),("stage",stage)] if v!="All"}
        if st.checkbox("Filter by case registration date (IST)",key="monitor_date_enabled"):
            d1,d2=st.columns(2)
            start=d1.date_input("From",value=date.today()-timedelta(days=30),key="monitor_start")
            end=d2.date_input("To",value=date.today(),key="monitor_end")
            if start>end:
                st.error("From date must not be after To date.");return
            params.update(start=start.isoformat(),end=end.isoformat())
        st.caption("Date filter selects cases by registration date; all current and historical records for those cases are counted.")
        data=api("/overview",params)
        s=data["summary"]
        agent=data["agent"]
        st.caption("Snapshot: "+data["generated_at"]+" · Global automation: "+("Enabled" if agent["enabled"] else "Paused")+
                   " · Worker: "+("Recently seen" if agent["worker_recent"] else "Not seen"))
        a,b,c,d=st.columns(4)
        metric(a,"Total cases",s["total_cases"]);metric(b,"Submitted",s["submitted_cases"])
        metric(c,"Current workflow reports",s["current_workflow_cases"]);metric(d,"Awaiting package approval",s["awaiting_package_approval"])
        a,b,c,d=st.columns(4)
        metric(a,"Succeeded jobs",s["jobs_succeeded"]);metric(b,"Jobs needing attention",s["jobs_attention"])
        metric(c,"Gmail accepted",s["emails_accepted"]);metric(d,"Vendor response cases",s["vendor_response_cases"])
        overview,ai,agent_tab,email_tab,vendor_tab,case_tab,report_tab=st.tabs(["Overview","AI review","Agent jobs","Email",
            "Vendor","Case timeline","Reports"])
        with overview:
            left,right=st.columns(2)
            with left:plot_counts(data["pipeline"],"Current processing stages",True)
            with right:plot_counts(data["bgv_types"],"BGV type distribution")
            st.caption("Stages are mutually exclusive and derived from saved records, not the legacy overall-status field.")
            plot_counts(data["vendors"],"Vendor distribution")
            st.subheader("Daily activity")
            if data["daily_activity"]:
                df=pd.DataFrame(data["daily_activity"])
                fig=px.line(df,x="date",y=["registrations","submissions","workflow_runs","accepted_emails","succeeded_jobs"],
                            markers=True,color_discrete_sequence=PALETTE,labels={"value":"Records","variable":"Activity","date":"Date (IST)"})
                fig.update_layout(margin=dict(l=10,r=10,t=10,b=10),legend_title_text=None);st.plotly_chart(fig,use_container_width=True)
            else:st.caption("No recorded activity.")
        with ai:
            a,b,c,d=st.columns(4)
            metric(a,"Uploaded documents",s["documents_uploaded"]);metric(b,"Reviewed documents",s["documents_reviewed"])
            metric(c,"Documents with differences",s["documents_with_differences"]);metric(d,"Missing labels",s["missing_mandatory_labels"])
            plot_counts(data["providers"],"Current document review providers")
            st.caption("Each current review is counted once. Provider counts are not API request totals or evidence of authenticity.")
            show_rows(data["cases"],["case_id","documents","reviewed","differences","missing_mandatory","workflow_current","workflow_latest"])
        with agent_tab:
            a,b,c=st.columns(3)
            rate=s["job_success_rate_pct"]
            metric(a,"Job success rate","N/A" if rate is None else f"{rate:.1f}%")
            metric(b,"Mean successful job turnaround (min)",s["avg_successful_job_turnaround_min"])
            metric(c,"Mean submission to first report (min)",s["avg_submission_to_first_report_min"])
            st.caption("Success rate = succeeded / (succeeded + failed + needs review). Turnaround includes queue time and retries; not CPU execution time.")
            plot_counts(data["job_states"],"Current job states");show_rows(data["jobs_by_action"])
        with email_tab:
            a,b=st.columns(2)
            metric(a,"Gmail accepted messages",s["emails_accepted"]);metric(b,"Reserved or uncertain",s["email_attention"])
            plot_counts(data["email_states"],"Communication states")
            show_rows(data["emails_by_event"]);st.caption("Accepted is not confirmation of inbox delivery or reading.")
        with vendor_tab:
            a,b=st.columns(2)
            metric(a,"Recorded handoffs",s["handoffs_recorded"]);metric(b,"Stored reports",s["vendor_reports"])
            counts=pd.Series([c["vendor_stage"] for c in data["cases"]],dtype="object").value_counts().to_dict()
            plot_counts(counts,"Recorded vendor stages")
            show_rows(data["cases"],["case_id","vendor","vendor_stage","handoff_review_current","open_vendor_checks","vendor_reports"])
            st.caption("A saved handoff may reference an older workflow. Inspect stale records in the Vendor Handoff workspace.")
        with case_tab:
            st.subheader("Case register")
            search=st.text_input("Find case by ID",key="monitor_search").strip().casefold()
            selected=[c for c in data["cases"] if search in c["case_id"].casefold()]
            show_rows(selected,["case_id","bgv_type","vendor","stage","stored_case_status","documents","reviewed","missing_mandatory","jobs_attention"])
            if selected:
                by_id={c["case_id"]:c for c in selected}
                cid=st.selectbox("Inspect case",list(by_id),format_func=lambda x:f"{by_id[x]['bgv_type']} | {x}",key="monitor_case")
                c=by_id[cid]
                st.write("Missing mandatory labels:",", ".join(c["missing_labels"]) or "None recorded")
                if c["workflow_runs"] and not c["workflow_current"]:st.warning("Latest workflow report is not current for the saved inventory.")
                st.subheader("Recorded activity timeline")
                detail=api(f"/cases/{cid}/timeline")
                show_rows(detail["events"],["time","module","event","status"])
                st.caption(f"Up to {detail['limit']} latest recorded events; updates reflect latest saved state, not a complete immutable audit log.")
        with report_tab:
            st.subheader("Export filtered monitoring summary")
            st.caption("PDF contains summary, pipeline and case register. Excel includes detailed metric tables. Exports use the same selected filters and a fresh database snapshot. No names, recipient addresses, document contents, links or tokens.")
            confirm=st.checkbox("Confirm test-data report export",key="monitor_export_confirm")
            fkey=tuple(sorted(params.items()))
            for fmt,label,mime in [("xlsx","Excel","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),("pdf","PDF","application/pdf")]:
                if st.button("Generate "+label+" report",disabled=not confirm,key="monitor_generate_"+fmt):
                    with st.spinner("Preparing report..."):
                        st.session_state["monitor_export_"+fmt]=(fkey,api("/export",{**params,"format":fmt,"confirm":True},binary=True))
                saved=st.session_state.get("monitor_export_"+fmt)
                if confirm and saved and saved[0]==fkey:
                    st.download_button("Download "+label+" report",saved[1],file_name=f"BGV_Monitoring.{fmt}",mime=mime,key="monitor_download_"+fmt)
    except requests.RequestException as exc:
        st.error(error_message(exc))
# PHASE19_INTEGRATION
