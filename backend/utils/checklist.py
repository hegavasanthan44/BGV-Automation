
from backend.models.bgv_case import BGVType


def generate_verification_checklist(bgv_type: BGVType):

    checks = [
        "Database Check",
        "Criminal Check",
        "ID Check",
        "UAN Check"
    ]

    if bgv_type == BGVType.FULL:
        checks.extend([
            "Education Verification",
            "Employment Verification"
        ])

    return [
        {
            "check_name": check,
            "ai_assessment": "Not Assessed",
            "vendor_status": "Pending",
            "vendor_comments": None
        }
        for check in checks
    ]


def generate_document_checklist(bgv_type: BGVType):

    documents = {
        "mandatory": [
            "BGV Form",
            "Letter of Authorization",
            "Aadhaar Card",
            "PAN Card",
            "UAN Number / PF Service History"
        ],
        "optional": [
            "Passport"
        ],
        "conditional": []
    }

    if bgv_type == BGVType.FULL:

        documents["mandatory"].append(
            "Graduation Certificate"
        )

        documents["conditional"].extend([
            "Post-Graduation Certificate",
            "Previous Employment Offer Letter",
            "Appointment Letter",
            "Experience / Relieving Letter",
            "Last 3 Months Payslips",
            "Bank Statement",
            "Form 16"
        ])

    return documents
