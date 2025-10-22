# IPO Analyzer Documentation

This directory holds the working documentation for the IPO Secondary Analysis desktop application. The goal is to keep implementation guidance concise and discoverable while leaving the canonical MVP requirement spec intact (`IPO_Analyzer_Requirements_and_Specs_MVP_v0_1.md`).

## File Guide
- `architecture_overview.md` — Macro view of the application layers, runtime stack, and module responsibilities.
- `data_pipeline.md` — ETL flow, data-source notes, and update policies for each ingestion component.
- `data_model.md` — SQLite schema guidance plus entity semantics and indexing rationale.
- `ui_design.md` — Screen-by-screen behavior, default interactions, and localization considerations.
- `scoring_and_analytics.md` — Rule-based scoring, modeling roadmap, and validation approach.
- `delivery_and_ops.md` — Packaging, configuration, and operational checklists.
- `IPO_Analyzer_Requirements_and_Specs_MVP_v0_1.md` — Full MVP requirements (reference only).

## Usage
1. Start with the requirement spec for full context.
2. Use the topical docs above when implementing or updating specific areas.
3. Keep these docs current as implementation details evolve (see "Maintenance").

## Maintenance
- Reflect major implementation decisions here before they drift from code.
- Append change notes at the bottom of each document when behavior diverges from the MVP spec.
- Prefer short, action-focused sections that unlock the next coding task quickly.
