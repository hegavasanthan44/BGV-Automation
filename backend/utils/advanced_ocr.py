"""Compatibility metadata only. No OCR or local text extraction."""
from dataclasses import dataclass
@dataclass
class Extraction:
    text: str
    method: str
    notes: list
    quality: dict

def extract_document(content, extension, **kwargs):
    return Extraction('', 'None', ['Local extraction retired; use approved Gemini review.'], {'partial':True,'observation':'Analysis unavailable','page_details':[]})

def add_diagnostics(result, extracted):
    result['extraction_quality']=extracted.quality
    result['field_observations']=[]
    return result

def evidence_summary(quality):
    return {key:quality.get(key) for key in ('version','observation','units_total','units_processed','ocr_word_count','ocr_mean_confidence','low_confidence_words','partial','characters_retained')}
