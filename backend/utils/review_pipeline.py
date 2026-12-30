"""Direct Gemini document review, shared by single-document and LangGraph routes.

Legacy text or local requests never implicitly send a file to the provider.
"""
from backend.utils import gemini_original_policy as policy
from backend.utils.visual_document import review_bytes

def should_reuse(result, requested, force_fresh, current):
    # Never replace a previous completed visual review just because an
    # unselected document was included in a workflow refresh.
    return bool(result and not requested and not force_fresh and current(result))

def process_review(content, extension, declared, allowed, form, case_id,
                   *, use_gemini=False, engine='legacy', pilot=False, visual_confirmed=False):
    mode_matches = pilot is policy.original_case(case_id, form)
    requested = use_gemini is True and engine == 'visual' and mode_matches
    return review_bytes(content, extension, case_id, form, requested, declared, allowed,
                        confirmed=visual_confirmed)
