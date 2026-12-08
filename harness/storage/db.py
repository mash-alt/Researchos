"""SQLite-backed evidence registry and research memory.

Sources, claims, findings, decisions, and usage are persisted in a single local
SQLite database (``data/researchos.db``) and can be exported to JSON/CSV.
"""
from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ResearchDB:
    def __init__(self, path: Path | None = None):
        self.path = path or Path("data/researchos.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        c = self._conn
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                source_id TEXT PRIMARY KEY,
                title TEXT, authors TEXT, year INTEGER,
                publisher TEXT, doi TEXT, url TEXT,
                source_type TEXT, publication_status TEXT,
                access_date TEXT, full_text_available INTEGER DEFAULT 0,
                verification_status TEXT DEFAULT 'unverified',
                relevant_sections TEXT, evidence_excerpts TEXT,
                related_claim_ids TEXT, limitations TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY,
                manuscript_claim TEXT, section TEXT,
                status TEXT DEFAULT 'Unverified',
                metadata_verified INTEGER DEFAULT 0,
                evidence_verified INTEGER DEFAULT 0,
                related_source_ids TEXT, evidence_excerpts TEXT,
                notes TEXT, updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS findings (
                finding_id TEXT PRIMARY KEY,
                model TEXT, section TEXT, passage TEXT,
                severity TEXT, category TEXT, explanation TEXT,
                evidence TEXT, confidence REAL, uncertainty TEXT,
                recommended_correction TEXT, defense_impact TEXT,
                status TEXT DEFAULT 'open', updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS decisions (
                decision_id TEXT PRIMARY KEY,
                title TEXT, body TEXT, status TEXT,
                category TEXT, decided_by TEXT,
                supersedes TEXT, timestamp TEXT
            );
            CREATE TABLE IF NOT EXISTS usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, task TEXT, model TEXT,
                input_tokens INTEGER, output_tokens INTEGER,
                est_cost_usd REAL, cached INTEGER, ok INTEGER
            );
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY, value TEXT
            );
            """
        )
        self._conn.commit()

    # ── sources ───────────────────────────────────────────────────────────────
    def upsert_source(self, s: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO sources
               (source_id,title,authors,year,publisher,doi,url,source_type,
                publication_status,access_date,full_text_available,verification_status,
                relevant_sections,evidence_excerpts,related_claim_ids,limitations,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                s["source_id"],
                s.get("title", ""),
                json.dumps(s.get("authors", [])),
                s.get("year"),
                s.get("publisher", ""),
                s.get("doi", ""),
                s.get("url", ""),
                s.get("source_type", ""),
                s.get("publication_status", "unknown"),
                s.get("access_date", ""),
                1 if s.get("full_text_available") else 0,
                s.get("verification_status", "unverified"),
                json.dumps(s.get("relevant_sections", [])),
                json.dumps(s.get("evidence_excerpts", [])),
                json.dumps(s.get("related_claim_ids", [])),
                json.dumps(s.get("limitations", [])),
                _now(),
            ),
        )
        self._conn.commit()

    def list_sources(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM sources").fetchall()
        return [dict(r) for r in rows]

    def export_sources(self, path: Path, *, as_json: bool = False) -> None:
        rows = self.list_sources()
        path.parent.mkdir(parents=True, exist_ok=True)
        if as_json:
            path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        else:
            keys = list(rows[0].keys()) if rows else []
            with path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=keys)
                w.writeheader()
                w.writerows(rows)

    # ── claims ────────────────────────────────────────────────────────────────
    def upsert_claim(self, cl: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO claims
               (claim_id,manuscript_claim,section,status,metadata_verified,evidence_verified,
                related_source_ids,evidence_excerpts,notes,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                cl["claim_id"],
                cl.get("manuscript_claim", ""),
                cl.get("section", ""),
                cl.get("status", "Unverified"),
                1 if cl.get("metadata_verified") else 0,
                1 if cl.get("evidence_verified") else 0,
                json.dumps(cl.get("related_source_ids", [])),
                json.dumps(cl.get("evidence_excerpts", [])),
                cl.get("notes", ""),
                _now(),
            ),
        )
        self._conn.commit()

    def list_claims(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM claims").fetchall()
        return [dict(r) for r in rows]

    def export_claims(self, path: Path) -> None:
        rows = self.list_claims()
        path.parent.mkdir(parents=True, exist_ok=True)
        keys = list(rows[0].keys()) if rows else []
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)

    # ── findings ──────────────────────────────────────────────────────────────
    def upsert_finding(self, f: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO findings
               (finding_id,model,section,passage,severity,category,explanation,evidence,
                confidence,uncertainty,recommended_correction,defense_impact,status,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f["finding_id"],
                f.get("model", ""),
                f.get("section", ""),
                f.get("passage", ""),
                f.get("severity", "Minor"),
                f.get("category", ""),
                f.get("explanation", ""),
                f.get("evidence", ""),
                f.get("confidence", 0.5),
                f.get("uncertainty", ""),
                f.get("recommended_correction", ""),
                f.get("defense_impact", ""),
                f.get("status", "open"),
                _now(),
            ),
        )
        self._conn.commit()

    def list_findings(self, section: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        q = "SELECT * FROM findings"
        conds, args = [], []
        if section:
            conds.append("section=?")
            args.append(section)
        if status:
            conds.append("status=?")
            args.append(status)
        if conds:
            q += " WHERE " + " AND ".join(conds)
        q += " ORDER BY rowid"
        return [dict(r) for r in self._conn.execute(q, args).fetchall()]

    # ── decisions / memory ────────────────────────────────────────────────────
    def add_decision(self, d: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO decisions
               (decision_id,title,body,status,category,decided_by,supersedes,timestamp)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                d["decision_id"],
                d.get("title", ""),
                d.get("body", ""),
                d.get("status", "proposed"),   # verified | researcher_approved | adviser_approved | proposed | assumption | ai_suggestion | unverified | rejected | superseded
                d.get("category", ""),
                d.get("decided_by", ""),
                d.get("supersedes", ""),
                d.get("timestamp", _now()),
            ),
        )
        self._conn.commit()

    def list_decisions(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._conn.execute("SELECT * FROM decisions ORDER BY rowid").fetchall()]

    # ── usage ─────────────────────────────────────────────────────────────────
    def add_usage(self, rec: dict[str, Any]) -> None:
        self._conn.execute(
            """INSERT INTO usage (timestamp,task,model,input_tokens,output_tokens,est_cost_usd,cached,ok)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                rec["timestamp"],
                rec.get("task", ""),
                rec.get("model", ""),
                rec.get("input_tokens", 0),
                rec.get("output_tokens", 0),
                rec.get("est_cost_usd", 0.0),
                1 if rec.get("cached") else 0,
                1 if rec.get("ok") else 0,
            ),
        )
        self._conn.commit()

    def usage_summary(self) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(est_cost_usd),0) cost, COALESCE(SUM(input_tokens),0) i, COALESCE(SUM(output_tokens),0) o FROM usage"
        ).fetchone()
        return dict(row)

    def close(self) -> None:
        self._conn.close()