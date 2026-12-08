# ResearchOS context index

Central, persistent project knowledge. Every model reads this index before continuing work.
Files are Markdown; most are maintained by the `research-memory-manager` agent and the
`research-memory` skill. **Never treat an AI suggestion as an approved research decision.**

| File | Contents |
|------|----------|
| `project-overview.md` | Approved title, problem statement, overview |
| `objectives.md` | Research objectives and research questions |
| `scope.md` | Scope, limitations, constraints |
| `terminology.md` | Approved terminology / operational definitions |
| `approved-decisions.md` | Decision records with status classes |
| `adviser-feedback.md` | Adviser feedback, verbatim + status |
| `revision-history.md` | Revisions, who/when/what |
| `open-questions.md` | Open research questions, known limitations, unresolved findings |
| `session-handoff.md` | Concise handoff so any model can continue |
| `system-architecture.md` | Approved system architecture |

## Decision status classes (used throughout)
- **Verified fact** — independently verified.
- **Researcher-approved** — the researcher decided.
- **Adviser-approved** — the adviser decided.
- **Proposed / Assumption / AI suggestion** — not approved.
- **Unverified** — needs verification.
- **Rejected / Superseded** — no longer current (track what it supersedes).

Provenance (who/what produced it + `updated_at` timestamp) is required on every record.
Newer approved decisions supersede older ones — mark the older one `superseded`, never
let it silently override the new one.