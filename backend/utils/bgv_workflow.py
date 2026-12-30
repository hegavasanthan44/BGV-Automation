"""LangGraph document-review workflow. No employment/verification decisions."""
from backend.utils.field_comparison import field_report_summary
from backend.utils.advanced_ocr import evidence_summary
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from backend.utils.category_classification import category_counts

class WorkflowState(TypedDict, total=False):
    case_id: str
    gemini_ids: list
    documents: list
    mandatory: list
    conditional: list
    missing: list
    observations: list
    trace: list
    summary: dict

def compact_observation(doc, result, source, gemini_requested=False):
    comparisons = result.get("comparisons", [])
    differing_fields = [r.get("field", "Unknown") for r in comparisons
                        if r.get("observation") == "Value differs"]
    unavailable = [r.get("field", "Unknown") for r in comparisons
                   if r.get("observation") == "Not comparable"]
    label_differs = result.get("type_observation") == "Different label"
    notes = result.get("notes", [])
    needs_inspection = (label_differs or bool(differing_fields) or bool(unavailable)
                        or result.get("suggested_type") in ("Unknown", None)
                        or not result.get("text_length") or bool(notes))
    return {
        "document_id": doc["document_id"],
        "filename": doc["filename"],
        "declared_type": doc["document_type"],
        "suggested_type": result.get("suggested_type", "Unknown"),
        "provider": result.get("provider", "Unknown"),
        "analysis_status": result.get("analysis_status", "historical"),
        "source": source,
        "gemini_requested": gemini_requested,
        "label_differs": label_differs,
        "differing_fields": differing_fields,
        "not_comparable": unavailable,
        "needs_inspection": needs_inspection,
        "notes": notes,
        **({"field_comparison_version": result["field_comparison_version"],
            "field_status_counts": result["field_status_counts"]}
           if result.get("field_comparison_version") else {}),
        **({"extraction_quality": evidence_summary(result["extraction_quality"]),
            "extraction_method": result.get("extraction_method", "Unknown")}
           if result.get("extraction_quality") else {})
    }

def summarize(state):
    rows = state.get("observations", [])
    return {
        "total_documents": len(state["documents"]),
        "analyzed_documents": len(rows),
        "gemini_completed_documents": sum(r.get("analysis_status") == "completed" and r["provider"] == "Gemini multimodal" for r in rows),
        "unavailable_documents": sum(r.get("analysis_status") == "unavailable" for r in rows),
        "new_analyses": sum(r["source"] == "new analysis" for r in rows),
        "reused_analyses": sum(r["source"] == "saved analysis" for r in rows),
        "gemini_requested": sum(r["gemini_requested"] for r in rows),
        "gemini_used": sum(r["gemini_requested"] and r["provider"].startswith("Gemini") for r in rows),
        "difference_count": sum(r["label_differs"] or bool(r["differing_fields"]) for r in rows),
        **category_counts(rows),
        "inspection_count": sum(bool(r["needs_inspection"]) for r in rows),
        "missing_mandatory": state.get("missing", []),
        "conditional_for_human_review": state.get("conditional", []),
        "documents": rows,
        **field_report_summary(rows),
        "next_action": "Human review of missing document categories" if state.get("missing")
                       else "Human review of document observations before vendor handoff",
        "official_decision": "Not made",
    }

def build_workflow(load_inventory, process_document):
    """Callbacks separate I/O from graph routing; tests inject fictional data."""
    def collect(state):
        info = load_inventory(state["case_id"])
        return {"documents": info["documents"],
                "mandatory": info["mandatory"],
                "conditional": info["conditional"],
                "trace": ["Collected submitted case inventory"]}

    def check_completeness(state):
        received = {d["document_type"] for d in state["documents"]}
        missing = [label for label in state["mandatory"] if label not in received]
        return {"missing": missing, "trace": state["trace"] + [
            "Checked mandatory categories against uploaded labels (not authenticity)"]}

    def process_documents(state):
        gemini_ids = set(state.get("gemini_ids", []))
        observations = []
        for doc in state["documents"]:
            use_gemini = doc["document_id"] in gemini_ids
            result, source = process_document(doc, use_gemini)
            observations.append(compact_observation(doc, result, source, use_gemini))
        return {"observations": observations, "trace": state["trace"] + [
            "Reused saved reviews or extracted and analyzed selected documents"]}

    def assemble_report(state):
        return {"summary": summarize(state),
                "trace": state["trace"] + ["Compiled observations and handed off to human review"]}

    graph = StateGraph(WorkflowState)
    graph.add_node("collect_inventory", collect)
    graph.add_node("check_completeness", check_completeness)
    graph.add_node("process_documents", process_documents)
    graph.add_node("assemble_report", assemble_report)
    graph.add_edge(START, "collect_inventory")
    graph.add_edge("collect_inventory", "check_completeness")
    graph.add_conditional_edges("check_completeness",
                                lambda state: "process" if state["documents"] else "report",
                                {"process": "process_documents", "report": "assemble_report"})
    graph.add_edge("process_documents", "assemble_report")
    graph.add_edge("assemble_report", END)
    return graph.compile()
# PHASE11_1_INTEGRATION
# PHASE14_INTEGRATION
# PHASE15_INTEGRATION
