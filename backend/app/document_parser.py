import re
from io import BytesIO
from pathlib import PurePosixPath

from docx import Document
from pypdf import PdfReader

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 2_000_000
MAX_REQUIREMENTS = 1000
MEDIA_TYPES = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DocumentError(ValueError):
    pass


def document_name(filename: str) -> str:
    return PurePosixPath(filename.replace("\\", "/")).name[:255]


def parse_document(filename: str, content: bytes) -> tuple[str, list[dict[str, str]]]:
    extension = PurePosixPath(filename).suffix.lower()
    if extension not in MEDIA_TYPES:
        raise DocumentError("Choose a TXT, Markdown, PDF or DOCX document.")
    if not content or len(content) > MAX_FILE_BYTES:
        raise DocumentError("The document must be between 1 byte and 10 MB.")
    try:
        if extension in {".txt", ".md"}:
            lines = content.decode("utf-8-sig").splitlines()
            blocks = [{"location": f"Line {i}", "text": line.strip()} for i, line in enumerate(lines, 1) if line.strip()]
        elif extension == ".pdf":
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise DocumentError("Password-protected PDFs are not supported.")
            blocks = [{"location": f"Page {i}", "text": page.extract_text() or ""} for i, page in enumerate(reader.pages, 1)]
        else:
            doc = Document(BytesIO(content))
            blocks = []
            for i, item in enumerate(doc.iter_inner_content(), 1):
                if hasattr(item, "rows"):
                    for row_index, row in enumerate(item.rows, 1):
                        blocks.append({"location": f"Table {i}, row {row_index}", "text": " | ".join(cell.text for cell in row.cells)})
                else:
                    blocks.append({"location": f"Paragraph {i}", "text": item.text})
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("Could not read this document. Check its format and try again.") from exc
    blocks = [block for block in blocks if block["text"].strip()]
    if sum(len(block["text"]) for block in blocks) > MAX_TEXT_CHARS:
        raise DocumentError("The extracted document text is too large.")
    if not blocks:
        raise DocumentError("No readable text was found. Scanned PDFs require OCR before upload.")
    return MEDIA_TYPES[extension], blocks


def requirement_candidates(blocks: list[dict[str, str]]) -> list[dict[str, str]]:
    """Create editable review candidates while retaining their source location."""
    candidates = []
    for block in blocks:
        for part in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z])", block["text"]):
            statement = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", part).strip()
            if not statement:
                continue
            candidates.append({"statement": statement, "source_text": part.strip(), "source_location": block["location"]})
            if len(candidates) > MAX_REQUIREMENTS:
                raise DocumentError("This document exceeds the limit of 1,000 review candidates.")
    return candidates
