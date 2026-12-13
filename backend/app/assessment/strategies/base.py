"""Subject-aware assessment strategies and domain detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.assessment.domain.enums import BloomLevel, QuestionArchetype, SubjectDomain


@dataclass(frozen=True)
class SubjectStrategy:
    domain: SubjectDomain
    preferred_archetypes: tuple[QuestionArchetype, ...]
    bloom_weights: dict[BloomLevel, float]
    requires_sympy_verification: bool
    distractor_rules: tuple[str, ...]
    generation_guidance: str


_DOMAIN_PATTERNS: tuple[tuple[SubjectDomain, re.Pattern[str]], ...] = (
    (
        SubjectDomain.MATHEMATICS,
        re.compile(
            r"\b(algebra|calculus|geometry|trigonometry|polynomial|quadratic|integral|derivative|"
            r"matrix|matrices|eigenvalue|probability|number\s+system|irrational|perfect\s+square|theorem|lemma)\b",
            re.IGNORECASE,
        ),
    ),
    (
        SubjectDomain.PHYSICS,
        re.compile(
            r"\b(velocity|acceleration|momentum|newton|kinematics|thermodynamics|entropy|"
            r"electromagnetic|optics|refraction|ohm'?s\s+law|circuit|force|friction|work\s+and\s+energy|motion)\b",
            re.IGNORECASE,
        ),
    ),
    (
        SubjectDomain.CHEMISTRY,
        re.compile(
            r"\b(mole|molarity|molality|stoichiometry|solution|solute|solvent|mixture|"
            r"distillation|chromatography|acid|base|pH|oxidation|reduction|valence|covalent|ionic|periodic\s+table)\b",
            re.IGNORECASE,
        ),
    ),
    (
        SubjectDomain.BIOLOGY,
        re.compile(
            r"\b(cell|mitochondria|photosynthesis|respiration|enzyme|dna|rna|genetics|"
            r"mitosis|meiosis|ecosystem|homeostasis|neuron|taxonomy|organelle|osmosis)\b",
            re.IGNORECASE,
        ),
    ),
    (
        SubjectDomain.SOCIAL_SCIENCE,
        re.compile(
            r"\b(constitution|democracy|parliament|revolution|imperialism|treaty|gdp|"
            r"fiscal|monetary|federation|sovereignty|colonial|industrialization|civil\s+rights)\b",
            re.IGNORECASE,
        ),
    ),
    (
        SubjectDomain.ENGLISH,
        re.compile(
            r"\b(metaphor|simile|alliteration|syntax|clause|protagonist|narrator|tone|"
            r"rhetoric|thesis|paragraph|inference|grammar|prose|poetry|stanza)\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_subject_domain(filename: str, outline: tuple[str, ...], sample_text: str) -> SubjectDomain:
    """Heuristically detect academic subject domain from filename, outline, and instructional text."""
    corpus = f"{filename}\n{' '.join(outline)}\n{sample_text[:4000]}"
    best_domain = SubjectDomain.GENERAL
    best_hits = 0
    for domain, pattern in _DOMAIN_PATTERNS:
        hits = len(pattern.findall(corpus))
        if hits > best_hits:
            best_hits = hits
            best_domain = domain
    return best_domain if best_hits >= 2 else SubjectDomain.GENERAL
