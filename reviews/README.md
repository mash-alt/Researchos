# Reviews

- `findings/` — JSON findings per review run (one file per run, versioned).
- `reports/` — consolidated review reports.
- `resolutions/` — how each finding was resolved (accepted / rejected / superseded).

Each finding retains: finding_id, model, section, passage, severity, category,
explanation, evidence, confidence, uncertainty, recommended_correction, defense_impact,
status. Previous findings are preserved; resolutions record outcome.