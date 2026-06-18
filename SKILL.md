---
name: cp2k-manual-rag
description: Structured CP2K manual retrieval and task-oriented parameter lookup for CP2K input drafting. Use when a model needs to turn a computational chemistry task description into relevant CP2K manual sections, keywords, and initial parameter hints, especially for GEO_OPT, SCF, MGRID, PBE, DFT-D3, TOPOLOGY/CIF import, PDOS, and MO_CUBES workflows.
---

# CP2K Manual RAG

Use this skill to retrieve CP2K manual content from a bundled structured database instead of guessing parameter locations from scratch.

## Quick Start

For retrieval, use:

- `scripts/query_cp2k_manual_rag.py`

For rebuilding the structured database from a fresh `cp2k_input.xml`, use:

- `scripts/build_cp2k_manual_rag.py --xml <path-to-cp2k_input.xml>`

The bundled database lives in:

- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.json`
- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.jsonl`

Read [references/included-files.md](references/included-files.md) when you need the exact contents and intended role of each packaged file.

Read [references/external_prompt_templates.md](references/external_prompt_templates.md) when you need ready-to-use prompt wrappers for connecting this skill to another model environment.

## Workflow

1. Read the user task and identify whether it is mainly about:
   - geometry optimization
   - SCF convergence
   - MGRID / cutoff setup
   - XC / dispersion setup
   - CIF-based structure import
   - PDOS / frontier-orbital output
2. Run `scripts/query_cp2k_manual_rag.py` with the full task description.
3. Prefer the returned main sections over noisy print subpages:
   - `GLOBAL`
   - `MOTION/GEO_OPT`
   - `FORCE_EVAL/DFT/SCF`
   - `FORCE_EVAL/DFT/MGRID`
   - `FORCE_EVAL/DFT/XC/XC_FUNCTIONAL/PBE`
   - `FORCE_EVAL/DFT/XC/VDW_POTENTIAL/PAIR_POTENTIAL`
   - `FORCE_EVAL/SUBSYS/TOPOLOGY`
   - `FORCE_EVAL/DFT/PRINT/PDOS`
   - `FORCE_EVAL/DFT/PRINT/MO_CUBES`
4. Use retrieved sections and keywords as grounded support for drafting CP2K inputs.

## Retrieval Notes

- Treat the bundled database as the main knowledge source.
- Use the JSON file for structured programmatic access.
- Use the JSONL file when line-wise scanning or downstream ingestion is easier.
- Let the query script build or rebuild the local Chroma vectorstore under `assets/vectorstore/`.

## Constraints

- Do not rely on the skill to guarantee chemically correct production parameters.
- Do not present retrieved defaults as universally valid.
- Flag manual checks for:
  - charge and multiplicity
  - periodic vs nonperiodic setup
  - vacuum box size
  - basis / pseudopotential compatibility
  - final SCF and cutoff convergence

## Packaged Scope

This skill packages only the reusable database and core retrieval/build code.

Do not bundle or rely on project-specific demonstration outputs when reusing this skill in other model environments.
