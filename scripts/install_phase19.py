"""Integrate read-only case workspace and professional test-environment labels."""
import argparse,ast,shutil
from pathlib import Path
from datetime import datetime,timezone
MARK="# PHASE19_INTEGRATION"

# Exact presentation strings only. No API keys, event values, database states,
# model marker/consent flags, routes, token checks or approval logic are changed.
LABELS={
"frontend/app.py":{
    "PWC BGV Automation Agent":"Multi-Company BGV Automation Agent",
    "PWC BGV Automation":"Multi-Company BGV Automation","🛡️ PWC BGV":"🛡️ BGV Management",
    "Development prototype · Synthetic data only":"Test environment · Authorized users",
    "Version 2.0 · Local prototype":"Test environment · Local application"},
"frontend/candidate_app.py":{
    "Candidate submission portal · Local prototype":"Candidate Submission Portal · Test environment",
    "Development testing only. Use fictional details and dummy documents.":"Test environment: use synthetic information and sample documents only.",
    "I agree to submit fictional test information for this BGV prototype.":"I confirm I am submitting synthetic test information for background verification.",
    "I have reviewed my fictional test submission.":"I have reviewed my submission and confirm it contains only test data.",
    "Synthetic data only · Candidate document collection, not official verification":"Test environment · Document collection is not verification",
    "UAN (if applicable; fictional values only)":"UAN (if applicable; test value only)"},
"frontend/closure_panel.py":{
    "Fictional local prototype · Automated test email · Human vendor results · Recruiter closure":"Vendor verification, report collection and recruiter closure · Test environment",
    "BGV COMPLETED — fictional test only":"Background Verification Completed — test record",
    "Complete fictional BGV":"Complete Background Verification",
    "All document and verification items passed by fictional vendor. Recruiter closure still pending.":"All vendor checklist items are recorded as Passed. Recruiter closure is pending.",
    "Structured fictional candidate form included in approved package":"Candidate form included in approved package",
    "Signed test report":"Signed BGV Report (test record)",
    "Revoke this Phase 10 case":"Revoke vendor access",
    "Create a fictional case first.":"Register a test case first.",
    "Enable Phase 10 for this case":"Enable Vendor Closure",
    "exact fictional package":"exact test package"},
"frontend/correction_app.py":{
    "Fictional test only · One requested document · Private session (document or form field)":"Correction Portal · Private session · Test environment",
    "Open the private link from the fictional correction email.":"Open the private link from your correction email.",
    "Correct fictional value":"Corrected form value",
    "I confirm this fictional correction is accurate and changes only the authorized field.":"I confirm this accurate test correction changes only the authorized field.",
    "Upload the correct fictional file":"Upload Replacement Document",
    "This is a fictional replacement document for the requested category.":"I confirm this is a test replacement for the requested category."},
"frontend/correction_panel.py":{
    "Fictional test only · Targeted replacement · Fresh review and approval":"Targeted correction · Fresh review and approval · Test environment",
    "Use only owned test inboxes and fictional documents. Human authorization is required before notification.":"Use owned test inboxes and synthetic documents only. Recruiter authorization is required.",
    "Discrepancy report is read-only until Phase 10 is enabled for this fictional case.":"Enable Vendor Closure to authorize correction requests."},
"frontend/discrepancy_panel.py":{
    "Fictional correction reason shown to candidate":"Correction Reason Shown to Candidate",
    "Confirm fictional discrepancy report export":"Confirm test-data discrepancy report export",
    "Fictional_Discrepancy_Report.csv":"BGV_Discrepancy_Report_TEST.csv",
    "Fictional case ID":"Case ID (test environment)",
    "Fictional test; human inspection only":"Test environment; human inspection required",
    "authorize the fictional correction.":"authorize this test correction.",
    "Authorize correction":"Approve Correction Request"},
"frontend/form_revision_panel.py":{
    "Fictional reason for form correction":"Form Correction Reason",
    "authorize a fictional notice":"authorize a test correction notice",
    "Authorize form correction":"Approve Form Correction"},
"frontend/agent_panel.py":{
    "Enroll fictional case":"Enroll Case for Automation",
    "Create a new fictional case to enroll.":"Register a new test case to enroll.",
    "Start automation for enrolled fictional test cases only.":"Start automation for enrolled test cases only."},
"frontend/email_panel.py":{
    "Select a fictional BGV case":"Select BGV Case",
    "Create a fictional BGV case first.":"Register a test case first."},
"frontend/review_app.py":{
    "Local prototype · Document observations only · Human review required":"Document extraction and comparison · Test environment",
    "Recruiter workspace · Document extraction and comparison":"Recruiter Workspace · Document Extraction and Comparison · Test environment",
    "No submitted cases awaiting review. Complete a fictional candidate submission first.":"No submitted cases awaiting review."},
"frontend/workflow_panel.py":{
    "Run the complete document review workflow. Existing analyses are reused; pending documents use local processing.":"Run document review. Existing analyses are reused; pending uploads use local processing."},
"frontend/vendor_app.py":{
    "Independent fictional vendor workspace · Human-entered observations and results":"Vendor Verification Portal · Human-entered results · Test environment",
    "Approved fictional candidate form":"Approved Candidate Form",
    "Fictional vendor comment":"Vendor Verification Comment",
    "All items passed in this fictional case; signed report and recruiter approval required.":"All checklist items are recorded as Passed. Signed report and recruiter approval are required.",
    "Fictional PDF (maximum 10 MiB)":"Signed BGV Report PDF (maximum 10 MiB)",
    "I attest this PDF represents a signed fictional vendor report.":"I attest this PDF represents a signed test vendor report."},
"frontend/company_panel.py":{
    "Candidate Email (fictional) *":"Candidate Email * (owned test inbox)",
    "Recruiter Email (fictional) *":"Recruiter Email * (owned test inbox)",
    "Vendor Email (fictional) *":"Vendor Email * (owned test inbox)"},
"frontend/monitoring_panel.py":{
    "Read-only reporting · Fictional test cases · IST timestamps":"Management Reporting · Test environment · IST timestamps",
    "Confirm fictional test report export":"Confirm test-data report export"},
"frontend/staff_auth.py":{
    "Fictional local demonstration · Authorized staff only":"Test environment · Authorized staff only"},
"backend/utils/email_content.py":{
    "[BGV TEST] Candidate document invitation":"[BGV TEST] Candidate Background Verification — Document Submission Required",
    "[BGV TEST] Missing document reminder":"[BGV TEST] Background Verification — Pending Documents",
    "[BGV TEST] Document review summary":"[BGV TEST] AI Document Review Summary",
    "This is a fictional BGV application test. No real candidate action is requested.":"Test environment — synthetic data only. No real candidate action is requested.",
    "Please upload the following fictional mandatory documents:":"Please upload the following required test documents:",
    "Dear test candidate,":"Dear Candidate,","Dear test recruiter,":"Dear Recruiter,"},
"backend/utils/closure_service.py":{
    "[BGV TEST] Vendor document package":"[BGV TEST] Background Verification — Vendor Verification Request",
    "[BGV TEST] Signed BGV report request":"[BGV TEST] Request for Signed BGV Report",
    "Please inspect the approved fictional documents and record manual test results and comments.":"Please inspect the approved test documents and record vendor verification results and comments.",
    "All checklist items have a fictional vendor Passed entry. Please upload the fictional signed PDF report.":"All checklist items have a recorded test vendor Passed entry. Please upload the signed test BGV report."},
"backend/utils/correction_service.py":{
    "[BGV TEST] Form field correction requested":"[BGV TEST] Background Verification — Form Correction Required",
    "[BGV TEST] Document correction requested":"[BGV TEST] Background Verification — Document Correction Required",
    "Please inspect and revise the authorized fictional form field.":"Please inspect and revise the authorized test form field.",
    "Please review the requested correction and upload a replacement dummy file.":"Please review the correction request and upload the requested test replacement document."},
"backend/utils/completion_notice.py":{
    "[BGV TEST] Fictional BGV case completed":"[BGV TEST] Background Verification Completed",
    "The test recruiter recorded final closure after inspecting the fictional vendor results and signed report.":"Recruiter closure has been recorded following inspection of the test vendor results and signed report."},
"backend/utils/discrepancy_policy.py":{
    "original fictional document":"original document",
    "clearer fictional copy":"clearer test copy",
    "uploaded fictional document":"uploaded document",
    "correct fictional replacement":"correct test replacement",
    "correct requested document":"correct requested test document"}
}

def dashboard(s):
    tree=ast.parse(s)
    nodes=[n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.Compare)
           and isinstance(n.test.left,ast.Name) and n.test.left.id=="page" and len(n.test.comparators)==1
           and isinstance(n.test.comparators[0],ast.Constant) and n.test.comparators[0].value=="Dashboard"]
    if len(nodes)!=1:raise ValueError("Expected one Dashboard navigation branch.")
    node=nodes[0];start=node.body[0].lineno-1;end=node.body[-1].end_lineno
    indent=" "*node.body[0].col_offset
    lines=s.splitlines(keepends=True)
    lines[start:end]=[indent+"from case_workspace import render_case_workspace\n",indent+"render_case_workspace()\n"]
    return "".join(lines)

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/main.py":
        s=s.rstrip()+"\n\nfrom backend.routes import case_workspace\napp.include_router(case_workspace.router)\n"
    elif rel=="backend/utils/security_policy.py":
        s=s.rstrip()+'''
RULES += [
 ("GET",r"/case-workspace/overview",OPS,"case_workspace_overview"),
 ("GET",rf"/case-workspace/cases/{ID}",OPS,"case_workspace_detail"),
 ("GET",rf"/case-workspace/cases/{ID}/pdf",OPS,"case_workspace_export"),
]
'''
    elif rel=="frontend/app.py":
        s=dashboard(s)
    for old,new in LABELS.get(rel,{}).items():
        # Only exact known human-facing wording; no wholesale string substitutions.
        if old in s:s=s.replace(old,new)
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10));return s

FILES=["backend/main.py","backend/utils/security_policy.py",*LABELS]
def plan(root):
    for rel in ("backend/routes/case_workspace.py","backend/utils/case_workspace_policy.py",
                "backend/utils/case_workspace_service.py","backend/utils/case_workspace_pdf.py","frontend/case_workspace.py"):
        if not (root/rel).is_file():raise ValueError("Merge archive first: "+rel)
    if "# PHASE18_INTEGRATION" not in (root/"backend/utils/agent_service.py").read_text(encoding="utf-8-sig"):raise ValueError("Install Phase 18 first.")
    changes={}
    for rel in FILES:
        try:old=(root/rel).read_text(encoding="utf-8-sig");new=patch(rel,old)
        except (OSError,ValueError,SyntaxError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase19_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase19_backups/\n"
    return changes
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");a=parser.parse_args();root=Path.cwd()
    try:changes=plan(root)
    except (OSError,ValueError) as e:raise SystemExit(str(e)+"\nNo integration edits applied.")
    if a.check:print("Phase 19 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 19 already integrated.");return
    backup=root/".phase19_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;temp=p.with_name(p.name+".phase19.tmp");temp.write_text(new,encoding="utf-8");temp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            original=backup/rel
            if original.exists():shutil.copy2(original,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 19 integrated; private backup:",backup.relative_to(root))
if __name__=="__main__":main()
