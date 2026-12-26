"""Company-specific fictional form widgets. Candidate API validates independently."""
from datetime import date
import streamlit as st

def month_label(index):
    year,month=divmod(index,12)
    return f"{year:04d}-{month+1:02d}"

def history_count(schema, existing):
    data=existing.get("company_data") or {}
    if schema=="adobe-v1":
        st.caption("Choose how many of your four most recent employments exist. Choose 0 for no prior employment.")
        return st.number_input("Number of employment records",0,4,len(data.get("jobs",[])),key="candidate_adobe_count")
    if schema=="dell-v1":
        st.caption("Include employment and non-employment periods covering the full five-year month window.")
        return st.number_input("Number of timeline periods",1,30,max(1,len(data.get("periods",[]))),key="candidate_dell_count")
    return 0

def parse_date(value):
    return date.fromisoformat(value) if value else None

def render_structured(schema, existing, count):
    old=existing.get("company_data") or {}
    prev=old.get("education",{})
    st.markdown("**Company-specific education details**")
    qualification=st.text_input("Highest qualification *" if schema=="adobe-v1" else "Bachelor's qualification *",
        value=prev.get("qualification",""),key="candidate_c_degree")
    institution=st.text_input("Institution / university *",value=prev.get("institution",""),key="candidate_c_institution")
    year=st.number_input("Graduation year *",1900,date.today().year,value=prev.get("graduation_year",date.today().year),key="candidate_c_year")
    data=dict(schema_id=schema,education=dict(qualification=qualification,institution=institution,graduation_year=int(year)))
    if schema=="adobe-v1":
        jobs=[]
        st.markdown("**Last four employments (most recent first)**")
        for i in range(int(count)):
            prior=(old.get("jobs",[])+[{}]*4)[i]
            st.markdown(f"Employment {i+1}")
            k=f"candidate_job_{i}_"
            employer=st.text_input("Employer *",prior.get("employer",""),key=k+"employer")
            role=st.text_input("Role *",prior.get("role",""),key=k+"role")
            start=st.date_input("Start date *",value=parse_date(prior.get("start")),min_value=date(1900,1,1),max_value=date.today(),key=k+"start")
            end=st.date_input("End date (leave blank if current)",value=parse_date(prior.get("end")),min_value=date(1900,1,1),max_value=date.today(),key=k+"end")
            email=st.text_input("Previous employer's official reference email (fictional) *",prior.get("reference_email",""),key=k+"email")
            jobs.append(dict(employer=employer,role=role,start=start.isoformat() if start else None,end=end.isoformat() if end else None,reference_email=email))
        if not jobs: st.info("No prior employment declared; no employment evidence slots will be created.")
        data.update(no_previous_employment=not jobs,jobs=jobs)
        confirm="I included my most recent employments (up to four), or explicitly declare no prior employment."
    else:
        data["permanent_address"]=st.text_area("Permanent address *",old.get("permanent_address",""),key="candidate_permanent")
        today=date.today(); end=today.year*12+today.month-1; first=end-59
        st.markdown("**Employment history — last 60 calendar months**")
        st.caption(f"Cover {month_label(first)} through {month_label(end)}; clip older employment start dates to this window. Include all non-employment periods.")
        periods=[]
        for i in range(int(count)):
            prior=(old.get("periods",[])+[{}]*30)[i]
            k=f"candidate_period_{i}_"
            st.markdown(f"Period {i+1}")
            kinds=["Employment","Not employed"]
            kind=st.selectbox("Period type",kinds,index=kinds.index(prior.get("kind","Employment")),key=k+"kind")
            c1,c2=st.columns(2)
            start=c1.text_input("Start month (YYYY-MM)",prior.get("start_month",month_label(first)),key=k+"start")
            finish=c2.text_input("End month (YYYY-MM)",prior.get("end_month",month_label(end)),key=k+"end")
            # Fields remain visible in a Streamlit form; leave them blank for non-employment.
            employer=st.text_input("Employer (blank if not employed)",prior.get("employer",""),key=k+"employer")
            role=st.text_input("Role (blank if not employed)",prior.get("role",""),key=k+"role")
            note=st.text_input("Additional context (optional)",prior.get("note",""),key=k+"note")
            periods.append(dict(kind=kind,start_month=start,end_month=finish,employer=employer,role=role,note=note))
        data["periods"]=periods
        confirm="I included all employment and non-employment periods in the stated five-year window."
    data["history_confirmed"]=st.checkbox(confirm,value=old.get("history_confirmed",False),key="candidate_c_confirm")
    return data
