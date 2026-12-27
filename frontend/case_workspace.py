"""Professional recruiter case workspace. Read-only; existing action pages are retained."""
import pandas as pd
import requests
import streamlit as st
from urllib.parse import quote
from staff_auth import staff_get
from api_client import error_message
BASE="http://127.0.0.1:8000/case-workspace"

def fetch(path,**kwargs):
    r=staff_get(BASE+path,timeout=60,**kwargs);r.raise_for_status();return r

def color_status(value):
    if value in ("Text match","Passed","Sent","Succeeded","Background verification completed"):
        return "background-color:#DCFCE7;color:#14532D;font-weight:600"
    if value in ("Text differs","Mismatch","Failed","Closure record needs review"):
        return "background-color:#FEE2E2;color:#991B1B;font-weight:600"
    if value in ("Pending","Not assigned","Not analyzed","Not comparable","Needs clarification","Needs review","Requested","Uncertain - inspect Sent","Correction requested"):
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

def render_case_workspace():
    st.header("BGV Management Dashboard")
    st.caption("Test environment · authorized staff · document observations and recorded verification results")
    try:
        st.button("Refresh dashboard",key="p19_refresh")
        overview=fetch("/overview").json()
        cases=overview["cases"]
        if not cases:st.info("No cases registered.");return
        a,b,c=st.columns([1,1,2])
        company=a.selectbox("Company",["All companies"]+sorted({x["company"] for x in cases}),key="p19_company")
        stage=b.selectbox("Stage",["All stages"]+sorted({x["stage"] for x in cases}),key="p19_stage")
        search=c.text_input("Search by candidate or case ID",key="p19_search").strip().casefold()
        filtered=[x for x in cases if (company=="All companies" or x["company"]==company)
                  and (stage=="All stages" or x["stage"]==stage) and (not search or search in (x["candidate"]+" "+x["case_id"]).casefold())]
        a,b,c,d=st.columns(4)
        a.metric("Total cases",len(filtered));b.metric("Completed",sum(x["closed"] for x in filtered))
        c.metric("Open / needs attention",sum(not x["closed"] for x in filtered))
        d.metric("Active corrections",sum(x["correction_pending"] for x in filtered))
        if not filtered:st.info("No cases match the selected filters.");return
        groups={}
        for x in filtered:
            g=groups.setdefault(x["company"],{"Completed":0,"Open / attention":0})
            g["Completed" if x["closed"] else "Open / attention"]+=1
        left,right=st.columns(2)
        with left:
            st.subheader("Company-wise cases")
            st.bar_chart(pd.DataFrame.from_dict(groups,orient="index"))
        with right:
            st.subheader("Case stages")
            st.bar_chart(pd.Series([x["stage"] for x in filtered]).value_counts())
        st.caption("Filtered saved-record metrics. Open a case to inspect exact package freshness. Counts are not AI clearance scores.")
        table(filtered,{"candidate":"Candidate","company":"Company","bgv_type":"BGV type","vendor":"Vendor","stage":"Stage","documents":"Uploads","reviewed":"Reviewed"},status="Stage")
        by_id={x["case_id"]:x for x in filtered}
        cid=st.selectbox("Open case",list(by_id),format_func=lambda x:by_id[x]["candidate"]+" | "+by_id[x]["company"]+" | "+x,key="p19_case")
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
        steps=[("Registered",True),("Submitted",case["submitted"]),("Workflow",case["workflow_current"]),
               ("Package",case["package_current"]),("Signed report",case["signed_report_recorded"]),("Closed",case["closed"])]
        st.write(" | ".join(("✓ " if ok else "○ ")+name for name,ok in steps))
        if case["missing"]:st.warning("Missing mandatory upload labels: "+", ".join(case["missing"]))
        st.caption("Each milestone is a saved activity, not a verification decision. Approved sharing and independent human checks still apply.")
        tabs=st.tabs(["Documents & AI","Corrections","Vendor & signed report","Communication","Timeline","Reports"])
        with tabs[0]:
            docs=p["documents"]
            st.caption("Current saved document observations; workflow freshness is shown above. Historical reviews may use earlier comparison rules.")
            if not case["package_current"]:st.caption("Saved vendor entries are historical until the current package is verified.")
            table(docs,{"category":"Document","filename":"File","provider":"Provider","category_observation":"Category","matches":"Text matches",
                       "differences":"Text differences","not_comparable":"Not comparable","vendor_state":"Vendor entry"},status="Category")
            if docs:
                by_doc={x["document_id"]:x for x in docs}
                key=st.selectbox("Inspect document fields",list(by_doc),format_func=lambda x:by_doc[x]["category"]+" — "+by_doc[x]["filename"],key="p19_doc_"+cid)
                x=by_doc[key]
                st.write("Extraction method:",x["method"]," · Quality:",x["quality"])
                table(x["fields"],{"field":"Field","form":"Saved form","document":"Extracted value","observation":"Observation","reason":"Reason"},status="Observation")
                st.caption("Text matches do not establish authenticity or identity. Missing values may reflect extraction limitations.")
        with tabs[1]:
            revisions=p["corrections"]
            table(revisions,{"type":"Correction type","field":"Target","state":"Recorded state","requested_at":"Requested (IST)","completed_at":"Received (IST)"},status="Recorded state")
            if revisions:
                by_rev={x["request_id"]:x for x in revisions}
                key=st.selectbox("Inspect correction",list(by_rev),format_func=lambda x:by_rev[x]["field"]+" — "+by_rev[x]["state"],key="p19_rev_"+cid)
                x=by_rev[key]
                if x["state_attention"]:st.warning("Stored state conflicts with revision evidence. Inspect original correction history; no status was changed.")
                st.write("Original value / file:",x["original"] or "Not recorded")
                st.write("Revised value / file:",x["revised"] or "Not received")
                st.write("Reason:",x["reason"])
                st.caption("First retained review: "+str(x["first_review_at"] or "Not recorded"))
                table(x["comparisons"],{"document":"Document","field":"Field","before":"Original observation","after":"First revised observation"},status="First revised observation")
        with tabs[2]:
            st.write("Recorded vendor stage:",p["vendor_stage"])
            if not case["package_current"]:st.warning("Package is not current; any saved vendor results below must be treated as historical until reviewed.")
            table(p["vendor_items"],{"kind":"Type","label":"Item","status":"Human result","comment":"Vendor comment"},status="Human result")
            r=p["signed_report"]
            if r:
                st.write("Stored signed report:",r["filename"]);st.write("Stored:",r["stored_at"]);st.code(r["sha256"],language=None)
            elif p["signed_report_record_missing"]:st.warning("Signed report reference exists but matching report metadata is missing.")
            else:st.info("No signed report associated with current closure.")
            if p["closed_at"]:st.write("Recorded closure:",p["closed_at"]," · Staff:",p["closed_by"])
            st.caption("Use the existing Vendor Closure page for approval, report inspection and final closure.")
        with tabs[3]:
            st.write("Routing mode:",p["routing_mode"].replace("_"," "))
            table(p["messages"],{"event":"Event","subject":"Subject","to":"To","cc":"CC","status":"Status","updated_at":"Updated (IST)"},status="Status")
            st.caption("Sent indicates Gmail acceptance, not confirmed delivery.")
        with tabs[4]:
            table(p["timeline"],{"time":"Time (IST)","module":"Module","event":"Activity","status":"Recorded state"})
            st.caption("Most recent 200 recorded activity entries. This is not a complete immutable audit log.")
        with tabs[5]:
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
