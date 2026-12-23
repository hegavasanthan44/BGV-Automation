"""Token and upload checks for the localhost development prototype."""
import hashlib
import io
import secrets
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 10 * 1024 * 1024
MAX_FILES = 40
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".jpg", ".jpeg", ".png"}


def new_token():
    return secrets.token_urlsafe(32)


def token_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def safe_filename(filename):
    name = PurePosixPath((filename or "").replace("\\", "/")).name
    if not name or len(name) > 180 or any(ord(c) < 32 for c in name):
        raise ValueError("Invalid file name.")
    return name


def validate_upload(filename, data):
    name = safe_filename(filename)
    extension = PurePosixPath(name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF, DOCX, JPG, JPEG and PNG files are allowed.")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("File must be between 1 byte and 10 MB.")
    valid = False
    if extension == ".pdf":
        valid = data.startswith(b"%PDF-")
    elif extension in {".jpg", ".jpeg"}:
        valid = data.startswith(b"\xff\xd8\xff")
    elif extension == ".png":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif extension == ".docx":
        try:
            with ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
                valid = (
                    {"[Content_Types].xml", "word/document.xml"} <= names
                    and not any("vbaproject" in n.lower() for n in names)
                    and not any(i.flag_bits & 1 for i in archive.infolist())
                    and sum(i.file_size for i in archive.infolist()) <= 50 * 1024 * 1024
                )
        except (BadZipFile, OSError, ValueError):
            valid = False
    if not valid:
        raise ValueError("File content does not match its extension.")
    return name, extension


def allowed_documents(checklist):
    return list(dict.fromkeys(
        item for group in ("mandatory", "optional", "conditional")
        for item in checklist.get(group, [])
    ))


def missing_documents(checklist, received):
    return [name for name in checklist.get("mandatory", []) if name not in received]
