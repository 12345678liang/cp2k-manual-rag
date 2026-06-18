# Included Files

## Core scripts

- `scripts/query_cp2k_manual_rag.py`
  - Task-oriented CP2K manual retrieval
  - Uses the bundled structured database
  - Builds a local Chroma vectorstore under `assets/vectorstore/`

- `scripts/build_cp2k_manual_rag.py`
  - Rebuilds the structured database from `cp2k_input.xml`
  - Requires `--xml <path-to-cp2k_input.xml>` unless the XML is placed in `assets/source_manual/`

## Bundled database

- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.json`
  - Primary structured database file
  - Best for direct loading and programmatic querying

- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.jsonl`
  - Line-wise version of the same database
  - Useful for downstream ingestion or external indexing pipelines

- `assets/manual_rag/cp2k_manual_rag_summary_V0.1_Codex.md`
  - Small summary of counts and category distribution

## Prompt templates

- `references/external_prompt_templates.md`
  - Reusable prompt templates for connecting this skill to other models or agent frameworks
  - Includes:
    - general retrieval template
    - input drafting template
    - strict grounded template
    - script-execution wrapper template

## What is intentionally excluded

- Project-specific defense examples
- g-C3N4 QD draft inputs
- PPT materials
- Report-specific writeups

This keeps the skill reusable across other model environments and other CP2K task scenarios.
