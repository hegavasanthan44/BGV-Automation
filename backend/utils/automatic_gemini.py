"""Pure job-planning helpers, independent of database and cloud SDK."""
from backend.utils import gemini_original_policy as policy

ACTION = "automatic_gemini"

def actions(case_id, form, submitted, updated, ids, *, enabled, handed_off):
    if not (enabled and submitted and not handed_off and
            policy.automatic_approved(case_id, form)):
        return []
    # Document replacement or reference revision changes the input identity.
    # Repeated scans for the same saved inputs produce the same durable job key.
    return [(ACTION, [str(submitted), str(updated), sorted(ids)])]

def batches(ids, cap):
    if not 1 <= cap <= 20:
        raise ValueError("Invalid automatic Gemini batch limit.")
    unique = list(dict.fromkeys(ids))
    return [unique[i:i+cap] for i in range(0, len(unique), cap)]

def batch_succeeded(report, selected):
    """Only a real saved Gemini result for every requested file counts."""
    by_id = {str(row.get("document_id")): row for row in report.get("documents", [])}
    return all(by_id.get(str(i), {}).get("provider") == "Gemini multimodal" and
               by_id[str(i)].get("analysis_status") == "completed"
               for i in selected)
