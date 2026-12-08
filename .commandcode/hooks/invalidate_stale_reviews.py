"""PostToolUse hook: mark affected reviews/deterministic checks stale on manuscript change.

Reads the hook JSON payload from stdin. When a write/edit targets a manuscript chapter
(or evidence/alignment source), it records a local "stale" marker file so the harness
treats the associated review reports/alignment/evidence as needing re-evaluation.
Deliberately cheap and local only — never triggers AI reviews.
"""
import json
import sys
from pathlib import Path


def main():
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input") or {}
    candidates = [v for k in ("file_path", "path") if (v := tool_input.get(k) and str(v))]
    had_stale = False
    for p in candidates:
        norm = p.replace("\\", "/").lower()
        if "/manuscript/chapters/" in norm or norm.endswith("/.md"):
            _mark_stale(p)
            had_stale = True
    if had_stale:
        # advisory context for the next turn; no denial, no expensive work
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": "A manuscript working chapter changed. Related deterministic "
                                 "checks, evidence/alignment, and review reports are now stale; "
                                 "re-run `research review`/`research alignment` only when the "
                                 "researcher explicitly initiates it.",
        }}))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse"}}))


def _mark_stale(path: str) -> None:
    try:
        root = Path(path).resolve().parents[0]
        marker = Path(root) / ".researchos-stale"
        marker.write_text("stale-on-manuscript-change\n", encoding="utf-8")
    except OSError:
        pass


if __name__ == "__main__":
    main()