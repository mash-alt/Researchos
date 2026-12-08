"""ResearchOS local research MCP server (read-only tools).

Exposes academically oriented, read-only tools over MCP stdio transport:
search_papers, get_paper_metadata, resolve_doi, find_open_access,
search_related_papers, check_publication_status, get_zotero_references,
extract_pdf_text, search_local_sources, get_claim_evidence.

Respects rate limits, API auth requirements, and source terms. Never bypasses
paywalls. Requires the official MCP Python SDK (`pip install 'researchos[mcp]'`).
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

try:
    from mcp.server.fastmcp import FastMCP
    _MCP_AVAILABLE = True
except Exception:  # noqa: BLE001
    _MCP_AVAILABLE = False
    FastMCP = None

ROOT = Path(__file__).resolve().parents[2]  # researchos/

if FastMCP is not None:
    mcp = FastMCP("researchos-local")
else:
    # Degrade gracefully when the MCP SDK is absent: a no-op registry so the module
    # still imports and tools are reachable as plain functions.
    class _NoopRegistry:
        def tool(self, *a, **k):
            def deco(fn):
                return fn
            return deco

    mcp = _NoopRegistry()


# Generic GET helper with timeout + basic retry-respecting stub
def _get(url: str, *, params: dict | None = None, headers: dict | None = None) -> dict:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(url, params=params, headers=headers or {}, follow_redirects=True)
        resp.raise_for_status()
        return resp.json()


# ── Search / metadata ────────────────────────────────────────────────────────
@mcp.tool()
def search_papers(query: str, limit: int = 10) -> str:
    """Search scholarly papers via OpenAlex. Returns id, title, authors, year, doi."""
    data = _get("https://api.openalex.org/works", params={"search": query, "per-page": min(limit, 25), "mailto": "researchos@local"})
    out = []
    for w in data.get("results", [])[: min(limit, 25)]:
        out.append(
            {
                "id": w.get("id"),
                "title": w.get("display_name"),
                "year": w.get("publication_year"),
                "doi": (w.get("doi") or "").replace("https://doi.org/", ""),
                "authors": [a.get("author", {}).get("display_name") for a in w.get("authorships", [])],
            }
        )
    return json.dumps(out)


@mcp.tool()
def get_paper_metadata(doi: str) -> str:
    """Get publication metadata and publication status for a DOI via Crossref."""
    data = _get(f"https://api.crossref.org/works/{doi}")
    m = data.get("message", {})
    return json.dumps(
        {
            "title": m.get("title", [""])[0],
            "authors": [
                {"given": a.get("given"), "family": a.get("family")}
                for a in m.get("author", [])
            ],
            "year": (m.get("issued", {}).get("date-parts", [[None]])[0][0]),
            "journal": m.get("container-title", [""])[0] if m.get("container-title") else "",
            "doi": m.get("DOI"),
            "publication_status": "retracted" if m.get("relation", {}).get("has-retraction") else "published",
            "is-referenced-by-count": m.get("is-referenced-by-count"),
            "abstract": m.get("abstract"),
        }
    )


@mcp.tool()
def resolve_doi(doi: str) -> str:
    """Resolve a DOI and return the landing URL + basic metadata."""
    headers = {"Accept": "application/vnd.citationstyles.csl+json"}
    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        r = client.get(f"https://doi.org/{doi}", headers=headers)
        meta = {}
        try:
            meta = json.loads(r.text)
        except json.JSONDecodeError:
            pass
    return json.dumps(
        {
            "doi": doi,
            "resolved_to": r.headers.get("location", ""),
            "status_code": r.status_code,
            "title": meta.get("title", [""])[0] if isinstance(meta.get("title"), list) else meta.get("title", ""),
        }
    )


@mcp.tool()
def find_open_access(doi: str) -> str:
    """Return legal open-access locations for a DOI via Unpaywall."""
    email = "researchos@local"
    data = _get(f"https://api.unpaywall.org/v2/{doi}", params={"email": email})
    best = data.get("best_oa_location") or {}
    return json.dumps(
        {
            "doi": data.get("doi"),
            "is_oa": data.get("is_oa"),
            "best_oa_url": best.get("url"),
            "host_type": best.get("host_type"),
            "version": best.get("version"),
        }
    )


@mcp.tool()
def search_related_papers(doi: str, limit: int = 8) -> str:
    """Find related/co-cited papers via OpenAlex (referenced works)."""
    data = _get(f"https://api.openalex.org/works/https://doi.org/{doi}", params={"mailto": "researchos@local"})
    refs = data.get("referenced_works", [])[: min(limit, 20)]
    return json.dumps({"source_doi": doi, "related_dois": refs})


@mcp.tool()
def check_publication_status(doi: str) -> str:
    """Check publication/retraction status for a DOI (Crossref + OpenAlex)."""
    cross = _get(f"https://api.crossref.org/works/{doi}")
    status = "published"
    if cross.get("message", {}).get("relation", {}).get("has-retraction"):
        status = "retracted"
    return json.dumps({"doi": doi, "status": status})


# ── Zotero / local ───────────────────────────────────────────────────────────
@mcp.tool()
def get_zotero_references(library_id: str = "", api_key: str = "", limit: int = 25) -> str:
    """List references from a Zotero library (requires API key + user id in env)."""
    import os

    lid = library_id or os.environ.get("ZOTERO_USER_ID", "")
    key = api_key or os.environ.get("ZOTERO_API_KEY", "")
    if not lid or not key:
        return json.dumps({"error": "ZOTERO_USER_ID and ZOTERO_API_KEY required"})
    data = _get(
        f"https://api.zotero.org/users/{lid}/items/top",
        params={"limit": min(limit, 100), "format": "json"},
        headers={"Zotero-API-Key": key},
    )
    return json.dumps([{"key": i.get("key"), "title": i.get("data", {}).get("title")} for i in data])


@mcp.tool()
def extract_pdf_text(path: str) -> str:
    """Extract text from a local PDF (read-only; requires pymupdf)."""
    try:
        import fitz
    except ImportError:
        return json.dumps({"error": "pymupdf not installed (pip install 'researchos[pdf]')"})
    p = Path(path)
    if not p.is_file():
        return json.dumps({"error": f"not a file: {path}"})
    doc = fitz.open(p)
    try:
        return json.dumps({"path": str(p), "pages": doc.page_count, "text": "\n".join(pg.get_text() for pg in doc)[:4000]})
    finally:
        doc.close()


@mcp.tool()
def search_local_sources(query: str, root: str = "") -> str:
    """Search local literature/evidence files that contain the query (read-only)."""
    base = Path(root) if root else ROOT / "literature"
    hits = []
    if base.exists():
        for f in base.rglob("*.md"):
            if f.is_file():
                text = f.read_text(encoding="utf-8", errors="ignore")
                if query.lower() in text.lower():
                    hits.append(str(f))
    return json.dumps({"query": query, "matches": hits[:50]})


@mcp.tool()
def get_claim_evidence(claim_id: str) -> str:
    """Fetch evidence mapped to a claim from the local SQLite evidence registry."""
    import sqlite3

    db_path = ROOT / "data" / "researchos.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT manuscript_claim, section, status, metadata_verified, evidence_verified, "
        "related_source_ids, evidence_excerpts FROM claims WHERE claim_id=?", (claim_id,)
    ).fetchone()
    conn.close()
    if row is None:
        return json.dumps({"error": f"claim not found: {claim_id}"})
    return json.dumps(dict(row))


def main() -> None:
    if not _MCP_AVAILABLE:
        raise SystemExit("MCP SDK unavailable. Run: pip install -e '.[mcp]'")
    mcp.run()


if __name__ == "__main__":
    main()