# CP2K Manual RAG

A task-oriented CP2K manual RAG skill for parameter retrieval and CP2K input drafting.

## Overview

This repository packages a reusable CP2K skill built around a structured manual database and a task-oriented retrieval script.

It is designed for workflows where a model or agent must turn a computational chemistry task description into grounded CP2K manual sections, keywords, and initial input-drafting hints instead of guessing parameter locations from scratch.

Typical supported scenarios include:

- geometry optimization (`GEO_OPT`)
- SCF setup and convergence inspection
- MGRID / cutoff setup
- PBE functional lookup
- DFT-D3 dispersion setup
- CIF-based structure import through `TOPOLOGY`
- PDOS output
- `MO_CUBES` / frontier-orbital output

## Repository Structure

```text
cp2k-manual-rag/
├─ SKILL.md
├─ agents/
│  └─ openai.yaml
├─ scripts/
│  ├─ query_cp2k_manual_rag.py
│  └─ build_cp2k_manual_rag.py
├─ references/
│  ├─ included-files.md
│  └─ external_prompt_templates.md
├─ assets/
│  └─ manual_rag/
│     ├─ cp2k_manual_rag_entries_V0.1_Codex.json
│     ├─ cp2k_manual_rag_entries_V0.1_Codex.jsonl
│     └─ cp2k_manual_rag_summary_V0.1_Codex.md
└─ .gitignore
```

## Core Components

### 1. Structured database

- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.json`
- `assets/manual_rag/cp2k_manual_rag_entries_V0.1_Codex.jsonl`

These files contain structured CP2K manual entries extracted from `cp2k_input.xml`, including:

- section-level entries
- keyword-level entries
- pattern/template entries

### 2. Retrieval script

- `scripts/query_cp2k_manual_rag.py`

This is the main task-oriented retrieval entry point. It:

- identifies task context
- expands focus terms
- prioritizes core CP2K module paths
- suppresses noisy branches such as debug/test/print subpages
- returns grounded retrieval results for downstream input drafting

### 3. Rebuild script

- `scripts/build_cp2k_manual_rag.py`

Use this to rebuild the database from a fresh CP2K `cp2k_input.xml`.

## Quick Start

### Query the packaged database

```powershell
python scripts/query_cp2k_manual_rag.py "I want a CP2K GEO_OPT workflow with PBE-D3 and PDOS output."
```

### Rebuild the database from a CP2K XML manual

```powershell
python scripts/build_cp2k_manual_rag.py --xml path/to/cp2k_input.xml
```

## Example Use Cases

This skill is intended for agentic or model-assisted workflows such as:

- retrieving the correct CP2K sections for a materials simulation task
- drafting the module skeleton of a CP2K input file
- grounding parameter suggestions in the CP2K manual
- connecting an external model to a reusable CP2K knowledge package

## External Model Integration

If you want to connect this repository to another model or agent framework, start with:

- `references/external_prompt_templates.md`

This file provides reusable prompt wrappers for:

- general manual retrieval
- input drafting
- strict grounded mode
- external agent / tool wrapper mode

## Notes and Limits

- This repository is meant to support grounded retrieval and initial drafting, not to guarantee production-ready chemistry.
- Parameter values returned by the workflow should be treated as initial suggestions unless separately validated.
- Manual checks are still required for:
  - charge and multiplicity
  - periodic vs nonperiodic setup
  - vacuum size
  - basis / pseudopotential compatibility
  - SCF convergence
  - cutoff convergence

## Included and Excluded Content

For a concise inventory of what is intentionally packaged here, see:

- `references/included-files.md`

This repository intentionally excludes project-specific defense examples and local demonstration outputs so the skill remains reusable across different model environments.
