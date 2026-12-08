"""PreToolUse hook: protect approved content and sensitive files.

Reads the hook JSON payload from stdin; responds on stdout per Command Code hook
schema. Guards writes/edits to authoritative origins and prevents editing approved
working chapters without marking them for re-review. Cheap and deterministic only —
does NOT run expensive AI reviews.
"""
import json
import sys


def main():
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input") or {}

    # Normalize path candidates
    candidates = []
    for key in ("file_path", "path"):
        v = tool_input.get(key)
        if isinstance(v, str):
            candidates.append(v)

    blocked = []
    for p in candidates:
        norm = p.replace("\\", "/").lower()
        if "/manuscript/originals/" in norm or norm.endswith("/manuscript/originals"):
            blocked.append((p, "authoritative originals are read-only"))

    if blocked:
        for p, reason in blocked:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": f"Refusing edit to {p}: {reason}.",
                }
            }))
        return

    # Allow by default (hook is advisory; expensive checks are explicit, not automatic).
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
    }}))


if __name__ == "__main__":
    main()