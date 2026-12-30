from datetime import date
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator


class CandidateForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: date
    phone: str = Field(min_length=7, max_length=30)
    current_address: str = Field(min_length=5, max_length=1000)
    previous_addresses: str = Field(default="", max_length=2000)
    education_details: str = Field(default="", max_length=3000)
    employment_details: str = Field(default="", max_length=3000)
    uan: str = Field(default="", max_length=40)
    reference_details: str = Field(default="", max_length=2000)
    consent: bool
    gemini_original_consent: bool = False
    gemini_visual_consent: StrictBool = False
    company_data: dict | None = None

    @field_validator("date_of_birth")
    @classmethod
    def validate_birth_date(cls, value):
        if value > date.today() or value.year < 1900:
            raise ValueError("Enter a valid date of birth.")
        return value
# PHASE13_INTEGRATION
