"""
Build a structured RAG database from local CP2K manual XML.

Version: V0.1
Produced by: Codex

This script parses a CP2K manual cp2k_input.xml file and exports
three kinds of structured entries for later retrieval:
1. section-level entries
2. keyword-level entries
3. pattern/template entries for CP2K input writing
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_XML_PATH = ROOT / "assets" / "source_manual" / "cp2k_input.xml"
OUT_DIR = ROOT / "assets" / "manual_rag"


CORE_PATTERN_SPECS = [
    {
        "id": "PAT_GLOBAL_GEO_OPT",
        "title": "GLOBAL block for geometry optimization",
        "section_path": "CP2K_INPUT/GLOBAL",
        "category": "task_control",
        "task_tags": ["geometry_optimization", "input_generation"],
        "content": (
            "&GLOBAL\n"
            "  PROJECT mof_project\n"
            "  RUN_TYPE GEO_OPT\n"
            "&END GLOBAL"
        ),
        "paired_keywords": ["RUN_TYPE", "PROJECT"],
    },
    {
        "id": "PAT_MOTION_GEO_OPT",
        "title": "MOTION/GEO_OPT block",
        "section_path": "CP2K_INPUT/MOTION/GEO_OPT",
        "category": "motion_optimization",
        "task_tags": ["geometry_optimization", "input_generation"],
        "content": (
            "&MOTION\n"
            "  &GEO_OPT\n"
            "    OPTIMIZER BFGS\n"
            "    MAX_ITER 200\n"
            "  &END GEO_OPT\n"
            "&END MOTION"
        ),
        "paired_keywords": ["OPTIMIZER", "MAX_ITER"],
    },
    {
        "id": "PAT_DFT_SCF",
        "title": "SCF convergence control block",
        "section_path": "CP2K_INPUT/FORCE_EVAL/DFT/SCF",
        "category": "scf_control",
        "task_tags": ["geometry_optimization", "scf_troubleshooting", "input_generation"],
        "content": (
            "&SCF\n"
            "  EPS_SCF 1.0E-6\n"
            "  MAX_SCF 100\n"
            "  SCF_GUESS ATOMIC\n"
            "  &MIXING\n"
            "    METHOD BROYDEN_MIXING\n"
            "    ALPHA 0.2\n"
            "  &END MIXING\n"
            "&END SCF"
        ),
        "paired_keywords": ["EPS_SCF", "MAX_SCF", "SCF_GUESS", "MIXING"],
    },
    {
        "id": "PAT_DFT_MGRID",
        "title": "MGRID block",
        "section_path": "CP2K_INPUT/FORCE_EVAL/DFT/MGRID",
        "category": "grid_precision",
        "task_tags": ["geometry_optimization", "input_generation"],
        "content": (
            "&MGRID\n"
            "  CUTOFF 500\n"
            "  REL_CUTOFF 60\n"
            "  NGRIDS 4\n"
            "&END MGRID"
        ),
        "paired_keywords": ["CUTOFF", "REL_CUTOFF", "NGRIDS"],
    },
    {
        "id": "PAT_DFT_XC",
        "title": "XC functional block",
        "section_path": "CP2K_INPUT/FORCE_EVAL/DFT/XC",
        "category": "xc_dispersion",
        "task_tags": ["geometry_optimization", "input_generation", "adsorption_reference"],
        "content": (
            "&XC\n"
            "  &XC_FUNCTIONAL PBE\n"
            "  &END XC_FUNCTIONAL\n"
            "&END XC"
        ),
        "paired_keywords": ["XC_FUNCTIONAL", "VDW_POTENTIAL"],
    },
    {
        "id": "PAT_SUBSYS_KIND",
        "title": "SUBSYS/KIND block",
        "section_path": "CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND",
        "category": "basis_potential",
        "task_tags": ["input_generation", "geometry_optimization"],
        "content": (
            "&KIND Zn\n"
            "  BASIS_SET DZVP-MOLOPT-SR-GTH\n"
            "  POTENTIAL GTH-PBE-q12\n"
            "&END KIND"
        ),
        "paired_keywords": ["BASIS_SET", "POTENTIAL", "POTENTIAL_FILE_NAME"],
    },
]


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def keyword_category(section_path: str, keyword: str) -> str:
    path_upper = section_path.upper()
    key = keyword.upper()

    if key in {"RUN_TYPE", "PROJECT"} or "GLOBAL" in path_upper:
        return "task_control"
    if "SCF" in path_upper or key in {
        "EPS_SCF",
        "MAX_SCF",
        "LEVEL_SHIFT",
        "MAX_DIIS",
        "SCF_GUESS",
        "MIXING",
        "OT",
        "SMEAR",
        "OUTER_SCF",
        "CHOLESKY",
        "NCOL_BLOCK",
        "NROW_BLOCK",
        "ADDED_MOS",
    }:
        return "scf_control"
    if "MGRID" in path_upper or key in {"CUTOFF", "REL_CUTOFF", "NGRIDS", "PROGRESSION_FACTOR"}:
        return "grid_precision"
    if key in {"BASIS_SET", "AUX_BASIS_SET", "POTENTIAL", "POTENTIAL_FILE_NAME", "GTH_POTENTIAL"}:
        return "basis_potential"
    if "XC" in path_upper or key in {"XC_FUNCTIONAL", "XC_GRID", "XC_POTENTIAL", "VDW_POTENTIAL", "PAIR_POTENTIAL", "NON_LOCAL"}:
        return "xc_dispersion"
    if key in {"PERIODIC", "KPOINTS", "CELL", "COORD", "SUBSYS"} or "SUBSYS" in path_upper:
        return "periodic_structure"
    if "GEO_OPT" in path_upper or "CELL_OPT" in path_upper or "MOTION" in path_upper:
        return "motion_optimization"
    return "other"


def task_tags_for(section_path: str, keyword: str, category: str) -> list[str]:
    tags = set()
    path_upper = section_path.upper()
    key = keyword.upper()

    if category in {"task_control", "motion_optimization"} or key in {"RUN_TYPE", "GEO_OPT", "CELL_OPT"}:
        tags.add("geometry_optimization")
    if category == "scf_control":
        tags.update({"geometry_optimization", "scf_troubleshooting"})
    if category in {"basis_potential", "grid_precision", "xc_dispersion", "periodic_structure"}:
        tags.update({"input_generation", "geometry_optimization"})
    if key in {"VDW_POTENTIAL", "PAIR_POTENTIAL", "NON_LOCAL"}:
        tags.add("adsorption_reference")
    if "KIND" in path_upper or key in {"BASIS_SET", "POTENTIAL"}:
        tags.add("heavy_element_check")
    return sorted(tags)


def priority_for(category: str, keyword: str) -> str:
    key = keyword.upper()
    if key in {
        "RUN_TYPE",
        "EPS_SCF",
        "MAX_SCF",
        "SCF_GUESS",
        "CUTOFF",
        "REL_CUTOFF",
        "BASIS_SET",
        "POTENTIAL",
        "XC_FUNCTIONAL",
        "PERIODIC",
    }:
        return "core"
    if category in {"basis_potential", "grid_precision", "scf_control", "xc_dispersion"}:
        return "important"
    return "advanced"


def paired_keywords_for(category: str) -> list[str]:
    pairs = {
        "task_control": ["RUN_TYPE", "GEO_OPT", "CELL_OPT"],
        "scf_control": ["EPS_SCF", "MAX_SCF", "SCF_GUESS", "MIXING", "LEVEL_SHIFT"],
        "grid_precision": ["CUTOFF", "REL_CUTOFF", "NGRIDS"],
        "basis_potential": ["BASIS_SET", "POTENTIAL", "POTENTIAL_FILE_NAME"],
        "xc_dispersion": ["XC_FUNCTIONAL", "VDW_POTENTIAL", "PAIR_POTENTIAL"],
        "periodic_structure": ["PERIODIC", "CELL", "COORD", "KPOINTS"],
        "motion_optimization": ["RUN_TYPE", "GEO_OPT", "CELL_OPT"],
    }
    return pairs.get(category, [])


def section_entry(section_path: str, name: str, description: str, keyword_count: int, subsection_count: int) -> dict:
    category = keyword_category(section_path, name)
    return {
        "id": f"SEC_{section_path.replace('/', '_')}",
        "entry_type": "section",
        "section_path": section_path,
        "section_name": name,
        "keyword": name,
        "category": category,
        "task_tags": task_tags_for(section_path, name, category),
        "priority": "overview",
        "usage": "",
        "description": description,
        "default_value": "",
        "data_type": "",
        "aliases": [],
        "paired_keywords": paired_keywords_for(category),
        "keyword_count": keyword_count,
        "subsection_count": subsection_count,
        "source_type": "cp2k_manual_xml",
        "html_path": section_path.replace("CP2K_INPUT", "CP2K_INPUT") + ".html",
        "retrieval_text": (
            f"Section {section_path}. Description: {description}. "
            f"This section contains {keyword_count} keywords and {subsection_count} subsections. "
            f"Category: {category}. Task tags: {', '.join(task_tags_for(section_path, name, category))}."
        ),
    }


def keyword_entry(section_path: str, elem: ET.Element) -> dict:
    names = [clean_text(x.text) for x in elem.findall("NAME") if clean_text(x.text)]
    keyword = names[0] if names else "UNKNOWN"
    aliases = names[1:]
    usage = clean_text(elem.findtext("USAGE"))
    description = clean_text(elem.findtext("DESCRIPTION"))
    data_type = clean_text(elem.findtext("DATA_TYPE"))
    default_value = clean_text(elem.findtext("DEFAULT_VALUE"))
    category = keyword_category(section_path, keyword)
    return {
        "id": f"KW_{section_path.replace('/', '_')}_{keyword}",
        "entry_type": "keyword",
        "section_path": section_path,
        "section_name": section_path.split("/")[-1],
        "keyword": keyword,
        "aliases": aliases,
        "category": category,
        "task_tags": task_tags_for(section_path, keyword, category),
        "priority": priority_for(category, keyword),
        "usage": usage,
        "description": description,
        "default_value": default_value,
        "data_type": data_type,
        "paired_keywords": paired_keywords_for(category),
        "source_type": "cp2k_manual_xml",
        "html_path": section_path.replace("CP2K_INPUT", "CP2K_INPUT") + ".html",
        "retrieval_text": (
            f"Keyword {keyword} in section {section_path}. Usage: {usage}. "
            f"Description: {description}. Default value: {default_value}. "
            f"Category: {category}. Task tags: {', '.join(task_tags_for(section_path, keyword, category))}. "
            f"Priority: {priority_for(category, keyword)}. Related keywords: {', '.join(paired_keywords_for(category))}."
        ),
    }


def pattern_entries() -> list[dict]:
    entries = []
    for spec in CORE_PATTERN_SPECS:
        entries.append(
            {
                "id": spec["id"],
                "entry_type": "pattern",
                "section_path": spec["section_path"],
                "section_name": spec["section_path"].split("/")[-1],
                "keyword": spec["title"],
                "aliases": [],
                "category": spec["category"],
                "task_tags": spec["task_tags"],
                "priority": "template",
                "usage": "",
                "description": spec["title"],
                "default_value": "",
                "data_type": "",
                "paired_keywords": spec["paired_keywords"],
                "source_type": "project_template",
                "html_path": "",
                "content": spec["content"],
                "retrieval_text": (
                    f"Template {spec['title']} for section {spec['section_path']}. "
                    f"Task tags: {', '.join(spec['task_tags'])}. "
                    f"Category: {spec['category']}. "
                    f"Suggested CP2K input block: {spec['content']}"
                ),
            }
        )
    return entries


def walk_section(elem: ET.Element, parent_path: str) -> tuple[list[dict], list[dict]]:
    name = clean_text(elem.findtext("NAME")) or "UNKNOWN_SECTION"
    section_path = f"{parent_path}/{name}" if parent_path else name

    keywords = [keyword_entry(section_path, kw) for kw in elem.findall("KEYWORD")]
    subsections = elem.findall("SECTION")
    section = section_entry(
        section_path=section_path,
        name=name,
        description=clean_text(elem.findtext("DESCRIPTION")),
        keyword_count=len(keywords),
        subsection_count=len(subsections),
    )

    sections = [section]
    all_keywords = list(keywords)
    for sub in subsections:
        sub_sections, sub_keywords = walk_section(sub, section_path)
        sections.extend(sub_sections)
        all_keywords.extend(sub_keywords)
    return sections, all_keywords


def build_entries(xml_path: Path) -> dict:
    tree = ET.parse(xml_path)
    root = tree.getroot()

    all_sections: list[dict] = []
    all_keywords: list[dict] = []
    for top_section in root.findall("./SECTION"):
        sections, keywords = walk_section(top_section, root.tag)
        all_sections.extend(sections)
        all_keywords.extend(keywords)

    patterns = pattern_entries()
    all_entries = all_sections + all_keywords + patterns

    category_counter = Counter(entry["category"] for entry in all_entries if entry["entry_type"] == "keyword")
    type_counter = Counter(entry["entry_type"] for entry in all_entries)

    return {
        "version": "V0.1",
        "produced_by": "Codex",
        "source_xml": str(xml_path),
        "counts": {
            "sections": len(all_sections),
            "keywords": len(all_keywords),
            "patterns": len(patterns),
            "all_entries": len(all_entries),
        },
        "category_counts": dict(category_counter),
        "entry_type_counts": dict(type_counter),
        "entries": all_entries,
    }


def write_outputs(payload: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = OUT_DIR / "cp2k_manual_rag_entries_V0.1_Codex.json"
    jsonl_path = OUT_DIR / "cp2k_manual_rag_entries_V0.1_Codex.jsonl"
    summary_path = OUT_DIR / "cp2k_manual_rag_summary_V0.1_Codex.md"

    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with jsonl_path.open("w", encoding="utf-8") as f:
        for entry in payload["entries"]:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    summary_lines = [
        "# CP2K Manual RAG 数据库构建摘要",
        "",
        "版次：V0.1（Codex 生产）",
        "",
        f"- 来源 XML：`{payload['source_xml']}`",
        f"- Section 条目数：`{payload['counts']['sections']}`",
        f"- Keyword 条目数：`{payload['counts']['keywords']}`",
        f"- Pattern 条目数：`{payload['counts']['patterns']}`",
        f"- 总条目数：`{payload['counts']['all_entries']}`",
        "",
        "## Keyword 分类统计",
        "",
    ]
    for key, value in sorted(payload["category_counts"].items()):
        summary_lines.append(f"- `{key}`: {value}")

    summary_lines.extend(
        [
            "",
            "## 设计说明",
            "",
            "- `section` 条目用于模块定位与结构导航。",
            "- `keyword` 条目用于参数检索与设置说明。",
            "- `pattern` 条目用于后续输入文件骨架拼接。",
        ]
    )
    summary_path.write_text("\n".join(summary_lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build CP2K manual RAG entries from XML")
    parser.add_argument(
        "--xml",
        default=str(DEFAULT_XML_PATH),
        help="Path to cp2k_input.xml. Default expects assets/source_manual/cp2k_input.xml inside the skill folder.",
    )
    args = parser.parse_args()
    xml_path = Path(args.xml)
    if not xml_path.exists():
        raise SystemExit(
            "CP2K manual XML not found.\n"
            f"Expected: {xml_path}\n"
            "Provide --xml <path-to-cp2k_input.xml> or place the XML under assets/source_manual/."
        )
    payload = build_entries(xml_path)
    write_outputs(payload)
    print("Built CP2K manual RAG entries successfully.")
    print(json.dumps(payload["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
