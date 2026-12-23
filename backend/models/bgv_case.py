
from pydantic import BaseModel, EmailStr, Field
from enum import Enum


class BGVType(str, Enum):
    INTERMITTENT = "Intermittent"
    FULL = "Full"


class BGVCaseCreate(BaseModel):
    candidate_name: str = Field(min_length=2)
    candidate_email: EmailStr
    recruiter_email: EmailStr
    vendor_name: str = "Matrix"
    vendor_email: EmailStr
    bgv_type: BGVType
