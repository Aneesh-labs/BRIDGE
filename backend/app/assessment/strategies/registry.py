"""Subject-specific strategy definitions for Math, Physics, Chemistry, Biology, Social Science, English, and General."""

from __future__ import annotations

from app.assessment.domain.enums import BloomLevel, QuestionArchetype, SubjectDomain

from .base import SubjectStrategy

STRATEGIES: dict[SubjectDomain, SubjectStrategy] = {
    SubjectDomain.MATHEMATICS: SubjectStrategy(
        domain=SubjectDomain.MATHEMATICS,
        preferred_archetypes=(
            QuestionArchetype.MULTI_STEP_NUMERICAL,
            QuestionArchetype.COUNTEREXAMPLE_CHECK,
            QuestionArchetype.PROOF_STEP_JUSTIFICATION,
            QuestionArchetype.ERROR_DIAGNOSIS,
            QuestionArchetype.BOUNDARY_CONDITION,
            QuestionArchetype.INVERSE_REASONING,
            QuestionArchetype.CONCEPT_DISCRIMINATION,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.20,
            BloomLevel.APPLY: 0.35,
            BloomLevel.ANALYZE: 0.30,
            BloomLevel.EVALUATE: 0.15,
        },
        requires_sympy_verification=True,
        distractor_rules=(
            "Construct distractors from authentic algebraic/sign/domain mistakes (e.g. confusing n with sqrt(n), missing negative root, wrong order of operations).",
            "Every option must be mathematically distinct and formatted consistently.",
        ),
        generation_guidance="Focus on multi-step reasoning, edge/domain conditions, counterexamples, and non-routine transformations rather than plug-and-chug textbook exercises.",
    ),
    SubjectDomain.PHYSICS: SubjectStrategy(
        domain=SubjectDomain.PHYSICS,
        preferred_archetypes=(
            QuestionArchetype.PROPORTIONAL_SCALING,
            QuestionArchetype.MULTI_STEP_NUMERICAL,
            QuestionArchetype.CAUSAL_MECHANISM,
            QuestionArchetype.BOUNDARY_CONDITION,
            QuestionArchetype.INVERSE_REASONING,
            QuestionArchetype.DATA_INTERPRETATION,
            QuestionArchetype.ERROR_DIAGNOSIS,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.20,
            BloomLevel.APPLY: 0.35,
            BloomLevel.ANALYZE: 0.30,
            BloomLevel.EVALUATE: 0.15,
        },
        requires_sympy_verification=True,
        distractor_rules=(
            "Include realistic unit-conversion traps, inverse-square vs linear scaling errors, and sign/direction mistakes.",
            "Keep units explicit and dimensionally consistent across all 4 options.",
        ),
        generation_guidance="Test physical intuition, scaling laws, limiting cases, vector/sign conventions, and multi-law synthesis.",
    ),
    SubjectDomain.CHEMISTRY: SubjectStrategy(
        domain=SubjectDomain.CHEMISTRY,
        preferred_archetypes=(
            QuestionArchetype.MULTI_STEP_NUMERICAL,
            QuestionArchetype.CAUSAL_MECHANISM,
            QuestionArchetype.CONCEPT_DISCRIMINATION,
            QuestionArchetype.EXPERIMENTAL_DESIGN,
            QuestionArchetype.EXCEPTION_HANDLING,
            QuestionArchetype.INVERSE_REASONING,
            QuestionArchetype.PROPORTIONAL_SCALING,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.25,
            BloomLevel.APPLY: 0.35,
            BloomLevel.ANALYZE: 0.25,
            BloomLevel.EVALUATE: 0.15,
        },
        requires_sympy_verification=True,
        distractor_rules=(
            "Include solute-vs-solution denominator traps, limiting-reagent confusions, and plausible experimental misinterpretations.",
        ),
        generation_guidance="Vary scenarios across unfamiliar laboratory mixtures, concentration shifts, separation criteria, and molecular/thermodynamic explanations.",
    ),
    SubjectDomain.BIOLOGY: SubjectStrategy(
        domain=SubjectDomain.BIOLOGY,
        preferred_archetypes=(
            QuestionArchetype.CAUSAL_MECHANISM,
            QuestionArchetype.SYSTEM_INTERACTION,
            QuestionArchetype.EXPERIMENTAL_DESIGN,
            QuestionArchetype.CONCEPT_DISCRIMINATION,
            QuestionArchetype.INVERSE_REASONING,
            QuestionArchetype.DATA_INTERPRETATION,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.25,
            BloomLevel.APPLY: 0.25,
            BloomLevel.ANALYZE: 0.35,
            BloomLevel.EVALUATE: 0.15,
        },
        requires_sympy_verification=False,
        distractor_rules=(
            "Distractors should reflect plausible pathway confusions, upstream-vs-downstream effects, or reversed cause-effect.",
        ),
        generation_guidance="Emphasize perturbation experiments (what happens if enzyme/organelle X is inhibited), pathway interactions, and structure-function reasoning.",
    ),
    SubjectDomain.SOCIAL_SCIENCE: SubjectStrategy(
        domain=SubjectDomain.SOCIAL_SCIENCE,
        preferred_archetypes=(
            QuestionArchetype.CAUSE_AND_CONSEQUENCE,
            QuestionArchetype.COMPARATIVE_SYNTHESIS,
            QuestionArchetype.SOURCE_INFERENCE,
            QuestionArchetype.ASSUMPTION_IDENTIFICATION,
            QuestionArchetype.CONCEPT_DISCRIMINATION,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.25,
            BloomLevel.APPLY: 0.20,
            BloomLevel.ANALYZE: 0.35,
            BloomLevel.EVALUATE: 0.20,
        },
        requires_sympy_verification=False,
        distractor_rules=(
            "Distractors must be historically or institutionally plausible without anachronisms or obviously absurd statements.",
        ),
        generation_guidance="Focus on causal chains, institutional mechanisms, primary-source inference, and comparative policy/historical analysis.",
    ),
    SubjectDomain.ENGLISH: SubjectStrategy(
        domain=SubjectDomain.ENGLISH,
        preferred_archetypes=(
            QuestionArchetype.SOURCE_INFERENCE,
            QuestionArchetype.ASSUMPTION_IDENTIFICATION,
            QuestionArchetype.CONCEPT_DISCRIMINATION,
            QuestionArchetype.COMPARATIVE_SYNTHESIS,
            QuestionArchetype.ERROR_DIAGNOSIS,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.25,
            BloomLevel.APPLY: 0.20,
            BloomLevel.ANALYZE: 0.35,
            BloomLevel.EVALUATE: 0.20,
        },
        requires_sympy_verification=False,
        distractor_rules=(
            "Include overly broad, overly narrow, and opposite-tone distractors that require close reading.",
        ),
        generation_guidance="Test inference, rhetorical/literary function, syntactic precision, and evidence-backed interpretation.",
    ),
    SubjectDomain.GENERAL: SubjectStrategy(
        domain=SubjectDomain.GENERAL,
        preferred_archetypes=(
            QuestionArchetype.CONCEPT_DISCRIMINATION,
            QuestionArchetype.CAUSAL_MECHANISM,
            QuestionArchetype.CONCEPT_TRANSFER,
            QuestionArchetype.ERROR_DIAGNOSIS,
            QuestionArchetype.BOUNDARY_CONDITION,
            QuestionArchetype.COMPARATIVE_SYNTHESIS,
        ),
        bloom_weights={
            BloomLevel.UNDERSTAND: 0.25,
            BloomLevel.APPLY: 0.30,
            BloomLevel.ANALYZE: 0.30,
            BloomLevel.EVALUATE: 0.15,
        },
        requires_sympy_verification=False,
        distractor_rules=(
            "All 4 options must be parallel in grammar, length, and specificity, representing genuine misconceptions.",
        ),
        generation_guidance="Prioritize conceptual transfer, boundary conditions, error diagnosis, and novel application scenarios.",
    ),
}


def get_subject_strategy(domain: SubjectDomain) -> SubjectStrategy:
    return STRATEGIES.get(domain, STRATEGIES[SubjectDomain.GENERAL])
