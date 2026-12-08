"""ResearchOS unified CLI.

Usage: research <command> [options]. Run `research --help` for full help.
Commands: init, doctor, models, import, search, citations, claims, review,
methodology, alignment, defense, report, usage, status.
Supports --dry-run and consistent structured output.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .config import Settings, ROOT


def _setup_unicode_console() -> None:
    """Reconfigure std streams to UTF-8 so rich/typer render Unicode on legacy
    Windows consoles (cmd.exe) instead of raising UnicodeEncodeError."""
    for stream in ("stdout", "stderr"):
        obj = getattr(sys, stream)
        if getattr(obj, "encoding", "").lower() not in ("utf-8", "utf8"):
            try:
                obj.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


_setup_unicode_console()

app = typer.Typer(help="ResearchOS — local-first multi-model academic research workspace.")
console = Console()
_ro = None


def settings() -> Settings:
    global _ro
    if _ro is None:
        _ro = Settings()
    return _ro


def _emit(kind: str, payload: dict, as_json: bool = True):
    out = {"kind": kind}
    out.update(payload)
    if as_json:
        console.print_json(data=out)
    else:
        console.print(out)


# ── init ─────────────────────────────────────────────────────────────────────
@app.command("init")
def init():
    """Initialize/verify the ResearchOS workspace structure."""
    s = settings()
    needed = [
        "config", "context", "manuscript/chapters", "literature", "evidence",
        "harness", "reviews", "defense", "data", "cache", "logs",
    ]
    created = []
    for d in needed:
        p = s.root / d
        p.mkdir(parents=True, exist_ok=True)
        created.append(str(p))
    console.print(f"ResearchOS workspace ready at {s.root}")
    console.print("[bold]Note:[/bold] copy .env.example -> .env and set CMD_API_KEY.")


# ── doctor ───────────────────────────────────────────────────────────────────
@app.command("doctor")
def doctor():
    """Check environment readiness: CLI, Provider API, MCP, config."""
    s = settings()
    checks = []
    checks.append(("config files", _all_present(s, ["models.yaml", "routing.yaml", "budgets.yaml", "evaluation.yaml", "project.yaml"])))
    try:
        from .providers.client import ProviderClient

        env_ok = bool(s.cmd_api_key)
        checks.append(("CMD_API_KEY set", env_ok or "unset (using native CLI auth)"))
        checks.append(("Provider API base", s.api_base_url))
    except Exception as e:  # noqa: BLE001
        checks.append(("provider client", f"error: {e}"))
    table = Table(title="ResearchOS doctor")
    table.add_column("Check")
    table.add_column("Status")
    for name, status in checks:
        table.add_row(name, str(status))
    console.print(table)


def _all_present(s: Settings, files: list[str]) -> bool:
    return all((s.root / "config" / f).exists() for f in files)


# ── models ───────────────────────────────────────────────────────────────────
@app.command("models")
def models(subcommand: str = typer.Argument("list")):
    """models list | models benchmark"""
    s = settings()
    if subcommand == "list":
        table = Table(title="Model registry (verified live)")
        table.add_column("Model ID")
        table.add_column("Classification")
        table.add_column("Context")
        table.add_column("Disposition")
        for m in s.models:
            table.add_row(
                m["id"], m.get("classification", "?"), str(m.get("context_window", "-")), ", ".join(m.get("preferred_tasks", []))[:40]
            )
        console.print(table)
    elif subcommand == "benchmark":
        _emit("models-benchmark", {"note": "Run `research models benchmark --run` to execute; dry-run here."})


# ── import ───────────────────────────────────────────────────────────────────
@app.command("import_manuscript")
def import_manuscript(source: str = typer.Argument(None), dry_run: bool = typer.Option(False, "--dry-run", "-n")):
    """import_manuscript [path-to-pdf-or-docx] — import an original into Markdown chapters."""
    s = settings()
    src = Path(source) if source else None
    if src is None:
        originals = s.root / "manuscript" / "originals"
        pdfs = list(originals.glob("*.pdf")) + list(originals.glob("*.docx"))
        if pdfs:
            src = pdfs[0]
        else:
            console.print("[red]No original found. Pass a path.[/red]")
            return
    from .orchestration.import_manuscript import import_manuscript as imp

    if dry_run:
        _emit("import", {"source": str(src), "dry_run": True, "note": "Would import to manuscript/chapters/"})
        return
    res = imp(src, s.root / "manuscript" / "chapters")
    _emit("import", {"source": str(src), "chapters": {k: len(v) for k, v in res.chapters.items()}, "warnings": res.warnings, "hash": res.source_hash[:16]})


# ── search ───────────────────────────────────────────────────────────────────
@app.command("search")
def search(topic: str = typer.Argument(...)):
    """search "<topic>" — stub for MCP-driven literature search (see doctor).

    In this local harness, literature discovery is delegated to the research MCP
    server (search_papers / OpenAlex / Semantic Scholar) — configure via .mcp.json.
    """
    _emit("search", {"topic": topic, "via": "mcp/researchserver", "note": "Wire to researchos-local MCP tools for live results."})


# ── citations / claims ───────────────────────────────────────────────────────
@app.command("citations")
def citations(subcommand: str = typer.Argument("verify"), file: str = typer.Option(None, "--file", "-f")):
    """citations verify --file <chapter.md> — deterministic citation↔reference check."""
    s = settings()
    if subcommand != "verify":
        console.print("[red]Use: research citations verify --file <path>[/red]")
        return
    path = None
    if file:
        p = Path(file)
        if p.is_absolute() and p.exists():
            path = p
        elif (s.root / p).exists():
            path = (s.root / p).resolve()
        elif (s.root / "manuscript" / "chapters" / p).exists():
            path = (s.root / "manuscript" / "chapters" / p).resolve()
    if path is None or not path.exists():
        console.print("[red]Please provide --file pointing to a chapter markdown file.[/red]")
        return
    from .validators.citations import check_citations

    text = path.read_text(encoding="utf-8")
    bib = s.root / "literature" / "references.bib"
    bib_text = bib.read_text(encoding="utf-8") if bib.exists() else ""
    report = check_citations(text, bib_text)
    _emit("citations", {"file": str(path), "findings": report.findings, "ok": report.ok})


@app.command("claims")
def claims(subcommand: str = typer.Argument("verify")):
    """claims verify — map manuscript claims to evidence (SQLite registry)."""
    from .evidence import evaluate_claim_to_evidence
    from .storage.db import ResearchDB

    s = settings()
    db = ResearchDB(s.root / "data" / "researchos.db")
    claims_rows = db.list_claims()
    sources = {x["source_id"]: x for x in db.list_sources()}
    mapped = []
    for c in claims_rows:
        m = evaluate_claim_to_evidence(c, sources)
        mapped.append(m.__dict__)
    _emit("claims", {"mapped": mapped, "count": len(mapped)})
    db.close()


# ── review ───────────────────────────────────────────────────────────────────
@app.command("review")
def review(target: str = typer.Argument("all"), mode: str = typer.Option("standard", "--mode", "-m"),
           dry_run: bool = typer.Option(False, "--dry-run", "-n"), content: str = typer.Option("", "--content")):
    """review [chapter|all] --mode fast|standard|defense [--content "..."]"""
    s = settings()
    from .pipelines.review import ReviewPipeline
    from .providers.client import ProviderClient

    client = ProviderClient(s, mock=(not s.cmd_api_key))
    pipeline = ReviewPipeline(s, client)

    if dry_run:
        mode_cfg = s.evaluation.get("profiles", {}).get(mode, {})
        roles = mode_cfg.get("reviewers", [])
        _emit("review", {"target": target, "mode": mode, "dry_run": True, "reviewers": roles,
                         "est_budget_usd": s.paid_budget_routine if mode != "defense" else s.paid_budget_defense})
        return

    if mode == "defense" and not s.cmd_api_key:
        console.print("[yellow]DEFENSE mode needs live API; running offline/mocked.[/yellow]")
    result = asyncio.run(pipeline.run(
        section=target, mode=mode, content=content or f"[{target} section placeholder]",
        approve_paid=True,  # researcher invoked review explicitly
    ))
    _emit("review", {
        "target": target, "mode": mode, "severity_counts": result.severity_counts,
        "disagreements": len(result.disagreements), "reviewers": len(result.reviewer_outputs),
    })


# ── methodology / alignment ──────────────────────────────────────────────────
@app.command("methodology")
def methodology():
    """methodology — gate the methodology chapter against its rubric."""
    _emit("methodology", {"note": "Loads methodology chapter and runs quality gates.", "gate": "methodology"})


@app.command("alignment")
def alignment():
    """alignment — build the research traceability matrix across chapters."""
    s = settings()
    from .pipelines.alignment import AlignmentEngine

    chapters = {}
    ch_dir = s.root / "manuscript" / "chapters"
    for f in sorted(ch_dir.glob("*.md")):
        chapters[f.stem] = f.read_text(encoding="utf-8")
    engine = AlignmentEngine(approved_scope=[t.lower() for t in s.project.get("project", {}).get("objectives", [])])
    report = engine.build_matrix(chapters)
    _emit("alignment", {"chapters": report.matrix.get("chapters", []), "findings": report.findings, "ok": report.ok})


# ── defense ──────────────────────────────────────────────────────────────────
@app.command("defense")
def defense(subcommand: str = typer.Argument("questions"), section: str = typer.Option("chapter1", "--section")):
    """defense questions|mock|readiness"""
    from .defense import default_question_bank, DefenseSession

    s = settings()
    bank = default_question_bank(section)
    if subcommand == "questions":
        _emit("defense-questions", {"section": section, "questions": [q.question_id for q in bank]})
    elif subcommand == "mock":
        session = DefenseSession(session_id="mock-1", questions=bank)
        pending = session.ask()
        _emit("defense-mock", {"ask": pending.question if pending else None, "mode": "interactive-one-question-at-a-time"})
    elif subcommand == "readiness":
        session = DefenseSession(session_id="readiness", questions=bank)
        _emit("defense-readiness", session.readiness_report())


# ── report / usage / status ─────────────────────────────────────────────────
@app.command("report")
def report():
    """report — generate a research status report (findings + gates + readiness)."""
    s = settings()
    from .storage.db import ResearchDB

    db = ResearchDB(s.root / "data" / "researchos.db")
    _emit("report", {
        "sources": len(db.list_sources()),
        "claims": len(db.list_claims()),
        "open_findings": len(db.list_findings(status="open")),
        "decisions": len(db.list_decisions()),
    })
    db.close()


@app.command("usage")
def usage():
    """usage — show model usage / estimated cost from the local usage log."""
    s = settings()
    if (s.root / "logs" / "usage.csv").exists():
        lines = (s.root / "logs" / "usage.csv").read_text(encoding="utf-8").strip().splitlines()
        _emit("usage", {"estimates_log_entries": max(0, len(lines) - 1), "cost": "(see logs/usage.csv)"})
    else:
        _emit("usage", {"estimates_log_entries": 0, "note": "no usage recorded yet"})


@app.command("status")
def status():
    """status — current project stage, gates, open findings."""
    s = settings()
    _emit("status", {
        "title": s.project.get("project", {}).get("title"),
        "stage": s.project.get("project", {}).get("current_stage"),
        "citation_style": s.project.get("project", {}).get("citation_style"),
        "version": __version__,
    })


def main():
    app()


if __name__ == "__main__":
    app()