"""Citation parsing, DOI validation, and citation↔reference matching.

Layer A deterministic checks: DO NOT call AI here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s]+$")
# APA-like in-text citation: (Author, 2019) or (Author, 2019, p. 12)
IN_TEXT_RE = re.compile(r"\(([^()]*\d{4}[^()]*)\)")
YEAR_RE = re.compile(r"(19|20)\d{2}")

# A DOI in reference lines: either after "doi:" or "https://doi.org/" or bare.
DOI_INLINE_RE = re.compile(r"10\.\d{4,9}/\S+")
DOI_URL_RE = re.compile(r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/\S+)")


@dataclass
class Citation:
    raw: str
    authors: str = ""
    year: int | None = None
    pages: str = ""


@dataclass
class CitationReport:
    findings: list[dict] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    unmatched_citations: list[str] = field(default_factory=list)
    unused_references: list[str] = field(default_factory=list)
    duplicate_references: list[str] = field(default_factory=list)
    invalid_dois: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(
            f["severity"]
            in ("Critical", "Major", "Moderate")
            for f in self.findings
        )


def validate_doi(doi: str) -> bool:
    """Validate a DOI identifier structurally (metadata existence is separate)."""
    trimmed = doi.strip()
    if not trimmed:
        return False
    m = DOI_RE.match(trimmed)
    if not m:
        return False
    # Basic checksum sanity: no spaces, reasonable length.
    return 3 <= len(trimmed) <= 255


def extract_dois(text: str) -> list[tuple[str, int]]:
    """Return (doi, position) matches for DOIs embedded in text."""
    out: list[tuple[str, int]] = []
    for m in DOI_INLINE_RE.finditer(text):
        out.append((m.group(0).rstrip(".,;)"), m.start()))
    return out


def parse_citations(text: str) -> list[Citation]:
    """Parse parenthetical in-text citations from a manuscript section."""
    out: list[Citation] = []
    for m in IN_TEXT_RE.finditer(text):
        inner = " ".join(m.group(1).split())  # collapse newlines/spaces
        parts = [p.strip() for p in inner.split(";") if p.strip()]
        for part in parts:
            low = part.lower()
            if "e.g." in low or "i.e." in low:
                continue
            if "," not in part and not YEAR_RE.search(part):
                continue
            year_m = YEAR_RE.search(part)
            if not year_m:
                continue
            year = int(year_m.group(0))
            authors = part[: year_m.start()].strip(" ,")
            # Skip authorless / year-only fragments such as "(2024)" or "see 2023".
            # Require a real surname spelled with letters.
            if not re.search(r"[A-Za-z]{2,}", authors or ""):
                continue
            pages = ""
            pm = re.search(r"p\.?\s*([\d\-]+)", part)
            if pm:
                pages = pm.group(1)
            out.append(Citation(raw=part, authors=authors, year=year, pages=pages))
    return out


def normalize_reference_title(ref: str) -> str:
    return re.sub(r"\s+", " ", ref).strip()


def check_citations(text: str, reference_bib: str | list[str]) -> CitationReport:
    """Deterministic citation↔reference matching on a manuscript section + bib."""
    report = CitationReport()

    if isinstance(reference_bib, str):
        all_lines = reference_bib.splitlines()
    else:
        all_lines = list(reference_bib)

    # Ignore BibTeX structure and comment lines; keep only real reference-like rows.
    refs_raw = [
        l for l in all_lines
        if l.strip()
        and not l.lstrip().startswith("%")          # BibTeX comment
        and not l.lstrip().startswith("@")           # @article{..., key
        and " = " not in l                            # field assignments (author = {...})
        and not l.strip().startswith(("}", "{"))
    ]
    # Trim trailing field separators like "	".
    refs_raw = [l.rstrip(",\t").strip() for l in refs_raw if l.strip()]

    # For each reference line, capture (author surname, year) as a "surname, year" key.
    ref_keys: list[str] = []
    for ref in refs_raw:
        year_m = YEAR_RE.search(ref)
        year = year_m.group(0) if year_m else ""
        # surname = first capitalized token(s) up to a comma
        m_surname = re.match(r"^([^,.]+)", ref.strip())
        surname = (m_surname.group(1) if m_surname else "").split()[-1]
        ref_keys.append(f"{surname.lower()} {year}".strip())
        report.references.append(normalize_reference_title(ref))

    # Detect duplicate references by normalized key
    seen: dict[str, int] = {}
    for rk in ref_keys:
        seen[rk] = seen.get(rk, 0) + 1
    for rk, count in seen.items():
        if count > 1:
            report.duplicate_references.append(rk)

    citations = parse_citations(text)
    report.citations = citations

    matched: set[str] = set()
    # Match each in-text citation surname+year against reference keys and DOIs.
    bib_text = "\n".join(reference_bib.splitlines() if isinstance(reference_bib, str) else reference_bib)
    bib_dois = {d.lower() for d, _ in extract_dois(bib_text)}

    for cit in citations:
        surname = cit.authors.split(",")[0].strip().lower()
        matched_key = False
        # surname, year in reference keys?
        for rk in ref_keys:
            if surname and rk.startswith(surname):
                matched_key = True
                break
        # DOI in citation?
        doi_hit = any(d in cit.raw.lower() for d in bib_dois)
        if not (matched_key or doi_hit):
            report.unmatched_citations.append(cit.raw)

    # Unused references: keys never matched by any citation surname
    all_surnames = {c.authors.split(",")[0].strip().lower() for c in citations if c.authors}
    for rk, ref in zip(ref_keys, refs_raw):
        if all(not rk.startswith(s) for s in all_surnames if s):
            report.unused_references.append(normalize_reference_title(ref))

    # Invalid DOIs anywhere
    for doi, _ in extract_dois(text):
        if not validate_doi(doi):
            report.invalid_dois.append(doi)

    if report.unmatched_citations:
        report.findings.append(
            {
                "severity": "Major",
                "category": "citation-reference-mismatch",
                "detail": f"{len(report.unmatched_citations)} in-text citations have no matching reference",
                "items": report.unmatched_citations,
            }
        )
    if report.unused_references:
        report.findings.append(
            {
                "severity": "Minor",
                "category": "unused-reference",
                "detail": f"{len(report.unused_references)} bibliography entries are not cited in text",
                "items": report.unused_references,
            }
        )
    if report.duplicate_references:
        report.findings.append(
            {
                "severity": "Moderate",
                "category": "duplicate-reference",
                "detail": f"{len(report.duplicate_references)} duplicate (~key) reference entries detected",
                "items": report.duplicate_references,
            }
        )
    if report.invalid_dois:
        report.findings.append(
            {
                "severity": "Major",
                "category": "invalid-doi",
                "detail": "Malformed DOI identifier(s) in document",
                "items": report.invalid_dois,
            }
        )
    return report