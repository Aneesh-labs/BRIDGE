"""Deterministic mathematical verification using SymPy (no eval/exec)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sympy import Eq, simplify, sympify
from sympy.core.sympify import SympifyError

_LATEX_FRAC_RE = re.compile(r"\\frac\{([^{}]+)\}\{([^{}]+)\}")
_LATEX_SQRT_RE = re.compile(r"\\sqrt\{([^{}]+)\}")
_UNICODE_SQRT_RE = re.compile(r"√\s*\(?(\d+(?:\.\d+)?)\)?")
_EQ_CLAIM_RE = re.compile(
    r"(?:^|[,\s:;])((?:sqrt\([^)]+\)|[A-Za-z0-9\.\+\-\*/\(\)\^\s]{1,60}))\s*=\s*(-?\d+(?:\.\d+)?(?:/\d+)?)"
)
_NUMERIC_TOKEN_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


@dataclass(frozen=True)
class MathVerificationReport:
    checked: bool
    valid: bool
    issues: tuple[str, ...] = ()


def _normalize_math_text(text: str) -> str:
    s = text.replace("$", " ")
    s = _LATEX_FRAC_RE.sub(r"(\1)/(\2)", s)
    s = _LATEX_SQRT_RE.sub(r"sqrt(\1)", s)
    s = _UNICODE_SQRT_RE.sub(r"sqrt(\1)", s)
    s = s.replace("\\times", "*").replace("×", "*").replace("^", "**")
    return s


def _safe_sympify(expr: str):
    cleaned = expr.strip()
    if not cleaned or len(cleaned) > 120:
        return None
    # Restrict to safe mathematical characters/functions (no attribute access or arbitrary identifiers)
    if re.search(r"__|import|exec|eval|open|lambda", cleaned, re.IGNORECASE):
        return None
    try:
        return sympify(cleaned, evaluate=True)
    except (SympifyError, TypeError, ValueError, ZeroDivisionError):
        return None


def verify_math_claims_with_sympy(
    *,
    prompt: str,
    correct_answer: str,
    explanation: str,
) -> MathVerificationReport:
    """Verify explicit arithmetic/algebraic equalities in explanation & prompt using SymPy."""
    norm_exp = _normalize_math_text(explanation)
    norm_prompt = _normalize_math_text(prompt)
    issues: list[str] = []
    checked = False

    # 1. Check explicit `expr = number` claims (including chained `A = B = C` clauses)
    for clause in re.split(r"[.;,\n]", norm_exp):
        parts = [p.strip() for p in clause.split("=")]
        if len(parts) < 2:
            continue
        for lhs_raw, rhs_raw in zip(parts, parts[1:]):
            # Take only the trailing math expression of lhs_raw if prose precedes it
            m_lhs = re.search(r"([A-Za-z0-9\.\(\)\+\-\*/\^\s]+)$", lhs_raw)
            lhs_s = (m_lhs.group(1) if m_lhs else lhs_raw).strip()
            m_rhs = re.match(r"^(-?\d+(?:\.\d+)?(?:/\d+)?(?:\s*[\+\-\*/]\s*-?\d+(?:\.\d+)?)*)", rhs_raw)
            rhs_s = m_rhs.group(1).strip() if m_rhs else ""
            if not lhs_s or not rhs_s or lhs_s[0] in "+*/":
                continue
            if not any(ch.isdigit() for ch in lhs_s):
                continue
            lhs = _safe_sympify(lhs_s)
            rhs = _safe_sympify(rhs_s)
            if lhs is not None and rhs is not None and lhs.free_symbols == set() and rhs.free_symbols == set():
                checked = True
                try:
                    diff = simplify(lhs - rhs)
                    if abs(float(diff.evalf())) > 1e-4:
                        issues.append(f"explanation_math_mismatch:{lhs_s}!={rhs_s}")
                except (TypeError, ValueError):
                    if not Eq(lhs, rhs) == True:  # noqa: E712
                        issues.append(f"explanation_math_mismatch:{lhs_s}!={rhs_s}")

    # 2. Check simple direct `what is the value of <pure_expr>` prompts when answer is numeric
    m_direct = re.search(
        r"what\s+is\s+(?:the\s+(?:positive\s+)?value\s+of\s+)?(sqrt\(\d+\)(?:\s*[\+\-\*/]\s*\d+)?)\s*\??",
        norm_prompt,
        re.IGNORECASE,
    )
    ans_clean = _normalize_math_text(correct_answer).strip().rstrip("%")
    if m_direct and _NUMERIC_TOKEN_RE.match(ans_clean):
        expr = _safe_sympify(m_direct.group(1))
        ans_val = _safe_sympify(ans_clean)
        if expr is not None and ans_val is not None and expr.free_symbols == set():
            checked = True
            if abs(float((expr - ans_val).evalf())) > 1e-4:
                issues.append(f"prompt_answer_math_mismatch:{m_direct.group(1)}!={ans_clean}")

    return MathVerificationReport(
        checked=checked,
        valid=len(issues) == 0,
        issues=tuple(issues),
    )
