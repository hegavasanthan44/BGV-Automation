import io
import unittest
from datetime import datetime,timedelta,timezone
from backend.utils.monitoring_metrics import build_snapshot,current_workflow,STAGES,minutes_between
from backend.utils.monitoring_export import excel_bytes,pdf_bytes
from openpyxl import load_workbook

T=datetime(2026,12,24,18,30,tzinfo=timezone.utc)
def fixture():
    return {
      "cases":[{"case_id":"PWC-TEST-A","bgv_type":"Intermittent","vendor":"Matrix","created_at":T,
                "stored_case_status":"Awaiting AI Review","mandatory":["BGV Form","PAN Card"]},
               {"case_id":"PWC-TEST-B","bgv_type":"Full","vendor":"=TEST","created_at":T,
                "stored_case_status":"Documents Pending","mandatory":["BGV Form"]}],
      "submissions":[{"case_id":"PWC-TEST-A","submitted_at":T+timedelta(minutes=1)}],
      "documents":[{"case_id":"PWC-TEST-A","document_id":"a","document_type":"BGV Form"},
                   {"case_id":"PWC-TEST-A","document_id":"b","document_type":"PAN Card"}],
      "reviews":[{"case_id":"PWC-TEST-A","document_id":"a","reviewed_at":T+timedelta(minutes=2),"provider":"Gemini + local comparison","difference":True},
                 {"case_id":"PWC-TEST-A","document_id":"b","reviewed_at":T+timedelta(minutes=2),"provider":"Local rules","difference":False}],
      "runs":[{"case_id":"PWC-TEST-A","run_id":"r","created_at":T+timedelta(minutes=3),"analyzed":2,
               "documents":[{"document_id":"a"},{"document_id":"b"}]}],
      "jobs":[{"case_id":"PWC-TEST-A","action":"workflow","state":"Succeeded","created_at":T,"updated_at":T+timedelta(minutes=3)},
              {"case_id":"PWC-TEST-B","action":"invitation","state":"Needs review","created_at":T,"updated_at":T},
              {"case_id":"PWC-TEST-B","action":"workflow","state":"Pending","created_at":T,"updated_at":T}],
      "emails":[{"case_id":"PWC-TEST-A","event":"review_notice","status":"Sent","created_at":T,"updated_at":T},
                {"case_id":"PWC-TEST-B","event":"invitation","status":"Reserved","created_at":T,"updated_at":T}],
      "handoffs":[{"case_id":"PWC-TEST-A","stage":"Prepared","run_id":"r","open_checks":4}],
      "enrollments":[{"case_id":"PWC-TEST-A","enabled":True}],
      "reports":[]}
F={"start":None,"end":None,"bgv_type":None,"vendor":None,"stage":None}

class MonitoringTest(unittest.TestCase):
    def test_counts(self):
        s=build_snapshot(fixture(),F,T)
        self.assertEqual(s["summary"]["total_cases"],2)
        self.assertEqual(sum(s["pipeline"].values()),2)
        self.assertEqual(s["summary"]["submitted_cases"],1)
        self.assertEqual(s["summary"]["documents_with_differences"],1)
        self.assertEqual(s["summary"]["missing_mandatory_labels"],1)
        self.assertEqual(s["summary"]["current_workflow_cases"],1)
        self.assertEqual(s["summary"]["job_success_rate_pct"],50)
    def test_stage_filter_applies_all_metrics(self):
        s=build_snapshot(fixture(),{**F,"stage":STAGES[0]},T)
        self.assertEqual(s["summary"]["total_cases"],1)
        self.assertEqual(s["summary"]["documents_reviewed"],0)
        self.assertEqual(s["summary"]["emails_accepted"],0)
        self.assertEqual(s["summary"]["jobs_succeeded"],0)
    def test_current_report_staleness(self):
        d=fixture();d["reviews"][0]["reviewed_at"]=T+timedelta(minutes=5)
        self.assertEqual(build_snapshot(d,F,T)["pipeline"][STAGES[1]],1)
    def test_stale_approval_not_counted_approved(self):
        d=fixture();d["handoffs"][0].update(stage="Approved",run_id="old")
        s=build_snapshot(d,F,T)
        self.assertEqual(s["pipeline"][STAGES[2]],1)
        self.assertFalse(s["cases"][0]["handoff_review_current"])
    def test_handoff_preserves_stage(self):
        d=fixture();d["handoffs"][0].update(stage="Response received",run_id="old")
        s=build_snapshot(d,F,T)
        self.assertEqual(s["summary"]["vendor_response_cases"],1)
        self.assertEqual(s["summary"]["handoffs_recorded"],1)
        self.assertFalse(s["cases"][0]["handoff_review_current"])
    def test_no_reports_no_zero_latency_claim(self):
        d={k:[] for k in fixture()}
        s=build_snapshot(d,F,T)
        self.assertIsNone(s["summary"]["job_success_rate_pct"])
        self.assertIsNone(s["summary"]["avg_submission_to_first_report_min"])
        self.assertEqual(sum(s["pipeline"].values()),0)
    def test_duration_and_ist(self):
        s=build_snapshot(fixture(),F,T)
        self.assertEqual(s["summary"]["avg_submission_to_first_report_min"],2)
        self.assertEqual(s["summary"]["avg_successful_job_turnaround_min"],3)
        self.assertEqual(s["daily_activity"][0]["date"],"2026-12-25")
        self.assertIsNone(minutes_between(T,T-timedelta(seconds=1)))
    def test_safe_xlsx(self):
        s=build_snapshot(fixture(),F,T)
        book=load_workbook(io.BytesIO(excel_bytes(s)))
        self.assertIn("Cases",book.sheetnames)
        cell=book["Cases"]["C3"]
        self.assertEqual(cell.value,"=TEST")
        self.assertEqual(cell.data_type,"s")
        self.assertEqual(book["Cases"].max_row,3)
    def test_pdf(self):
        result=pdf_bytes(build_snapshot(fixture(),F,T))
        self.assertTrue(result.startswith(b"%PDF"))
        self.assertGreater(len(result),2000)
    def test_empty_exports(self):
        s=build_snapshot({k:[] for k in fixture()},F,T)
        self.assertTrue(pdf_bytes(s).startswith(b"%PDF"))
        self.assertEqual(load_workbook(io.BytesIO(excel_bytes(s)))["Cases"].max_row,1)
if __name__=="__main__":
    unittest.main()
