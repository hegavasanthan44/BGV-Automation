from staff_auth import staff_request
import requests

BASE_URL = "http://127.0.0.1:8000"


def request_json(method, path, token=None, timeout=30, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = staff_request(
        method, BASE_URL + path, headers=headers, timeout=timeout, **kwargs
    )
    response.raise_for_status()
    return response.json()


def check_backend():
    return request_json("GET", "/health")


def create_case(candidate_data):
    return request_json("POST", "/recruiter/create-case", json=candidate_data)


def get_all_cases():
    return request_json("GET", "/recruiter/cases")


def get_case(case_id):
    return request_json("GET", f"/recruiter/cases/{case_id}")


def regenerate_link(case_id):
    return request_json("POST", f"/recruiter/cases/{case_id}/candidate-link")


def candidate_portal(token):
    return request_json("GET", "/candidate/portal", token)


def save_candidate_form(token, data):
    return request_json("PUT", "/candidate/form", token, json=data)


def upload_candidate_document(token, document_type, uploaded_file):
    return request_json(
        "POST", "/candidate/documents", token, timeout=150,
        data={"document_type": document_type},
        files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
    )


def delete_candidate_document(token, document_id):
    return request_json("DELETE", f"/candidate/documents/{document_id}", token)


def submit_candidate(token, processing_notice_version=None):
    params = {"processing_notice_version": processing_notice_version} if processing_notice_version else {}
    return request_json("POST", "/candidate/submit", token, params=params)


def error_message(error):
    # Never display request URLs, tokens, or stack traces in the UI.
    if isinstance(error, requests.HTTPError) and error.response is not None:
        try:
            detail = error.response.json().get("detail")
            if isinstance(detail, str):
                return detail
            if error.response.status_code == 422:
                return "Invalid or missing information. Check the form fields."
        except ValueError:
            pass
        return f"Backend error (HTTP {error.response.status_code})."
    return "Cannot reach FastAPI. Make sure the backend is running on port 8000."
