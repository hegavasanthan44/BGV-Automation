"""Bounded, offline extraction for fictional BGV documents.

OCR confidence is Tesseract's word-level estimate, not verification confidence.
No network, no document contents persisted by this module, no authenticity decisions.
"""
from dataclasses import dataclass
import csv
import io
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
import warnings

from PIL import Image, ImageOps

VERSION = "14.0"
MAX_PAGES = 10
MAX_TEXT = 20000
MAX_INPUT = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_SIDE = 2500
OCR_CALL_TIMEOUT = 15
OCR_TOTAL_SECONDS = 100
IMAGE_TYPES = (".jpg", ".jpeg", ".png")


@dataclass
class Extraction:
    text: str
    method: str
    notes: list
    quality: dict


def tesseract_executable():
    """Use configured executable, Windows installer location, or PATH."""
    configured = os.getenv("TESSERACT_CMD", "").strip()
    if configured:
        if Path(configured).is_file():
            return configured
        return shutil.which(configured)
    if os.name == "nt":
        for base in (os.getenv("ProgramFiles", r"C:\Program Files"),
                     os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            candidate = Path(base) / "Tesseract-OCR" / "tesseract.exe"
            if candidate.is_file():
                return str(candidate)
    return shutil.which("tesseract")


def parse_tsv(tsv):
    """Reconstruct lines and count recognized words with valid confidence values."""
    groups = {}
    scores = []
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row.get("level") != "5":
            continue
        word = (row.get("text") or "").strip()
        if not word:
            continue
        key = tuple(row.get(k) for k in ("page_num", "block_num", "par_num", "line_num"))
        groups.setdefault(key, []).append(word)
        try:
            score = float(row.get("conf", "-1"))
            if math.isfinite(score) and 0 <= score <= 100:
                scores.append(score)
        except (TypeError, ValueError):
            pass
    return "\n".join(" ".join(words) for words in groups.values()), scores


def prepare_image(image):
    """Respect EXIF orientation; flatten transparency; bounded grayscale contrast."""
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise ValueError("Image exceeds 25 megapixels.")
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, "white")
        canvas.paste(rgba, mask=rgba.getchannel("A"))
        image = canvas
    image = image.convert("L")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    return ImageOps.autocontrast(image, cutoff=0.5)


def ocr_image(image, executable, deadline):
    """Run Tesseract TSV locally in an isolated temporary directory.

    Return (text, confidence list, status); failures never print filenames or text.
    """
    if not executable:
        return "", [], "Engine unavailable"
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return "", [], "Time budget exhausted"
    try:
        processed = prepare_image(image)
        with tempfile.TemporaryDirectory(prefix="bgv_ocr_") as tmp:
            source = Path(tmp) / "page.png"
            processed.save(source, format="PNG")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "", [], "Time budget exhausted"
            command = [executable, str(source), "stdout", "-l", "eng", "--psm", "3", "tsv"]
            env = os.environ.copy()
            env.setdefault("OMP_THREAD_LIMIT", "1")
            proc = subprocess.run(command, capture_output=True, check=False,
                                  timeout=min(OCR_CALL_TIMEOUT, remaining), env=env)
            if proc.returncode:
                return "", [], "OCR failed"
            text, scores = parse_tsv(proc.stdout.decode("utf-8", errors="replace"))
        return text, scores, "Read" if text.strip() else "No readable OCR text"
    except subprocess.TimeoutExpired:
        return "", [], "OCR timed out"
    except (OSError, ValueError, Image.DecompressionBombError):
        return "", [], "OCR failed"


def normalize_line(line):
    return " ".join(unicodedata.normalize("NFKC", line).casefold().split())


def merge_text(native, raster):
    """Keep native lines first; remove exact normalized duplicate OCR lines only.

    Near-matches remain, because a one-character difference may be significant.
    """
    if not native.strip():
        return raster.strip()
    if not raster.strip():
        return native.strip()
    seen = {normalize_line(line) for line in native.splitlines() if line.strip()}
    novel = []
    for line in raster.splitlines():
        key = normalize_line(line)
        if key and key not in seen:
            novel.append(line.strip())
            seen.add(key)
    return "\n".join([native.strip(), *novel])


def page_record(number, mode, native, raster, scores, status, combined):
    average = round(sum(scores) / len(scores), 1) if scores else None
    return {"page": number, "mode": mode, "native_characters": len(native),
            "ocr_characters": len(raster), "combined_characters": len(combined),
            "ocr_status": status, "ocr_word_count": len(scores),
            "ocr_mean_confidence": average,
            "low_confidence_words": sum(score < 60 for score in scores)}


def extract_document(content, extension, *, ocr_runner=None):
    """Extract PDF native + raster text, images and ordinary DOCX text.

    The optional runner supports deterministic tests. The regular application
    uses the bounded local Tesseract process. Only non-sensitive diagnostics are
    stored by the integration; the existing comparison fields are unchanged.
    """
    extension = extension.lower()
    notes, pages, pieces, methods = [], [], [], set()
    all_scores = []
    total_units = 0
    incomplete = False
    executable = tesseract_executable()
    runner = ocr_runner or ocr_image
    deadline = time.monotonic() + OCR_TOTAL_SECONDS

    def add(number, mode, native="", raster="", scores=None, status="Not needed"):
        nonlocal incomplete
        scores = scores or []
        combined = merge_text(native, raster)
        pages.append(page_record(number, mode, native, raster, scores, status, combined))
        all_scores.extend(scores)
        pieces.append(combined)
        if mode in ("PDF text", "Mixed PDF") and native:
            methods.add("PDF text")
        if mode == "DOCX text" and native:
            methods.add("DOCX text")
        if status == "Read" and raster.strip():
            methods.add("Tesseract OCR")
        if status not in ("Read", "Not needed"):
            incomplete = True
            notes.append(f"Page/item {number}: {status}. Inspect original.")
        if not combined:
            incomplete = True
            notes.append(f"Page/item {number}: no readable text extracted.")
        if mode == "Mixed PDF":
            notes.append("Mixed PDF: native and OCR lines combined; near-duplicate or conflicting text requires inspection.")

    try:
        if not content or len(content) > MAX_INPUT:
            incomplete = True
            notes.append("Empty document or document exceeds 10 MiB.")
        elif extension == ".pdf":
            import fitz
            with fitz.open(stream=content, filetype="pdf") as pdf:
                total_units = len(pdf)
                if pdf.needs_pass:
                    incomplete = True
                    notes.append("Encrypted PDF; unable to extract.")
                else:
                    if total_units > MAX_PAGES:
                        incomplete = True
                        notes.append(f"Only the first {MAX_PAGES} PDF pages were processed.")
                    for idx in range(min(total_units, MAX_PAGES)):
                        native = ""
                        try:
                            page = pdf[idx]
                            native = page.get_text("text", sort=True).strip()
                            # Scan even mixed pages: visible raster images may contain certificate details.
                            has_image = bool(page.get_image_info())
                            if native and not has_image:
                                add(idx + 1, "PDF text", native)
                                continue
                            mode = "Mixed PDF" if native else "Scanned PDF"
                            scale = min(3.0, MAX_SIDE / max(page.rect.width, page.rect.height, 1))
                            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale),
                                                  colorspace=fitz.csRGB, alpha=False)
                            if pix.width * pix.height > MAX_IMAGE_PIXELS:
                                add(idx+1, mode, native, status="Rendered image exceeds limit")
                                continue
                            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                            raster, scores, status = runner(image, executable, deadline)
                            add(idx+1, mode, native, raster, scores, status)
                        except Exception:
                            add(idx+1, "PDF text" if native else "PDF unreadable",
                                native, status="Page extraction failed")
        elif extension in IMAGE_TYPES:
            total_units = 1
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as image:
                    if image.width * image.height > MAX_IMAGE_PIXELS:
                        add(1, "Image OCR", status="Image exceeds 25 megapixels")
                    else:
                        raster, scores, status = runner(image, executable, deadline)
                        add(1, "Image OCR", raster=raster, scores=scores, status=status)
        elif extension == ".docx":
            from docx import Document
            total_units = 1
            doc = Document(io.BytesIO(content))
            lines = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    lines.append(" | ".join(cell.text for cell in row.cells))
            add(1, "DOCX text", "\n".join(lines).strip())
            incomplete = True
            notes.append("DOCX embedded pictures, headers and complex content are not inspected.")
        else:
            incomplete = True
            notes.append("Unsupported extension.")
    except Exception:
        incomplete = True
        notes.append("Document could not be fully parsed.")

    text = "\n".join(piece for piece in pieces if piece).strip()
    if len(text) > MAX_TEXT:
        incomplete = True
        notes.append(f"Extracted text was truncated to {MAX_TEXT:,} characters.")
    text = text[:MAX_TEXT]
    average = round(sum(all_scores)/len(all_scores), 1) if all_scores else None
    low = sum(score < 60 for score in all_scores)
    if not text:
        observation = "No readable text"
        notes.append("No readable text extracted; inspect original manually.")
    elif incomplete:
        observation = "Partial extraction / inspect"
    elif any(p["ocr_status"] == "Read" and (
            p["ocr_mean_confidence"] is None or p["ocr_mean_confidence"] < 80 or
            p["low_confidence_words"] / max(p["ocr_word_count"], 1) >= 0.15)
            for p in pages):
        observation = "OCR caution / inspect"
        notes.append("OCR confidence is low or unavailable; compare with the original manually.")
    elif all_scores:
        observation = "OCR text available / inspect"
    else:
        observation = "Native text available / inspect"
    quality = {"version": VERSION, "observation": observation,
               "units_total": total_units, "units_processed": len(pages),
               "page_details": pages, "ocr_word_count": len(all_scores),
               "ocr_mean_confidence": average, "low_confidence_words": low,
               "partial": incomplete, "characters_retained": len(text)}
    return Extraction(text, " + ".join(sorted(methods)) or "None",
                      list(dict.fromkeys(notes)), quality)


def evidence_summary(quality):
    """Small metadata subset for workflow reports; no extracted raw text."""
    return {key: quality.get(key) for key in ("version","observation","units_total",
            "units_processed","ocr_word_count","ocr_mean_confidence",
            "low_confidence_words","partial","characters_retained")}

# These are literal observations from labeled text, not inferred values.
FIELD_PATTERNS = {
    "full_name": r"(?:full name|candidate name|name)",
    "date_of_birth": r"(?:date of birth|dob)",
    "graduation_year": r"graduation year",
    "qualification": r"(?:degree|qualification|educational qualification)",
    "institution": r"(?:institution|university|college)",
}

def observed_fields(text):
    records=[]
    for field,label in FIELD_PATTERNS.items():
        unique={}
        for match in re.finditer(r"(?im)^\s*"+label+r"\s*[:=]\s*([^\r\n]{1,150})",text):
            value=match.group(1).strip()
            if not value:continue
            normalized=normalize_line(value)
            if field=="date_of_birth":
                from datetime import datetime
                for fmt in ("%Y-%m-%d","%d/%m/%Y","%d-%m-%Y"):
                    try:
                        normalized=datetime.strptime(value,fmt).date().isoformat()
                        break
                    except ValueError:pass
            unique.setdefault(normalized,value)
            if len(unique)>=5:break
        if unique:
            records.append({"field":field,"values":list(unique.values()),
                            "observation":"Multiple values / inspect" if len(unique)>1 else "Literal text observed"})
        else:
            records.append({"field":field,"values":[],"observation":"Not extracted"})
    return records

def add_diagnostics(result, extracted):
    """Attach JSON metadata and bounded literal values; ambiguous fields are not compared."""
    result["extraction_quality"]=extracted.quality
    observed=observed_fields(extracted.text)
    result["field_observations"]=observed
    conflicts={row["field"] for row in observed if len(row["values"])>1}
    if conflicts:
        for comparison in result.get("comparisons",[]):
            if comparison.get("field") in conflicts:
                comparison["document_value"]=""
                comparison["observation"]="Not comparable"
        result["notes"]=list(dict.fromkeys([*result.get("notes",[]),
            "Multiple distinct literal values extracted for "+", ".join(sorted(conflicts))+
            "; compare against original manually."]))
    return result
