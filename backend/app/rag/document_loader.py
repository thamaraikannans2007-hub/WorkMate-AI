from dataclasses import dataclass
from pathlib import Path

import pymupdf


@dataclass(frozen=True)
class DocumentPage:
    text: str
    page_number: int | None


def load_document(path: Path) -> list[DocumentPage]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with pymupdf.open(path) as document:
            pages = []
            for index, page in enumerate(document):
                text = page.get_text().strip()
                if text:
                    pages.append(DocumentPage(text=text, page_number=index + 1))
            return pages
    if suffix == ".txt":
        text = path.read_text(encoding="utf-8-sig").strip()
        return [DocumentPage(text=text, page_number=None)] if text else []
    raise ValueError(f"Unsupported policy document type: {suffix or '(no extension)'}")
