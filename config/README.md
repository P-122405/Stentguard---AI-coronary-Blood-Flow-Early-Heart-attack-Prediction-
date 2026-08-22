# config/

Declarative configuration for StentGuard. Scenarios are data, not code
(docs/STENTGUARD_ARCHITECTURE_DRAFT.md, Section 12).

- `scenarios/` — scenario YAML definitions (healthy, mild, moderate,
  severe, stented). Populated starting Phase 4.

Simulation-engine defaults (solver tolerances, node count) and any future
ML/application config placeholders will be added here as they are needed,
rather than pre-created with invented values ahead of Phase 2.
