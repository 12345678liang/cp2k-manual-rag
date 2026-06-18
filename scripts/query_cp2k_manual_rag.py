"""
Query the structured CP2K manual RAG database.

Version: V0.2
Produced by: Codex

This script loads structured entries generated from cp2k_input.xml,
stores them in Chroma, and retrieves the most relevant sections,
keywords, and input patterns for CP2K input writing tasks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
from pathlib import Path

try:
    from langchain_chroma import Chroma
    from langchain_core.documents import Document
    from langchain_core.embeddings import Embeddings
except ModuleNotFoundError as exc:
    missing = getattr(exc, "name", "unknown")
    raise SystemExit(
        "Missing runtime dependency for CP2K manual RAG query.\n"
        f"Missing module: {missing}\n"
        "Please use the configured environment: D:\\data\\anaconde\\python.exe"
    ) from exc


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "assets" / "manual_rag" / "cp2k_manual_rag_entries_V0.1_Codex.json"
VECTOR_DIR = ROOT / "assets" / "vectorstore" / "cp2k_manual_rag_chroma"

STOPWORDS = {
    "我想",
    "想要",
    "需要",
    "进行",
    "一个",
    "怎么",
    "如何",
    "什么",
    "采用",
    "条件下",
    "假设",
    "给定",
    "现在",
    "只需要",
    "软件",
    "材料",
    "计算",
    "理论",
    "分析",
    "用于",
    "cp2k",
    "mof",
    "the",
    "and",
    "with",
    "for",
}

NOISY_PATH_TOKENS = [
    "/PRINT/",
    "/EACH",
    "/PROGRAM_RUN_INFO",
    "/RESTART_HISTORY",
    "/CONV_INFO",
    "/DEBUG/",
    "/TEST/",
    "/XAS/",
    "/TDDFPT/",
    "/KG_METHOD/",
]

TASK_PROFILES = {
    "input_generation": {
        "preferred_sections": [
            "CP2K_INPUT/GLOBAL",
            "CP2K_INPUT/MOTION/GEO_OPT",
            "CP2K_INPUT/FORCE_EVAL/DFT/SCF",
            "CP2K_INPUT/FORCE_EVAL/DFT/MGRID",
            "CP2K_INPUT/FORCE_EVAL/DFT/XC",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/CELL",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND",
        ],
        "preferred_keywords": {
            "RUN_TYPE",
            "PROJECT_NAME",
            "OPTIMIZER",
            "MAX_ITER",
            "EPS_SCF",
            "MAX_SCF",
            "SCF_GUESS",
            "CUTOFF",
            "REL_CUTOFF",
            "NGRIDS",
            "BASIS_SET",
            "POTENTIAL",
            "CELL",
            "TOPOLOGY",
            "COORD_FILE_NAME",
            "COORD_FILE_FORMAT",
        },
    },
    "geometry_optimization": {
        "preferred_sections": [
            "CP2K_INPUT/MOTION/GEO_OPT",
            "CP2K_INPUT/GLOBAL",
            "CP2K_INPUT/FORCE_EVAL/DFT/SCF",
            "CP2K_INPUT/FORCE_EVAL/DFT/MGRID",
        ],
        "preferred_keywords": {"RUN_TYPE", "OPTIMIZER", "MAX_ITER", "MAX_FORCE", "RMS_FORCE"},
    },
    "scf_troubleshooting": {
        "preferred_sections": ["CP2K_INPUT/FORCE_EVAL/DFT/SCF"],
        "preferred_keywords": {
            "EPS_SCF",
            "MAX_SCF",
            "SCF_GUESS",
            "CHOLESKY",
            "ADDED_MOS",
            "LEVEL_SHIFT",
            "MIXING",
            "DIAGONALIZATION",
            "OT",
        },
    },
    "pdos_mo_analysis": {
        "preferred_sections": [
            "CP2K_INPUT/FORCE_EVAL/DFT/PRINT/PDOS",
            "CP2K_INPUT/FORCE_EVAL/DFT/PRINT/MO",
            "CP2K_INPUT/FORCE_EVAL/DFT/PRINT/MO_CUBES",
        ],
        "preferred_keywords": {"PDOS", "MO", "MO_CUBES", "NHOMO", "NLUMO", "EIGENVECTORS"},
    },
    "dispersion_setup": {
        "preferred_sections": [
            "CP2K_INPUT/FORCE_EVAL/DFT/XC/VDW_POTENTIAL",
            "CP2K_INPUT/FORCE_EVAL/DFT/XC/VDW_POTENTIAL/PAIR_POTENTIAL",
        ],
        "preferred_keywords": {"VDW_POTENTIAL", "PAIR_POTENTIAL", "TYPE", "REFERENCE_FUNCTIONAL", "PARAMETER_FILE_NAME"},
    },
    "cif_topology_import": {
        "preferred_sections": [
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/CELL",
            "CP2K_INPUT/FORCE_EVAL/SUBSYS/COORD",
        ],
        "preferred_keywords": {"TOPOLOGY", "COORD_FILE_NAME", "COORD_FILE_FORMAT", "CELL", "MULTIPLE_UNIT_CELL"},
    },
}

PREFERRED_TERM_PATHS = {
    "RUN_TYPE": ["CP2K_INPUT/GLOBAL"],
    "PBE": ["CP2K_INPUT/FORCE_EVAL/DFT/XC/XC_FUNCTIONAL/PBE"],
    "VDW_POTENTIAL": ["CP2K_INPUT/FORCE_EVAL/DFT/XC/VDW_POTENTIAL"],
    "PAIR_POTENTIAL": ["CP2K_INPUT/FORCE_EVAL/DFT/XC/VDW_POTENTIAL/PAIR_POTENTIAL"],
    "BASIS_SET": ["CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND"],
    "POTENTIAL": ["CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND", "CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND/POTENTIAL"],
    "TOPOLOGY": ["CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY"],
    "COORD_FILE_NAME": ["CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY"],
    "COORD_FILE_FORMAT": ["CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY"],
    "PDOS": ["CP2K_INPUT/FORCE_EVAL/DFT/PRINT/PDOS"],
    "MO_CUBES": ["CP2K_INPUT/FORCE_EVAL/DFT/PRINT/MO_CUBES"],
}


class HashEmbeddings(Embeddings):
    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _tokenize(self, text: str) -> list[str]:
        lower = text.lower()
        tokens = re.findall(r"[a-z0-9_+\-.]+|[\u4e00-\u9fff]{2,}", lower)
        return [t for t in tokens if t not in STOPWORDS and len(t.strip()) > 1]

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = self._tokenize(text)
        if not tokens:
            return vec
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[bucket] += sign
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def load_payload() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def infer_task(query: str) -> str:
    q = query.lower()
    if "输入文件" in query or ".inp" in q or "生成" in query:
        return "input_generation"
    if "不收敛" in query or "scf" in q:
        return "scf_troubleshooting"
    if "吸附" in query or "co2" in q or "n2" in q:
        return "adsorption_reference"
    if "晶胞" in query or "cell" in q:
        return "cell_optimization"
    return "geometry_optimization"


def infer_context_flags(query: str) -> set[str]:
    q = query.lower()
    flags: set[str] = set()

    if any(token in query for token in ["几何优化", "结构优化", "稳定构型"]):
        flags.add("geometry_optimization")
    if any(token in q for token in ["pdos", "dos"]) or "态密度" in query:
        flags.add("pdos_mo_analysis")
    if any(token in q for token in ["homo", "lumo", "mo", "orbital"]) or any(
        token in query for token in ["前线分子轨道", "轨道分布", "前线轨道"]
    ):
        flags.add("pdos_mo_analysis")
    if any(token in q for token in ["d3", "dft-d3", "dftd3"]) or "色散" in query:
        flags.add("dispersion_setup")
    if "cif" in q or "coord_file_name" in q or "coord_file_format" in q:
        flags.add("cif_topology_import")
    if "输入文件" in query or ".inp" in q or "生成" in query:
        flags.add("input_generation")
    if "scf" in q or "收敛" in query:
        flags.add("scf_troubleshooting")
    return flags


def extract_focus_terms(query: str) -> list[str]:
    upper_terms = re.findall(r"[A-Z][A-Z0-9_]{1,}", query)
    lower = query.lower()
    extra_terms: list[str] = []
    mapping = {
        "几何优化": ["GEO_OPT", "MOTION", "OPTIMIZER"],
        "结构优化": ["GEO_OPT", "MOTION", "OPTIMIZER"],
        "输入文件": ["RUN_TYPE", "TOPOLOGY"],
        "基组": ["BASIS_SET"],
        "赝势": ["POTENTIAL"],
        "网格": ["MGRID", "CUTOFF", "REL_CUTOFF", "NGRIDS"],
        "泛函": ["XC"],
        "色散": ["VDW_POTENTIAL", "PAIR_POTENTIAL"],
        "态密度": ["PDOS"],
        "前线分子轨道": ["MO", "MO_CUBES", "NHOMO", "NLUMO"],
        "轨道分布": ["MO", "MO_CUBES"],
        "收敛": ["EPS_SCF", "MAX_SCF", "SCF_GUESS"],
        "混合": ["MIXING"],
    }
    for zh, tags in mapping.items():
        if zh in query:
            extra_terms.extend(tags)

    if "pbe" in lower:
        extra_terms.extend(["PBE", "XC_FUNCTIONAL"])
    if any(token in lower for token in ["d3", "dft-d3", "dftd3"]):
        extra_terms.extend(["D3", "VDW_POTENTIAL", "PAIR_POTENTIAL", "REFERENCE_FUNCTIONAL"])
    if "pdos" in lower:
        extra_terms.extend(["PDOS"])
    if "cif" in lower:
        extra_terms.extend(["TOPOLOGY", "COORD_FILE_NAME", "COORD_FILE_FORMAT", "CELL"])
    if "zif-8" in lower:
        extra_terms.extend(["KIND", "CELL", "COORD"])
    if "g-c3n4" in lower or "c3n4" in lower:
        extra_terms.extend(["KIND", "CELL", "TOPOLOGY"])

    seen = set()
    ordered: list[str] = []
    for term in upper_terms + extra_terms:
        normalized = term.upper()
        if normalized not in seen:
            seen.add(normalized)
            ordered.append(normalized)
    return ordered


def documents_from_payload(payload: dict) -> list[Document]:
    docs = []
    for entry in payload["entries"]:
        meta = {
            "id": entry["id"],
            "entry_type": entry["entry_type"],
            "section_path": entry["section_path"],
            "keyword": entry["keyword"],
            "category": entry["category"],
            "priority": entry["priority"],
            "task_tags": ",".join(entry.get("task_tags", [])),
        }
        docs.append(Document(page_content=entry["retrieval_text"], metadata=meta))
    return docs


def exact_match_documents(query: str, payload: dict) -> list[Document]:
    focus_terms = extract_focus_terms(query)
    docs: list[Document] = []

    for entry in payload["entries"]:
        meta = {
            "id": entry["id"],
            "entry_type": entry["entry_type"],
            "section_path": entry["section_path"],
            "keyword": entry["keyword"],
            "category": entry["category"],
            "priority": entry["priority"],
            "task_tags": ",".join(entry.get("task_tags", [])),
        }
        keyword = str(entry.get("keyword", "")).upper()
        section_path = str(entry.get("section_path", "")).upper()
        entry_id = str(entry.get("id", "")).upper()

        for term in focus_terms:
            if keyword == term or f"/{term}" in section_path or term in entry_id:
                docs.append(Document(page_content=entry["retrieval_text"], metadata=meta))
                break

    return docs


def build_or_load_vectorstore(force_rebuild: bool = False) -> Chroma:
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    embeddings = HashEmbeddings()

    if force_rebuild:
        shutil.rmtree(VECTOR_DIR, ignore_errors=True)
        VECTOR_DIR.mkdir(parents=True, exist_ok=True)

    if force_rebuild or not list(VECTOR_DIR.rglob("*")):
        payload = load_payload()
        docs = documents_from_payload(payload)
        return Chroma.from_documents(
            documents=docs,
            embedding=embeddings,
            persist_directory=str(VECTOR_DIR),
            collection_name="cp2k_manual_rag",
        )

    return Chroma(
        persist_directory=str(VECTOR_DIR),
        embedding_function=embeddings,
        collection_name="cp2k_manual_rag",
    )


def score_task_profiles(task_name: str, context_flags: set[str], section_path: str, keyword: str) -> float:
    score = 0.0
    profiles = {task_name, *context_flags}

    for profile_name in profiles:
        profile = TASK_PROFILES.get(profile_name)
        if not profile:
            continue
        for prefix in profile["preferred_sections"]:
            if section_path.startswith(prefix):
                score += 12.0
                break
        if keyword in profile["preferred_keywords"]:
            score += 10.0

    return score


def rerank_documents(query: str, docs: list[Document]) -> list[Document]:
    focus_terms = extract_focus_terms(query)
    query_lower = query.lower()
    task_name = infer_task(query)
    context_flags = infer_context_flags(query)
    rescored: list[tuple[float, Document]] = []

    for doc in docs:
        meta = doc.metadata
        content = doc.page_content.lower()
        section_path = str(meta.get("section_path", "")).upper()
        keyword = str(meta.get("keyword", "")).upper()
        entry_type = str(meta.get("entry_type", ""))
        category = str(meta.get("category", ""))

        score = 0.0

        if entry_type == "pattern":
            score += 7.0
        elif entry_type == "section":
            score += 4.0
        elif entry_type == "keyword":
            score += 3.0

        if meta.get("priority") == "core":
            score += 6.0
        elif meta.get("priority") == "important":
            score += 4.0

        for term in focus_terms:
            term_lower = term.lower()
            if keyword == term:
                score += 15.0
            if section_path.endswith(f"/{term}") or f"/{term}/" in f"{section_path}/":
                score += 12.0
            if term_lower in content:
                score += 4.0

        score += score_task_profiles(task_name, context_flags, section_path, keyword)

        if "geometry_optimization" in context_flags:
            if section_path.startswith("CP2K_INPUT/MOTION/GEO_OPT"):
                score += 18.0
            if keyword in {"RUN_TYPE", "OPTIMIZER", "MAX_ITER"}:
                score += 8.0

        if "input_generation" in context_flags:
            if section_path.startswith("CP2K_INPUT/GLOBAL"):
                score += 10.0
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY"):
                score += 16.0
            if keyword in {"COORD_FILE_NAME", "COORD_FILE_FORMAT", "TOPOLOGY"}:
                score += 14.0

        if "cif_topology_import" in context_flags:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/SUBSYS/TOPOLOGY"):
                score += 20.0
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/SUBSYS/CELL"):
                score += 10.0
            if keyword in {"COORD_FILE_NAME", "COORD_FILE_FORMAT", "MULTIPLE_UNIT_CELL"}:
                score += 16.0

        if "dispersion_setup" in context_flags:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/XC/VDW_POTENTIAL"):
                score += 20.0
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/XC/XC_FUNCTIONAL/PBE"):
                score += 14.0
            if keyword in {"VDW_POTENTIAL", "PAIR_POTENTIAL", "REFERENCE_FUNCTIONAL", "TYPE"}:
                score += 14.0
            if "DFTD" in content.upper():
                score += 6.0

        if "pdos_mo_analysis" in context_flags:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/PRINT/PDOS"):
                score += 20.0
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/PRINT/MO"):
                score += 18.0
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/PRINT/MO_CUBES"):
                score += 18.0
            if keyword in {"PDOS", "MO", "MO_CUBES", "NHOMO", "NLUMO", "EIGENVECTORS"}:
                score += 14.0

        if "scf_troubleshooting" in context_flags or "SCF" in focus_terms:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/SCF"):
                score += 18.0
            if keyword in {"EPS_SCF", "MAX_SCF", "SCF_GUESS", "OT", "MIXING", "LEVEL_SHIFT", "ADDED_MOS"}:
                score += 12.0

        if "MGRID" in focus_terms:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/DFT/MGRID"):
                score += 18.0
            if keyword in {"CUTOFF", "REL_CUTOFF", "NGRIDS"}:
                score += 12.0

        if "BASIS_SET" in focus_terms or "POTENTIAL" in focus_terms:
            if section_path.startswith("CP2K_INPUT/FORCE_EVAL/SUBSYS/KIND"):
                score += 18.0
            if keyword in {"BASIS_SET", "POTENTIAL", "POTENTIAL_FILE_NAME", "BASIS_SET_FILE_NAME"}:
                score += 12.0

        if category in {"task_control", "scf_control", "grid_precision", "basis_potential", "xc_dispersion"}:
            score += 2.0

        for token in NOISY_PATH_TOKENS:
            if token in section_path:
                score -= 18.0

        if "/ATOM" in section_path and not section_path.startswith("CP2K_INPUT/FORCE_EVAL"):
            score -= 8.0

        if "xas" in query_lower:
            score += 0.0
        elif "/XAS/" in section_path:
            score -= 14.0

        if "tddfpt" in query_lower:
            score += 0.0
        elif "/TDDFPT/" in section_path:
            score -= 14.0

        rescored.append((score, doc))

    rescored.sort(key=lambda item: item[0], reverse=True)
    return [doc for score, doc in rescored if score > 0]


def select_diverse_documents(query: str, docs: list[Document], top_k: int) -> list[Document]:
    focus_terms = extract_focus_terms(query)
    context_flags = infer_context_flags(query)
    selected: list[Document] = []
    seen = set()

    must_have_terms = []
    for term in ["RUN_TYPE", "GEO_OPT", "SCF", "MGRID", "PBE", "VDW_POTENTIAL", "PDOS", "MO_CUBES", "TOPOLOGY", "BASIS_SET", "POTENTIAL"]:
        if term in focus_terms or (
            term in {"RUN_TYPE", "GEO_OPT", "SCF", "MGRID", "BASIS_SET", "POTENTIAL"} and "input_generation" in context_flags
        ):
            must_have_terms.append(term)

    for term in must_have_terms:
        preferred_path_hit = None
        exact_keyword_hit = None
        exact_section_hit = None
        broad_section_hit = None
        for doc in docs:
            doc_id = doc.metadata.get("id")
            section_path = str(doc.metadata.get("section_path", "")).upper()
            keyword = str(doc.metadata.get("keyword", "")).upper()
            entry_type = str(doc.metadata.get("entry_type", "")).lower()
            if doc_id in seen:
                continue
            preferred_paths = [path.upper() for path in PREFERRED_TERM_PATHS.get(term, [])]
            if term in {"GEO_OPT", "SCF", "MGRID", "TOPOLOGY", "PDOS", "MO_CUBES", "VDW_POTENTIAL", "PAIR_POTENTIAL"}:
                if (
                    preferred_path_hit is None
                    and entry_type == "section"
                    and any(section_path.startswith(path) for path in preferred_paths)
                ):
                    preferred_path_hit = doc
                if entry_type == "section" and section_path.endswith(f"/{term}"):
                    exact_section_hit = doc
                    break
                if entry_type == "section" and broad_section_hit is None and f"/{term}/" in f"{section_path}/":
                    broad_section_hit = doc
            elif preferred_path_hit is None and any(section_path.startswith(path) for path in preferred_paths):
                preferred_path_hit = doc
            if keyword == term:
                exact_keyword_hit = doc
            if exact_section_hit is None and broad_section_hit is None and section_path.endswith(f"/{term}"):
                exact_section_hit = doc
            elif exact_section_hit is None and broad_section_hit is None and f"/{term}/" in f"{section_path}/":
                broad_section_hit = doc
        if term in {"GEO_OPT", "SCF", "MGRID", "TOPOLOGY", "PDOS", "MO_CUBES", "VDW_POTENTIAL", "PAIR_POTENTIAL"}:
            chosen = preferred_path_hit or exact_section_hit or broad_section_hit or exact_keyword_hit
        else:
            chosen = preferred_path_hit or exact_keyword_hit or exact_section_hit or broad_section_hit
        if chosen is not None:
            selected.append(chosen)
            seen.add(chosen.metadata.get("id"))
        if len(selected) >= top_k:
            return selected[:top_k]

    for doc in docs:
        doc_id = doc.metadata.get("id")
        if doc_id in seen:
            continue
        selected.append(doc)
        seen.add(doc_id)
        if len(selected) >= top_k:
            break
    return selected


def retrieve(query: str, top_k: int = 10, force_rebuild: bool = False) -> list[Document]:
    try:
        vectorstore = build_or_load_vectorstore(force_rebuild=force_rebuild)
        rough_docs = vectorstore.as_retriever(search_kwargs={"k": max(top_k * 8, 80)}).invoke(query)
    except Exception:
        vectorstore = build_or_load_vectorstore(force_rebuild=True)
        rough_docs = vectorstore.as_retriever(search_kwargs={"k": max(top_k * 8, 80)}).invoke(query)

    payload = load_payload()
    exact_docs = exact_match_documents(query, payload)

    merged: list[Document] = []
    seen = set()
    for doc in exact_docs + rough_docs:
        doc_id = doc.metadata.get("id")
        if doc_id in seen:
            continue
        seen.add(doc_id)
        merged.append(doc)

    reranked = rerank_documents(query, merged)
    return select_diverse_documents(query, reranked, top_k)


def format_answer(query: str, docs: list[Document]) -> str:
    task = infer_task(query)
    focus_terms = extract_focus_terms(query)
    context_flags = sorted(infer_context_flags(query))
    lines = [
        "# CP2K Manual Structured RAG Query Result",
        "",
        "版次：V0.2（Codex 生产）",
        "",
        "## 用户问题",
        query,
        "",
        "## 推断任务",
        f"- {task}",
        "",
        "## 识别到的上下文标签",
        f"- {', '.join(context_flags) if context_flags else '无'}",
        "",
        "## 识别到的核心检索词",
        f"- {', '.join(focus_terms) if focus_terms else '无'}",
        "",
        "## 检索结果",
    ]

    for i, doc in enumerate(docs, start=1):
        meta = doc.metadata
        lines.extend(
            [
                f"- 结果 {i}",
                f"  - entry_type: {meta.get('entry_type', '')}",
                f"  - section_path: {meta.get('section_path', '')}",
                f"  - keyword/title: {meta.get('keyword', '')}",
                f"  - category: {meta.get('category', '')}",
                f"  - priority: {meta.get('priority', '')}",
                f"  - task_tags: {meta.get('task_tags', '')}",
                f"  - snippet: {doc.page_content[:320]}{'...' if len(doc.page_content) > 320 else ''}",
            ]
        )

    lines.extend(
        [
            "",
            "## 使用说明",
            "该结果适合用于后续拼接 CP2K 输入文件骨架：先确定 GLOBAL 与 GEO_OPT，再补 SCF、MGRID、XC/VDW、TOPOLOGY/CELL/KIND，最后添加 PDOS/MO 输出模块。",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the structured CP2K manual RAG database")
    parser.add_argument("query", nargs="*", help="User query")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--out", help="Optional output markdown path")
    args = parser.parse_args()

    query = " ".join(args.query).strip()
    if not query:
        query = "我想写一个 ZIF-8 的 CP2K 结构优化输入文件，需要 SCF、MGRID、BASIS_SET 和 POTENTIAL 相关片段。"

    docs = retrieve(query, top_k=args.top_k, force_rebuild=args.rebuild)
    answer = format_answer(query, docs)
    if args.out:
        Path(args.out).write_text(answer, encoding="utf-8")
    print(answer)


if __name__ == "__main__":
    main()
