---
name: research-memory
description: Maintain persistent research memory — decisions, revisions, evidence changes, findings, session handoff — with explicit decision status classes and provenance.
---

# Research Memory

Activate when maintaining the persistent project context or the session handoff.

## When to activate
- Recording a decision, revision, evidence change, review finding, or ending a session.
- Any model resuming continuing work.

## Required inputs
- The change/decision, its status class, and the relevant files.

## Procedure
1. Record the item in the correct `context/` document with a timestamp and source.
2. Assign one status: verified fact, researcher-approved, adviser-approved, proposed,
   assumption, AI suggestion, unverified, rejected, superseded.
3. Keep source provenance (who/what produced it) and revision timestamps.
4. Never let an older decision silently override a newer approved one; mark it superseded.
5. Update `session-handoff.md` with a concise but complete summary, keeping all
   consequential research constraints.

## Quality criteria
- AI suggestions are never recorded as approved decisions.
- No consequential constraints summarized away.

## Failure conditions / escalation
- Detection of a conflict between approved decisions → surface, do not quietly pick one.

## Common mistakes
- Collapsing decision statuses or losing provenance.