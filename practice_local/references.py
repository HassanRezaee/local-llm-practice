"""Optional local extraction of public regulatory PDF text. No remote services."""
from __future__ import annotations
import base64
import binascii
import io

MAX_PDF_BYTES = 4_000_000
MAX_PDF_BODY = 5_400_000
MAX_REFERENCE_CHARS = 100_000

class ReferenceError(Exception):
    pass

def extract_pdf(data):
    if not isinstance(data, dict) or set(data) != {"pdf"} or not isinstance(data["pdf"], str):
        raise ReferenceError("Provide one local PDF file.")
    if len(data["pdf"]) > (MAX_PDF_BYTES + 2) // 3 * 4:
        raise ReferenceError("PDF exceeds the 4 MB limit. Split the document locally.")
    try:
        raw = base64.b64decode(data["pdf"], validate=True)
    except (ValueError, binascii.Error):
        raise ReferenceError("Invalid PDF data.") from None
    if not raw.startswith(b"%PDF-") or len(raw) > MAX_PDF_BYTES:
        raise ReferenceError("Only PDF files up to 4 MB are supported.")
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ReferenceError("Install pypdf locally or paste the document text instead.") from None
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted or len(reader.pages) > 80:
            raise ReferenceError("Encrypted PDFs or PDFs over 80 pages are not supported.")
        parts = []
        count = 0
        for i, page in enumerate(reader.pages, 1):
            content = (page.extract_text() or "").strip()
            if not content:
                continue
            section = f"[Page {i}]\n{content}"
            count += len(section) + 2
            if count > MAX_REFERENCE_CHARS:
                raise ReferenceError("Extracted text is too long. Split the document into smaller parts.")
            parts.append(section)
        if not parts:
            raise ReferenceError("No selectable text was found. Use local OCR or paste the text.")
        return "\n\n".join(parts)
    except ReferenceError:
        raise
    except Exception:
        raise ReferenceError("This PDF could not be read locally. Paste its text instead.") from None
