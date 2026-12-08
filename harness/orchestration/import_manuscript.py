"""Manuscript import + affected-section detection.

Imports authoritative originals (PDF/DOCX) into working Markdown chapters, records
the conversion workflow and any loss (formatting, citations, tables, equations) so
the authoritative source is never silently replaced, and detects which section(s)
changed (for event-driven, affected-section evaluation).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

CONVERTERS = ["pymupdf", "pdftotext", "docx2txt"]


@dataclass
class ImportResult:
    chapters: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    conversion_used: str = ""
    source_hash: str = ""


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_pdf_pymupdf(path: Path) -> str:
    try:
        import fitz  # PyMuPDF
    except ImportError as e:  # noqa: BLE001
        raise RuntimeError("pymupdf not installed (pip install 'researchos[pdf]')") from e
    doc = fitz.open(path)
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    return text


def _extract_pdf_pdftotext(path: Path) -> str:
    import subprocess

    try:
        out = subprocess.run(
            ["pdftotext", str(path), "-"], capture_output=True, text=True, timeout=120
        )
        return out.stdout
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:  # noqa: BLE001
        raise RuntimeError("pdftotext unavailable") from e


def extract_pdf_text(path: Path, preferred: str = "pymupdf") -> str:
    """Extract raw text from a PDF using the first available converter."""
    converters = [preferred] + [c for c in CONVERTERS if c != preferred]
    errs = []
    for conv in converters:
        try:
            if conv == "pymupdf":
                return _extract_pdf_pymupdf(path)
            if conv == "pdftotext":
                return _extract_pdf_pdftotext(path)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{conv}: {e}")
    raise RuntimeError("No PDF text extractor available. " + "; ".join(errs))


_CHAPTER_MARKER = re.compile(
    r"^\s*CHAPTER\s+([IVXLC]+|\d{1,2})[.:]?\s+(.{4,80})\s*$",
    re.IGNORECASE,
)
# A standalone numbered heading with NO explicit "CHAPTER" word is only a chapter
# when it looks like a top-level title (≥3 words, capitalized), not a list row.
_TOP_HEADING = re.compile(
    r"^\s*([IVXLC]+|\d{1,2})[.):]\s+([A-Z][A-Za-z&'()\-]{3,})(?:\s+[A-Z][A-Za-z&'()\-]{0,}){2,74}\s*$"
)
_NOISE_RE = re.compile(
    r"^\s*(\d{1,4}|Page\s+\d+|Figure\s+\d+|Table\s+\d+|Fig\.?\s+\d+|\d+[.:)])\s*$",
    re.IGNORECASE,
)


def split_into_chapters(text: str, title: str = "") -> dict[str, str]:
    """Conservative chapter split.

    Splits ONLY on unambiguous chapter headings: explicit ``CHAPTER N …`` lines or
    top-level capitalized numbered titles with ≥3 words. Page numbers, figure/table
    captions, numbered list rows, and reference fragments never split. If fewer than
    two clean markers are found, the whole text is kept as a single ``full`` chapter
    rather than fabricating bogus chapter boundaries.
    """
    lines = text.splitlines()
    markers: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        if _NOISE_RE.match(line):
            continue
        if len(line) > 90:
            continue
        m = _CHAPTER_MARKER.match(line) or _TOP_HEADING.match(line)
        if m and m.lastindex is not None and m.lastindex >= 2:
            title_ = (m.group(2) or "").strip()
            if title_ and not title_.endswith(".") and len(title_.split()) >= 2:
                markers.append((idx, f"{m.group(1)} {title_}".strip()))

    chapters: dict[str, str] = {}
    if 2 <= len(markers) <= 60:
        # Preserve everything before the first detected heading as front matter so
        # earlier chapters/content are never silently dropped.
        first_start = markers[0][0]
        prelude = "\n".join(lines[:first_start]).strip()
        if prelude:
            chapters["00-front-matter"] = prelude
        markers.append((len(lines), ""))
        for i in range(len(markers) - 1):
            start, title_ = markers[i]
            end = markers[i + 1][0]
            body = "\n".join(lines[start + 1 : end]).strip()
            if body:
                slug = re.sub(r"[^a-z0-9]+", "-", title_.lower()).strip("-")[:60]
                chapters[f"{i + 1:02d}-{slug}"] = f"# {title_}\n\n{body}"
    if not chapters:
        chapters["full"] = text  # no reliable structure -> keep authoritative whole
    return chapters


def import_manuscript(source_pdf: Path, dest_dir: Path, title: str = "") -> ImportResult:
    """Import a PDF original into Markdown chapter files under manuscript/chapters/."""
    result = ImportResult()
    dest_dir.mkdir(parents=True, exist_ok=True)

    result.source_hash = _hash_file(source_pdf)
    try:
        text = extract_pdf_text(source_pdf)
        result.conversion_used = "detected"
    except RuntimeError as e:
        result.warnings.append(str(e))
        return result

    chapters = split_into_chapters(text, title=title)

    # Write chapter files
    for key, body in chapters.items():
        (dest_dir / f"{key}.md").write_text(body, encoding="utf-8")

    result.chapters = chapters
    result.warnings.append(
        "Conversion to Markdown may lose formatting, tables, equations, and citation "
        "styles. The original PDF in manuscript/originals/ remains authoritative."
    )
    return result


def detect_changed_sections(old_hash: dict[str, str], new_files: dict[str, str]) -> list[str]:
    """Return section keys whose content changed (for affected-section evaluation)."""
    changed = []
    for key, content in new_files.items():
        h = hashlib.sha256(content.encode()).hexdigest()
        if old_hash.get(key) != h:
            changed.append(key)
    return changed