"""Deterministic knowledge, provenance, and MCQ validation helpers (Phase 5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schema import ULRDocument


@dataclass(frozen=True)
class KnowledgeValidationReport:
    valid: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _balanced_braces(expr: str) -> bool:
    depth = 0
    for ch in expr:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def validate_curated_knowledge(
    knowledge: dict[str, Any],
    *,
    ulr_doc: ULRDocument | None = None,
) -> KnowledgeValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    known_filenames = set()
    if ulr_doc is not None:
        for obj in (*ulr_doc.concepts, *ulr_doc.definitions, *ulr_doc.explanations):
            known_filenames.add(obj.source_ref.filename)

    for idx, f in enumerate(knowledge.get("formulas") or []):
        if not isinstance(f, dict):
            errors.append(f"Formula #{idx} is not an object.")
            continue
        latex = str(f.get("latex") or "").strip()
        if not latex:
            errors.append(f"Formula #{idx} missing 'latex'.")
        elif not _balanced_braces(latex):
            errors.append(f"Formula '{f.get('name')}' has unbalanced LaTeX braces.")
        if not f.get("variables"):
            warnings.append(f"Formula '{f.get('name')}' has empty variables list.")
        src_ref = str(f.get("source_ref") or "").strip()
        if not src_ref:
            warnings.append(f"Formula '{f.get('name')}' missing source_ref.")

    for idx, d in enumerate(knowledge.get("definitions") or []):
        if not isinstance(d, dict):
            errors.append(f"Definition #{idx} is not an object.")
            continue
        if not str(d.get("term") or "").strip() or not str(d.get("statement") or "").strip():
            errors.append(f"Definition #{idx} missing term or statement.")

    return KnowledgeValidationReport(valid=len(errors) == 0, warnings=warnings, errors=errors)


def validate_curated_questions(questions: list[dict[str, Any]]) -> KnowledgeValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    seen_qids: set[str] = set()
    seen_prompts: set[str] = set()

    for idx, q in enumerate(questions):
        qid = str(q.get("q_id") or q.get("question_id") or "").strip()
        if not qid:
            errors.append(f"Question #{idx} missing question ID.")
        elif qid in seen_qids:
            errors.append(f"Duplicate question ID '{qid}'.")
        seen_qids.add(qid)

        prompt = str(q.get("prompt") or "").strip()
        if not prompt:
            errors.append(f"Question '{qid}' missing prompt.")
        norm_p = " ".join(prompt.lower().split())
        if norm_p in seen_prompts:
            warnings.append(f"Near-duplicate prompt detected for '{qid}'.")
        seen_prompts.add(norm_p)

        opts = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
        if len(opts) != 4:
            errors.append(f"Question '{qid}' must have 4 options (found {len(opts)}).")
        correct = str(q.get("correct_answer") or "").strip()
        if correct not in opts:
            errors.append(f"Question '{qid}' correct_answer not present in options.")

    return KnowledgeValidationReport(valid=len(errors) == 0, warnings=warnings, errors=errors)
